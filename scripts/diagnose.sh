#!/system/bin/sh
# SAM 只读诊断脚本
#
# 用途: 一次采集"服务为什么起不来"与"DNS 链路为什么慢"的全部关键证据。
# 安全: 只读。不启动/停止服务，不改配置，不动 iptables，不写模块目录
#       (仅向 tmp 写一个探测文件并立即删除，用于判断可写性)。
#
# 用法(设备上, root):
#   sh /data/adb/modules/SAM/scripts/diagnose.sh
#   sh /data/adb/modules/SAM/scripts/diagnose.sh --watch 15   # 采样 15 秒看 v6 阻断增量
#   sh /data/adb/modules/SAM/scripts/diagnose.sh --auto-stop  # 只分析服务自动停止
#   sh /data/adb/modules/SAM/scripts/diagnose.sh --view       # 轻量结论(key=value)，供 WebUI 监控页
#   sh /data/adb/modules/SAM/scripts/diagnose.sh --view 15    # 同上并采样 15s 的 IPv6 阻断增量
#
# WebUI 工具页「一键诊断 / 自动停止分析」同样调用本脚本。

MODULE_PATH="/data/adb/modules/SAM"
UPDATE_DIR="/data/adb/modules_update/SAM"
TMP_PATH="${MODULE_PATH}/tmp"
AGH_PATH="${MODULE_PATH}/etc/AdGuardHome"
AGH_CONF="${AGH_PATH}/AdGuardHome.yaml"
SD_CONF="${MODULE_PATH}/etc/SmartDNS/smartdns.conf"
SETTING="${MODULE_PATH}/setting.conf"

WATCH_SEC=0
AUTO_STOP_ONLY=0
VIEW_MODE=0
VIEW_WATCH_SEC=0
[ "${1}" = "--watch" ] && WATCH_SEC="${2:-15}"
[ "${1}" = "--auto-stop" ] && AUTO_STOP_ONLY=1
[ "${1}" = "--view" ] && VIEW_MODE=1
[ "${1}" = "--view" ] && [ -n "${2}" ] && VIEW_WATCH_SEC="${2}"
case "${VIEW_WATCH_SEC}" in ''|*[!0-9]*) VIEW_WATCH_SEC=0 ;; esac

sep(){ echo "──────────────────────────────────────────"; }
sec(){ echo ""; sep; echo "## ${1}"; sep; }
kv(){ printf '%-26s %s\n' "${1}" "${2}"; }
have(){ command -v "${1}" > /dev/null 2>&1 && echo "yes" || echo "no"; }
cfg(){ grep -m1 "^${1}=" "${SETTING}" 2>/dev/null | cut -d= -f2-; }

# 当前缺失的已启用服务名(空格分隔, 无则空): 全量报告与 --auto-stop 都能用
down_names_now(){
    dn_out=""
    for dn_svc in smartdns AdGuardHome mihomo; do
        case "${dn_svc}" in
            smartdns) dn_key="SMARTDNS_ENABLE" ;;
            AdGuardHome) dn_key="AGH_ENABLE" ;;
            mihomo) dn_key="MIHOMO_ENABLE" ;;
        esac
        [ "$(cfg "${dn_key}")" = "false" ] && continue
        [ -n "$(pidof "${dn_svc}" 2>/dev/null)" ] && continue
        [ -n "$(pgrep -f "${MODULE_PATH}/bin/${dn_svc}" 2>/dev/null | head -n 1)" ] && continue
        dn_out="${dn_out} ${dn_svc}"
    done
    echo "${dn_out}" | tr -s ' ' | sed 's/^ //; s/ $//'
}

# 自动停止结论(纯函数，供测试抽取；不依赖外部命令)
# 参数: state services_down watchdog_dead heartbeat_age boot_state
#       start_fail kill_evidence wifi_stops peer_alive
#       down_names(缺失服务名, 空格分隔) sub_url(setting.conf 的 SUB_URL 原值)
diag_conclusion(){
    d_state="${1}"
    d_down="${2}"
    d_watchdog_dead="${3}"
    d_age="${4}"
    d_boot="${5}"
    d_start_fail="${6}"
    d_kill="${7}"
    d_wifi="${8}"
    d_peer="${9}"
    d_down_names="${10:-}"
    d_sub_url="${11:-}"

    # 正常态优先: running + 守护活 + 无缺失服务时，历史 start_fail 计数不该把结论拽去
    # "倾向启动失败"，否则 mihomo 补齐后结论仍像在报错
    if [ "${d_state}" = "running" ] && [ "${d_down}" -eq 0 ] && [ "${d_watchdog_dead}" -eq 0 ]; then
        echo "  服务与守护(watchdog)都在运行，已启用服务无缺失：当前正常，无需处理。"
    elif [ "${d_start_fail:-0}" -gt 0 ] && [ -z "${d_kill}" ]; then
        echo "  倾向启动失败/自行退出(不是被系统杀)：module.log 有 ${d_start_fail} 次服务启动失败记录。"
        echo "  下一步：看 tmp/<服务>.out 最后几行(上面 service own log 段)，那是服务自己吐的失败原因。"
        echo "  常见原因：软链/解释器缺失、端口被占、配置校验不过、二进制权限。"
    elif [ -n "${d_kill}" ]; then
        echo "  存在进程级击杀证据(内核 OOM / ActivityManager / Force stopping)，服务是被外力杀掉的。"
        echo "  注意：oom_score_adj=-1000 只挡住内核 OOM 与 LMKD 的分数选择，挡不住厂商守护进程与 kill -9。"
        echo "  建议：设为无限制后台、关闭电池优化、锁定最近任务，并观察 watchdog 心跳。"
    elif [ "${d_state}" = "running" ] && [ "${d_watchdog_dead}" -eq 1 ] && [ "${d_down}" -gt 0 ] && [ "${d_peer:-0}" -eq 1 ]; then
        echo "  crond/inotifyd/wifi 监控仍在，只有服务与 watchdog 消失：这不是应用 cgroup 整组清理，"
        echo "  更像按进程名/脚本名做的定向 kill(其它 root 清理类 App、其它模块、或单条 kill 脚本)。"
        echo "  下一步：看上面的 logcat events(am_kill 的 Reason)；反复发生时优先排查 fellow root 工具。"
        echo "  已做防护：cgroup 迁出(system 组) + initrc 托管的监督进程会自动把 watchdog 拉回来。"
    elif [ "${d_state}" = "running" ] && [ "${d_watchdog_dead}" -eq 1 ] && [ "${d_down}" -gt 0 ]; then
        echo "  watchdog 与服务同时消失，且没有 SERVICE-EVENT/异常标记：不是模块主动停止。"
        case "${d_boot}" in
            changed)
                echo "  系统框架已重启（boot_count 变化）：软重启不会执行模块开机脚本，"
                echo "  watchdog 与服务一起被杀。恢复：服务页「软重启后恢复」或 sh scripts/service.sh start。"
                ;;
            same)
                echo "  boot_count 未变化：watchdog 与服务被整组清理/强制停止（厂商后台策略、一键清理、kill -9）。"
                echo "  恢复：服务页「软重启后恢复」；长期：设为无限制后台、关闭电池优化、锁定最近任务。"
                ;;
            *)
                echo "  无法确认系统是否重启（boot_count 读取失败）。若刚做过软重启，"
                echo "  用服务页「软重启后恢复」；否则按厂商后台清理排查。"
                ;;
        esac
    elif [ "${d_state#stopped}" != "${d_state}" ]; then
        if [ "${d_wifi:-0}" -gt 0 ]; then
            echo "  倾向 WiFi 黑名单触发停止：service.state=${d_state}，存在 stopped-by-wifi。"
        else
            echo "  服务处于停止状态(${d_state})：模块主动停止（手动/保存配置/卸载/重启流程），不是被系统杀。"
        fi
    elif [ "${d_state}" = "running" ] && [ "${d_down}" -gt 0 ] && [ "${d_watchdog_dead}" -eq 0 ]; then
        # 缺失服务名与 mihomo 是否真的可补: mihomo 没填订阅地址时守护每轮重试都失败，
        # 只说"会按配置补齐启动"会让用户一直等一个永远不会起来的结果
        d_names=$(echo "${d_down_names}" | tr -s ' ' | sed 's/^ //; s/ $//')
        d_nosub=0
        case " ${d_names} " in
            *" mihomo "*)
                case "${d_sub_url}" in
                    ''|'()') d_nosub=1 ;;
                esac
                ;;
        esac
        if [ "${d_nosub}" -eq 1 ] && [ "${d_down}" -gt 1 ]; then
            echo "  守护(watchdog)仍在运行，但缺失 ${d_down} 个已启用服务(${d_names})：其中 mihomo 未填写订阅地址(SUB_URL 为空)守护补不上，其余会按配置补齐。"
        elif [ "${d_nosub}" -eq 1 ]; then
            echo "  守护(watchdog)仍在运行，但 mihomo 已启用却未填写订阅地址(SUB_URL 为空)：守护每轮重试都起不来，补不上；到 WebUI 设置页填订阅并保存后会自动拉起。"
        elif [ -n "${d_names}" ]; then
            echo "  守护(watchdog)仍在运行，但有 ${d_down} 个已启用服务进程缺失(${d_names})：守护循环会按配置补齐启动。"
        else
            echo "  守护(watchdog)仍在运行，但有 ${d_down} 个已启用服务进程缺失：守护循环会按配置补齐启动。"
        fi
        echo "  下一步：看 tmp/<服务>.out 与 module.log 里该服务的启动失败原因(常见：未填订阅地址、配置校验不过、端口占用)。"
    elif [ "${d_state}" = "running" ] && [ "${d_watchdog_dead}" -eq 1 ]; then
        echo "  watchdog 未运行：服务已失去守护（当前是否在运行见上面的进程列表）。"
        echo "  恢复：服务页「软重启后恢复」或 sh scripts/service.sh start；长期：无限制后台、锁定最近任务。"
    elif [ -n "${d_age}" ] && [ "${d_age}" -gt 120 ]; then
        echo "  watchdog 心跳过期：优先排查 watchdog 自身被杀，服务停止只是结果。"
    else
        echo "  当前没有足够证据区分系统杀后台与模块停止，请在下次自动停止后立即重新分析。"
    fi
}

# 自动停止分析：把命令行取证收敛成 WebUI 可读的结论
analyze_auto_stop(){
    sec "服务自动停止分析"
    kv "时间" "$(date '+%Y-%m-%d %H:%M:%S')"
    service_state=$(cat "${TMP_PATH}/service.state" 2>/dev/null)
    kv "service.state" "${service_state:-无}"
    kv "service.abnormal" "$(cat "${TMP_PATH}/service.abnormal" 2>/dev/null || echo 无)"
    report_down_names=$(echo "${services_down_names}" | tr -s ' ' | sed 's/^ //; s/ $//')
    [ -z "${report_down_names}" ] && report_down_names="无"
    kv "缺失服务" "${report_down_names}"
    case "$(cfg SUB_URL)" in
        ''|'()') kv "mihomo 订阅" "未填写(SUB_URL 为空) → mihomo 无法启动" ;;
        *) kv "mihomo 订阅" "已配置" ;;
    esac

    # watchdog 启动时记录 boot_count；若 watchdog 停机期间系统软重启过，
    # 这个值会变化。它是区分「软重启」与「整组进程被清理」的关键证据
    boot_saved=$(cat "${TMP_PATH}/boot.count" 2>/dev/null)
    boot_now=$(settings get global boot_count 2>/dev/null)
    case "${boot_saved}" in
        ''|null|*[!0-9]*) boot_saved="" ;;
    esac
    case "${boot_now}" in
        ''|null|*[!0-9]*) boot_now="" ;;
    esac
    if [ -z "${boot_saved}" ] || [ -z "${boot_now}" ]; then
        boot_state="unknown"
    elif [ "${boot_saved}" != "${boot_now}" ]; then
        boot_state="changed"
    else
        boot_state="same"
    fi
    kv "boot_count" "${boot_now:-未知}（watchdog 启动时 ${boot_saved:-未记录}）"
    [ "${boot_state}" = "changed" ] && kv "系统重启" "是（boot_count 变化，软重启不会执行模块开机脚本）"

    heartbeat=$(cat "${TMP_PATH}/watchdog.heartbeat" 2>/dev/null)
    if [ -n "${heartbeat}" ]; then
        heartbeat_age=$(( $(date +%s) - heartbeat ))
        kv "watchdog.heartbeat" "${heartbeat_age}s 前"
    else
        kv "watchdog.heartbeat" "无"
    fi

    # 系统运行时长(秒): 与 boot_count 交叉验证——软重启会重置它，
    # 而"整组被杀"不会
    uptime_sec=$(cut -d. -f1 /proc/uptime 2>/dev/null)
    [ -n "${uptime_sec}" ] && kv "系统已运行" "${uptime_sec}s"

    services_down=0
    services_down_names=""
    watchdog_dead=0
    for service_name in smartdns AdGuardHome mihomo watchdog.sh; do
        service_pid=$(pidof "${service_name}" 2>/dev/null)
        [ -z "${service_pid}" ] && service_pid=$(pgrep -f "${service_name}" 2>/dev/null | head -n 1)
        if [ -n "${service_pid}" ]; then
            kv "${service_name}" "PID ${service_pid}, oom=$(cat "/proc/${service_pid}/oom_score_adj" 2>/dev/null)"
            # cgroup 决定「被整组清理」时会不会一起死: 应用组(uid_10xxx)会被
            # 清理后台/中止应用连带杀死，system 组(init 所在)不会
            kv "  ${service_name} cgroup" "$(sed -n 's/^0:://p' "/proc/${service_pid}/cgroup" 2>/dev/null)"
        else
            kv "${service_name}" "未运行"
            if [ "${service_name}" = "watchdog.sh" ]; then
                watchdog_dead=1
            else
                services_down=$((services_down + 1))
                services_down_names="${services_down_names} ${service_name}"
            fi
        fi
    done

    # 其他模块进程是否还活着: 全死 = 整组清理；只有服务与 watchdog 死 = 定向 kill
    peer_alive=0
    echo ""
    echo "其他模块进程(区分整组清理与定向 kill):"
    for peer_name in crond inotifyd wifi.monitor supervisor; do
        peer_pid=$(pidof "${peer_name}" 2>/dev/null)
        [ -z "${peer_pid}" ] && peer_pid=$(pgrep -f "${peer_name}" 2>/dev/null | head -n 1)
        if [ -n "${peer_pid}" ]; then
            peer_alive=1
            kv "  ${peer_name}" "PID ${peer_pid}, cgroup=$(sed -n 's/^0:://p' "/proc/${peer_pid}/cgroup" 2>/dev/null)"
        else
            kv "  ${peer_name}" "未运行"
        fi
    done

    event_log="${TMP_PATH}/diag.events.$$"
    # 必须按时间从旧到新拼接: boot.1 < .1 < 当前日志；反过来会让"最新事件"
    # 落在中间，结论会按几小时前的 stop requested 误判成模块主动停止
    cat "${TMP_PATH}/module.log.boot.1" "${TMP_PATH}/module.log.1" "${TMP_PATH}/module.log" 2>/dev/null | \
        grep "SERVICE-EVENT" | tail -n 40 > "${event_log}" 2>/dev/null

    echo ""
    echo "最近 SERVICE-EVENT:"
    if [ -s "${event_log}" ]; then
        sed 's/^/  /' "${event_log}"
    else
        echo "  无"
    fi

    stop_requested=$(grep -c "stop requested" "${event_log}" 2>/dev/null)
    watchdog_restarts=$(grep -c "watchdog restart" "${event_log}" 2>/dev/null)
    wifi_stops=$(grep -c "stopped-by-wifi" "${event_log}" 2>/dev/null)
    kv "stop requested 次数" "${stop_requested:-0}"
    kv "watchdog restart 次数" "${watchdog_restarts:-0}"
    kv "WiFi 黑名单停止次数" "${wifi_stops:-0}"

    # 真实击杀证据必须能对上进程名/内核 OOM 记录。小米的
    # "IOMEM: handleLmkdMessage cmd: N" 只是厂商守护进程收到 lmkd 消息的
    # 日志，不含任何被杀的 PID/进程名——把它当证据会得出"被系统杀"的错误
    # 结论(2026-10-25 实际踩过: 真因是启动失败，却被判成 OOM)
    kill_pattern="lowmemorykiller|oom-kill|killinfo|Kill process|Force stopping .*(smartdns|AdGuardHome|mihomo)|ActivityManager.*(smartdns|AdGuardHome|mihomo)"
    kill_evidence=""
    lmkd_noise=""
    snapshot_found=0
    echo ""
    echo "auto-stop 取证文件:"
    for snapshot_file in "${TMP_PATH}"/auto-stop.*.log; do
        [ -f "${snapshot_file}" ] || continue
        snapshot_found=1
        echo "  --- ${snapshot_file##*/} ---"
        # 取证文件本身很小(通常 < 2KB)，完整打印：state/进程列表/oom/服务自身日志/
        # logcat 击杀线索都在里面，只列 ls 等于让用户再手动 cat 一次
        sed 's/^/    /' "${snapshot_file}" 2>/dev/null | head -n 40
        snapshot_kill=$(grep -icE "${kill_pattern}" "${snapshot_file}" 2>/dev/null)
        [ "${snapshot_kill:-0}" -gt 0 ] && kill_evidence=1
        grep -q "handleLmkdMessage" "${snapshot_file}" 2>/dev/null && lmkd_noise=1
    done
    [ ${snapshot_found} -eq 0 ] && echo "  暂无 auto-stop.*.log（服务尚未发生异常消失，或 watchdog 也被同时杀死）"

    # 启动失败统计: "服务根本没起来"(配置/权限/解释器/软链)与"起来后被杀死"
    # 是两种完全不同的故障，必须分开统计才能给出正确结论
    echo ""
    echo "启动失败线索(module.log):"
    start_fail_total=0
    for fail_bin in smartdns AdGuardHome mihomo; do
        fail_count=$(grep -c "${fail_bin} 启动失败" "${TMP_PATH}/module.log" 2>/dev/null)
        kv "  ${fail_bin} 启动失败次数" "${fail_count:-0}"
        if [ "${fail_count:-0}" -gt 0 ]; then
            start_fail_total=$((start_fail_total + fail_count))
            grep "${fail_bin} 日志:" "${TMP_PATH}/module.log" 2>/dev/null | tail -n 1 | sed 's/^/    最后一次原因: /'
        fi
    done

    echo ""
    echo "近期进程击杀记录(logcat events):"
    kill_log=$(logcat -b events -d 2>/dev/null | grep -E "am_kill|am_proc_died" | tail -n 12)
    if [ -n "${kill_log}" ]; then
        echo "${kill_log}" | sed 's/^/  /'
    else
        echo "  无(模块进程不是 App 进程，AMS 通常不记录；无记录不等于没被杀)"
    fi

    echo ""
    echo "MIUI/系统限制:"
    kv "  MIUI" "$(getprop ro.miui.ui.version.name 2>/dev/null)"
    if command -v dumpsys > /dev/null 2>&1; then
        dumpsys deviceidle whitelist 2>/dev/null | grep -E "SAM|smartdns|AdGuardHome|mihomo" | sed 's/^/    /'
    fi

    echo ""
    echo "结论:"
    # 结论只看"当前状态 + 最新日志顺序 + boot_count"，不再按整份日志里的
    # 历史 stop requested 次数判成模块主动停止（用户报告的实际误判）
    diag_conclusion "${service_state:-}" "${services_down}" "${watchdog_dead}" \
        "${heartbeat_age:-}" "${boot_state}" "${start_fail_total}" \
        "${kill_evidence}" "${wifi_stops:-0}" "${peer_alive:-0}" \
        "${services_down_names}" "$(cfg SUB_URL)"

    # 只出现厂商的 handleLmkdMessage 而没有任何进程级击杀记录时，明确说明
    # 它不算证据，避免下次又按"被系统杀"去调后台策略
    if [ -n "${lmkd_noise}" ] && [ -z "${kill_evidence}" ]; then
        echo "  说明：日志里的 IOMEM/handleLmkdMessage 是厂商守护进程收到 lmkd 消息的记录，"
        echo "        不含我们进程的 PID/名称，不作为击杀证据。"
    fi

    rm -f "${event_log}" 2>/dev/null
}

# 轻量结论视图(供 WebUI 监控页消费，不打印全量报告)
# 输出 key=value 每行一项: state/services_down/services_disabled/watchdog_dead/heartbeat_age/
#   boot_state/start_fail/wifi_stops/peer_alive/v6_block/v6_delta/watch_sec/conclusion/abnormal/view_at
# 同时把同一份内容落盘到 tmp/diag.view 作为缓存(供 WebUI 先展示上次结论)
diag_view(){
    v_state=$(cat "${TMP_PATH}/service.state" 2>/dev/null)
    v_heartbeat=$(cat "${TMP_PATH}/watchdog.heartbeat" 2>/dev/null)
    if [ -n "${v_heartbeat}" ]; then
        v_age=$(( $(date +%s) - v_heartbeat ))
    else
        v_age="unknown"
    fi

    v_boot_saved=$(cat "${TMP_PATH}/boot.count" 2>/dev/null)
    v_boot_now=$(settings get global boot_count 2>/dev/null)
    case "${v_boot_saved}" in ''|null|*[!0-9]*) v_boot_saved="" ;; esac
    case "${v_boot_now}" in ''|null|*[!0-9]*) v_boot_now="" ;; esac
    if [ -z "${v_boot_saved}" ] || [ -z "${v_boot_now}" ]; then
        v_boot="unknown"
    elif [ "${v_boot_saved}" != "${v_boot_now}" ]; then
        v_boot="changed"
    else
        v_boot="same"
    fi

    v_down=0
    v_down_names=""
    v_disabled=0
    v_watchdog_dead=0
    for v_service in smartdns AdGuardHome mihomo watchdog.sh; do
        v_pid=$(pidof "${v_service}" 2>/dev/null)
        if [ -z "${v_pid}" ]; then
            # 兜底匹配用完整路径，避免 pgrep -f "mihomo" 之类宽匹配把无关命令行算进来
            if [ "${v_service}" = "watchdog.sh" ]; then
                v_pid=$(pgrep -f "${MODULE_PATH}/scripts/watchdog.sh" 2>/dev/null | head -n 1)
            else
                v_pid=$(pgrep -f "${MODULE_PATH}/bin/${v_service}" 2>/dev/null | head -n 1)
            fi
        fi
        if [ -z "${v_pid}" ]; then
            if [ "${v_service}" = "watchdog.sh" ]; then
                v_watchdog_dead=1
                continue
            fi
            case "${v_service}" in
                smartdns) v_enable_key="SMARTDNS_ENABLE" ;;
                AdGuardHome) v_enable_key="AGH_ENABLE" ;;
                mihomo) v_enable_key="MIHOMO_ENABLE" ;;
            esac
            if [ "$(cfg "${v_enable_key}")" = "false" ]; then
                v_disabled=$((v_disabled + 1))
            else
                v_down=$((v_down + 1))
                v_down_names="${v_down_names} ${v_service}"
            fi
        fi
    done

    v_peer=0
    for v_peer_name in crond inotifyd wifi.monitor supervisor; do
        v_peer_pid=$(pidof "${v_peer_name}" 2>/dev/null)
        if [ -z "${v_peer_pid}" ]; then
            case "${v_peer_name}" in
                crond|inotifyd) : ;;
                *) v_peer_pid=$(pgrep -f "${MODULE_PATH}/scripts/${v_peer_name}.sh" 2>/dev/null | head -n 1) ;;
            esac
        fi
        [ -n "${v_peer_pid}" ] && v_peer=1
    done

    v_start_fail=0
    for v_bin in smartdns AdGuardHome mihomo; do
        v_count=$(grep -c "${v_bin} 启动失败" "${TMP_PATH}/module.log" 2>/dev/null)
        v_count=${v_count:-0}
        [ "${v_count}" -gt 0 ] && v_start_fail=$((v_start_fail + v_count))
    done

    v_wifi_stops=$(cat "${TMP_PATH}/module.log" "${TMP_PATH}/module.log.1" "${TMP_PATH}/module.log.boot.1" 2>/dev/null | grep -c "stopped-by-wifi")
    v_wifi_stops=${v_wifi_stops:-0}

    v_kill=""
    for v_snap in "${TMP_PATH}"/auto-stop.*.log; do
        [ -f "${v_snap}" ] || continue
        v_snap_kill=$(grep -icE "lowmemorykiller|oom-kill|killinfo|Kill process|Force stopping .*(smartdns|AdGuardHome|mihomo)|ActivityManager.*(smartdns|AdGuardHome|mihomo)" "${v_snap}" 2>/dev/null)
        [ "${v_snap_kill:-0}" -gt 0 ] && v_kill=1
    done

    v_names=$(echo "${v_down_names}" | tr -s ' ' | sed 's/^ //; s/ $//')
    [ -z "${v_names}" ] && v_names="none"
    case "$(cfg SUB_URL)" in
        ''|'()') v_sub="empty" ;;
        *) v_sub="set" ;;
    esac
    v_conclusion=$(diag_conclusion "${v_state:-}" "${v_down}" "${v_watchdog_dead}" \
        "${v_age:-}" "${v_boot}" "${v_start_fail}" "${v_kill}" "${v_wifi_stops}" "${v_peer}" \
        "${v_down_names}" "$(cfg SUB_URL)" | head -n 1 | sed 's/^ *//')

    v6_count(){
        ip6tables -w 100 -t filter -L BLOCK_IPV6_DNS -v -n 2>/dev/null | \
            awk '/udp/ && (/DROP/ || /REJECT/) {sum += $1} END {print sum + 0}'
    }
    v_v6=$(v6_count)
    v_v6=${v_v6:-0}
    v_delta=0
    if [ "${VIEW_WATCH_SEC}" -gt 0 ]; then
        sleep "${VIEW_WATCH_SEC}"
        v_after=$(v6_count)
        v_after=${v_after:-0}
        v_delta=$(( v_after - v_v6 ))
    fi

    v_abnormal=$(head -n 1 "${TMP_PATH}/service.abnormal" 2>/dev/null)
    [ -z "${v_abnormal}" ] && v_abnormal="none"
    # 异常标记是守护缺失时，结论行直接标出来，免得读完整句还得看第二行
    case "${v_abnormal}" in
        desc-watchdog-missing*) v_conclusion="[最近有守护缺失] ${v_conclusion}" ;;
    esac
    v_cleanup_at="none"
    v_cleanup_count="0"
    v_cleanup_names="none"
    v_cleanup_full="none"
    v_cleanup_prev_at="none"
    v_cleanup_prev_count="0"
    v_cleanup_prev_names="none"
    v_cleanup_prev_full="none"
    v_cleanup_prev_truncated=0
    v_cleanup_prev_hidden=0
    v_cleanup_prev_age="none"
    v_cleanup_prev_boot="none"
    v_cleanup_prev_same_boot=0
    v_cleanup_boot="none"
    v_cleanup_same_boot=0
    v_cleanup_truncated=0
    v_cleanup_hidden=0
    v_cleanup_raw="none"
    v_cleanup_age="none"
    v_desc_fail="none"
    v_desc_fail_age="none"
    if [ -f "${TMP_PATH}/cleanup.stamp" ]; then
        v_cleanup_at=$(sed -n 's/^cleanup_at=\([0-9]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        v_cleanup_count=$(sed -n 's/.*cleanup_count=\([0-9]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        v_cleanup_names=$(sed -n 's/.*cleanup_names=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        v_cleanup_raw=$(head -n 1 "${TMP_PATH}/cleanup.stamp" 2> /dev/null)
        v_cleanup_full=$(sed -n 's/.*cleanup_full=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        v_cleanup_boot=$(sed -n 's/.*cleanup_boot=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        v_cleanup_prev_at=$(sed -n 's/.*cleanup_prev_at=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        v_cleanup_prev_count=$(sed -n 's/.*cleanup_prev_count=\([0-9]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        v_cleanup_prev_boot=$(sed -n 's/.*cleanup_prev_boot=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        case "${v_cleanup_prev_at}" in ''|null) v_cleanup_prev_at="none" ;; esac
        case "${v_cleanup_prev_count}" in ''|*[!0-9]*) v_cleanup_prev_count="0" ;; esac
        case "${v_cleanup_prev_boot}" in ''|null) v_cleanup_prev_boot="none" ;; esac
        v_cleanup_prev_names=$(sed -n 's/.*cleanup_prev_names=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        v_cleanup_prev_full=$(sed -n 's/.*cleanup_prev_full=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
        case "${v_cleanup_prev_names}" in ''|null) v_cleanup_prev_names="none" ;; esac
        case "${v_cleanup_prev_full}" in ''|null) v_cleanup_prev_full="none" ;; esac
        [ -z "${v_cleanup_at}" ] && v_cleanup_at="none"
        [ -z "${v_cleanup_count}" ] && v_cleanup_count="0"
        [ -z "${v_cleanup_names}" ] && v_cleanup_names="none"
        [ -z "${v_cleanup_raw}" ] && v_cleanup_raw="none"
        case "${v_cleanup_full}" in ''|none) v_cleanup_full="${v_cleanup_names}" ;; esac
    fi
    if [ -f "${TMP_PATH}/desc-fail.stamp" ]; then
        v_desc_fail=$(head -n 1 "${TMP_PATH}/desc-fail.stamp" 2> /dev/null)
        case "${v_desc_fail}" in ''|*[!0-9]*) v_desc_fail="none" ;; esac
    fi
    v_view_at=$(date +%s)
    # 距今秒数: cleanup_age / desc_fail_age，无戳或非数字回落 none，时钟回跳钳到 0
    case "${v_cleanup_at}" in
        ''|none|*[!0-9]*) v_cleanup_age="none" ;;
        *) v_cleanup_age=$((v_view_at - v_cleanup_at)); [ ${v_cleanup_age} -lt 0 ] && v_cleanup_age=0 ;;
    esac
    case "${v_desc_fail}" in
        ''|none|*[!0-9]*) v_desc_fail_age="none" ;;
        *) v_desc_fail_age=$((v_view_at - v_desc_fail)); [ ${v_desc_fail_age} -lt 0 ] && v_desc_fail_age=0 ;;
    esac
    # 名单截断标记: cleanup_names 形如 a,b,c(+N) → truncated=1 hidden=N
    case "${v_cleanup_names}" in
        *"(+"*)
            v_cleanup_truncated=1
            v_cleanup_hidden=$(printf '%s' "${v_cleanup_names}" | sed -n 's/.*(+\([0-9]*\)).*/\1/p')
            case "${v_cleanup_hidden}" in ''|*[!0-9]*) v_cleanup_hidden=0 ;; esac
            ;;
        *)
            v_cleanup_truncated=0
            v_cleanup_hidden=0
            ;;
    esac
    # 上一次清理名单截断标记: cleanup_prev_names 形如 a,b,c(+N) → truncated=1 hidden=N
    case "${v_cleanup_prev_names}" in
        ''|none)
            v_cleanup_prev_truncated=0
            v_cleanup_prev_hidden=0
            ;;
        *"(+"*)
            v_cleanup_prev_truncated=1
            v_cleanup_prev_hidden=$(printf '%s' "${v_cleanup_prev_names}" | sed -n 's/.*(+\([0-9]*\)).*/\1/p')
            case "${v_cleanup_prev_hidden}" in ''|*[!0-9]*) v_cleanup_prev_hidden=0 ;; esac
            ;;
        *)
            v_cleanup_prev_truncated=0
            v_cleanup_prev_hidden=0
            ;;
    esac
    # 上一次清理距今秒数与开机对照
    case "${v_cleanup_prev_at}" in
        ''|none|*[!0-9]*) v_cleanup_prev_age="none" ;;
        *) v_cleanup_prev_age=$((v_view_at - v_cleanup_prev_at)); [ ${v_cleanup_prev_age} -lt 0 ] && v_cleanup_prev_age=0 ;;
    esac
    # 本次开机标记: cleanup_boot 与当前 tmp/boot.count 相等才为 1
    v_boot_file=$(cat "${TMP_PATH}/boot.count" 2> /dev/null)
    case "${v_boot_file}" in ''|*[!0-9]*) v_boot_file="none" ;; esac
    case "${v_cleanup_boot}" in
        ''|none|*[!0-9]*) v_cleanup_same_boot=0 ;;
        *) if [ "${v_cleanup_boot}" = "${v_boot_file}" ]; then v_cleanup_same_boot=1; else v_cleanup_same_boot=0; fi ;;
    esac
    case "${v_cleanup_prev_boot}" in
        ''|none|*[!0-9]*) v_cleanup_prev_same_boot=0 ;;
        *) if [ "${v_cleanup_prev_boot}" = "${v_boot_file}" ]; then v_cleanup_prev_same_boot=1; else v_cleanup_prev_same_boot=0; fi ;;
    esac
    v_view_out="state=${v_state:-unknown}
services_down=${v_down}
services_down_names=${v_names}
services_disabled=${v_disabled}
watchdog_dead=${v_watchdog_dead}
heartbeat_age=${v_age}
boot_state=${v_boot}
start_fail=${v_start_fail}
wifi_stops=${v_wifi_stops}
peer_alive=${v_peer}
v6_block=${v_v6}
v6_delta=${v_delta}
watch_sec=${VIEW_WATCH_SEC}
mihomo_sub=${v_sub}
conclusion=${v_conclusion}
abnormal=${v_abnormal}
cleanup_at=${v_cleanup_at}
cleanup_count=${v_cleanup_count}
cleanup_names=${v_cleanup_names}
cleanup_raw=${v_cleanup_raw}
cleanup_full=${v_cleanup_full}
cleanup_boot=${v_cleanup_boot}
cleanup_boot_now=${v_boot_file}
cleanup_prev_at=${v_cleanup_prev_at}
cleanup_prev_count=${v_cleanup_prev_count}
cleanup_prev_age=${v_cleanup_prev_age}
cleanup_prev_boot=${v_cleanup_prev_boot}
cleanup_prev_same_boot=${v_cleanup_prev_same_boot}
cleanup_prev_names=${v_cleanup_prev_names}
cleanup_prev_full=${v_cleanup_prev_full}
cleanup_prev_names_truncated=${v_cleanup_prev_truncated}
cleanup_prev_hidden=${v_cleanup_prev_hidden}
cleanup_same_boot=${v_cleanup_same_boot}
cleanup_names_truncated=${v_cleanup_truncated}
cleanup_hidden=${v_cleanup_hidden}
cleanup_age=${v_cleanup_age}
desc_fail_at=${v_desc_fail}
desc_fail_age=${v_desc_fail_age}
view_at=${v_view_at}"
    echo "${v_view_out}"
    # 落盘缓存(tmp/diag.view): WebUI 监控页进页面时先显示上次结论，再后台实时刷新
    if [ -d "${TMP_PATH}" ]; then
        echo "${v_view_out}" > "${TMP_PATH}/diag.view" 2>/dev/null || true
    fi
}

# ── 0. 运行身份门禁 ─────────────────────────────────────
# 非 root 时 iptables / dumpsys / pidof / 模块目录全部不可访问，
# 会得到一整篇「Permission denied + 未运行 + 缺失」的假结论，比不跑更浪费时间。
if [ "$(id -u)" != "0" ]; then
    echo "[×] 当前 uid=$(id -u)，不是 root，本报告无效。"
    echo ""
    echo "    非 root 下这些必然失败、且失败原因会被误判成模块故障:"
    echo "      iptables / ip6tables  -> Permission denied"
    echo "      dumpsys / cmd wifi    -> 空输出"
    echo "      pidof / busybox       -> 不在 PATH"
    echo "      /data/adb/modules/SAM -> 目录不可遍历，会被判成「模块未激活」"
    echo ""
    echo "    请用 root 执行:"
    echo "      su -c \"sh $0\""
    echo "    临时 root 且没有 su 命令时，改用 WebUI「工具 → 一键诊断」。"
    exit 1
fi

if [ "${VIEW_MODE}" -eq 1 ]; then
    diag_view
    exit 0
fi

if [ ${AUTO_STOP_ONLY} -eq 1 ]; then
    analyze_auto_stop
    exit 0
fi

echo "SAM 诊断报告"
kv "时间" "$(date '+%Y-%m-%d %H:%M:%S')"
kv "机型/系统" "$(getprop ro.product.model) / Android $(getprop ro.build.version.release)"
kv "模块版本" "$(grep -m1 '^version=' "${MODULE_PATH}/module.prop" 2>/dev/null | cut -d= -f2-)"
kv "uid" "$(id -u)"
cl_at_all=$(sed -n 's/^cleanup_at=\([0-9]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
cl_n_all=$(sed -n 's/.*cleanup_count=\([0-9]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
if [ -n "${cl_at_all}" ]; then
    # 距今口径与监控卡 relText 一致: 刚刚 / 分钟前 / 小时前 / 天前
    cl_age_all=$(( $(date +%s) - cl_at_all ))
    [ ${cl_age_all} -lt 0 ] && cl_age_all=0
    if [ ${cl_age_all} -lt 60 ]; then
        cl_rel_all="刚刚"
    elif [ ${cl_age_all} -lt 3600 ]; then
        cl_rel_all="$((cl_age_all / 60)) 分钟前"
    elif [ ${cl_age_all} -lt 86400 ]; then
        cl_rel_all="$((cl_age_all / 3600)) 小时前"
    else
        cl_rel_all="$((cl_age_all / 86400)) 天前"
    fi
    kv "上次清理" "${cl_at_all} / ${cl_n_all:-0} 个（距今 ${cl_rel_all}）"
else
    kv "上次清理" "无"
fi
cl_boot_all=$(sed -n 's/.*cleanup_boot=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
cur_boot_all=$(cat "${TMP_PATH}/boot.count" 2> /dev/null)
case "${cur_boot_all}" in ''|*[!0-9]*) cur_boot_all="" ;; esac
if [ -n "${cl_at_all}" ]; then
    if [ -n "${cl_boot_all}" ] && [ "${cl_boot_all}" = "${cur_boot_all}" ]; then
        kv "清理开机" "boot=${cl_boot_all}（与当前一致）"
    else
        kv "清理开机" "boot=${cl_boot_all:-none}（与当前不一致，当前 ${cur_boot_all:-未知}）"
    fi
else
    kv "清理开机" "无"
fi
cl_prev_at_all=$(sed -n 's/.*cleanup_prev_at=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
cl_prev_n_all=$(sed -n 's/.*cleanup_prev_count=\([0-9]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
cl_prev_boot_all=$(sed -n 's/.*cleanup_prev_boot=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
if [ -n "${cl_at_all}" ] && [ -n "${cl_prev_at_all}" ] && [ "${cl_prev_at_all}" != "none" ]; then
    if [ -n "${cl_prev_boot_all}" ] && [ "${cl_prev_boot_all}" = "${cur_boot_all}" ]; then
        kv "上一次清理" "${cl_prev_at_all} / ${cl_prev_n_all:-0} 个 · boot=${cl_prev_boot_all}（与当前一致）"
    else
        kv "上一次清理" "${cl_prev_at_all} / ${cl_prev_n_all:-0} 个 · boot=${cl_prev_boot_all:-none}（与当前不一致，当前 ${cur_boot_all:-未知}）"
    fi
else
    kv "上一次清理" "无"
fi
cl_prev_names_all=$(sed -n 's/.*cleanup_prev_names=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
if [ -n "${cl_at_all}" ] && [ -n "${cl_prev_at_all}" ] && [ "${cl_prev_at_all}" != "none" ] \
    && [ -n "${cl_prev_names_all}" ] && [ "${cl_prev_names_all}" != "none" ]; then
    case "${cl_prev_names_all}" in
        *"(+"*)
            cl_prev_hidden_all=$(printf '%s' "${cl_prev_names_all}" | sed -n 's/.*(+\([0-9]*\)).*/\1/p')
            case "${cl_prev_hidden_all}" in ''|*[!0-9]*) cl_prev_hidden_all=0 ;; esac
            kv "上次名单" "${cl_prev_names_all}（短表省略 ${cl_prev_hidden_all} 项）"
            ;;
        *)
            kv "上次名单" "${cl_prev_names_all}"
            ;;
    esac
else
    kv "上次名单" "无"
fi
df_at_all=$(head -n 1 "${TMP_PATH}/desc-fail.stamp" 2> /dev/null)
case "${df_at_all}" in ''|*[!0-9]*) df_at_all="" ;; esac
if [ -n "${df_at_all}" ]; then
    kv "描述刷新失败" "${df_at_all}"
else
    kv "描述刷新失败" "无"
fi

# ── 1. 模块目录与运行环境 ────────────────────────────────
sec "1. 模块目录 / 运行环境"

if [ -d "${MODULE_PATH}" ]; then
    kv "active 目录" "存在"
else
    kv "active 目录" "缺失 —— 模块未激活"
fi

if [ -d "${UPDATE_DIR}" ]; then
    kv "待激活包" "存在(${UPDATE_DIR})"
    echo "    >>> 这就是管理器显示「待重启/激活生效」的直接原因。"
    echo "    >>> 软重启不会合并该目录，需执行: 重启后生效，或执行 sh ${MODULE_PATH}/scripts/service.sh start"
else
    kv "待激活包" "无"
fi

kv "module.prop 描述" "$(grep -m1 '^description=' "${MODULE_PATH}/module.prop" 2>/dev/null | cut -d= -f2-)"

# 缺失服务与订阅状态: 全量报告头就能看出哪个已启用服务没跑、mihomo 是否缺订阅
full_down_names=$(down_names_now)
kv "缺失服务(已启用未运行)" "${full_down_names:-无}"
case "$(cfg SUB_URL)" in
    ''|'()') kv "mihomo 订阅" "未填写(SUB_URL 为空) → mihomo 无法启动" ;;
    *) kv "mihomo 订阅" "已配置" ;;
esac

# tmp 可写性：三服务的日志重定向与 AGH 配置临时文件都落在这里
if [ -d "${TMP_PATH}" ]; then
    if ( : > "${TMP_PATH}/.diag.$$" ) 2>/dev/null; then
        rm -f "${TMP_PATH}/.diag.$$"
        kv "tmp 可写" "yes"
    else
        kv "tmp 可写" "NO  <<< 三服务都会启动失败，AGH 会报配置异常"
    fi
else
    kv "tmp 目录" "不存在"
fi

# AGH 配置目录可写性不再直接探测：诊断必须只读。
# 配置生成失败会在 service/agh 日志里体现，避免为了探测写 .diag 文件。
kv "etc/AdGuardHome 存在" "$([ -d "${AGH_PATH}" ] && echo yes || echo no)"

kv "磁盘剩余(/data)" "$(df -h /data 2>/dev/null | awk 'NR==2{print $4" / 已用 "$5}')"
kv "tmp 占用" "$(du -sh "${TMP_PATH}" 2>/dev/null | awk '{print $1}')"

echo ""
echo "关键命令:"
kv "  busybox" "$(have busybox)"
if command -v busybox > /dev/null 2>&1 && busybox setuidgid root:net_raw true > /dev/null 2>&1; then
    kv "  busybox setuidgid" "OK"
    kv "  busybox 路径" "$(command -v busybox)"
elif command -v setuidgid > /dev/null 2>&1 && setuidgid root:net_raw true > /dev/null 2>&1; then
    kv "  busybox setuidgid" "busybox 不可用，独立 setuidgid 可用"
else
    kv "  busybox setuidgid" "FAIL <<< 三服务将以 root 降级启动(见 module.log)"
fi
kv "  setsid" "$(have setsid)"
kv "  inotifyd" "$(have inotifyd)"
kv "  pidof" "$(have pidof)"
kv "  ss" "$(have ss)"
kv "  netstat" "$(have netstat)"
kv "  curl" "$(have curl)"
# 用 id <组名> 查 AID：Android 10+ 的 /system/etc/group 并不完整，
# 用 grep group 文件会误报「组不存在」
if id net_raw > /dev/null 2>&1; then
    kv "  net_raw 组" "$(id net_raw 2>/dev/null | tr -d '\n')"
else
    kv "  net_raw 组" "缺失  <<< chown root:net_raw 会失败"
fi
if id net_admin > /dev/null 2>&1; then
    kv "  net_admin 组" "$(id net_admin 2>/dev/null | tr -d '\n')"
else
    kv "  net_admin 组" "缺失  <<< chown root:net_admin 会失败(Mihomo 需要)"
fi

echo ""
echo "SmartDNS 软链:"
# 三种状态必须分开: 悬空链(-L 真/-e 假)是更新后 mv 目录的典型后果，
# 只看 -e 会显示"缺失"，让人误以为是没建过链接
smartdns_link_state(){
    [ -e "${1}" ] && { echo "存在"; return 0; }
    if [ -L "${1}" ]; then
        echo "悬空 -> $(readlink "${1}" 2>/dev/null)"
    else
        echo "缺失"
    fi
}
smartdns_link_missing=0
for smartdns_link in \
    "${MODULE_PATH}/bin/smartdns" \
    "${MODULE_PATH}/etc/SmartDNS/lib/ld-musl-aarch64.so.1" \
    "${MODULE_PATH}/etc/SmartDNS/lib/ld-linux.so"; do
    smartdns_link_now=$(smartdns_link_state "${smartdns_link}")
    kv "  ${smartdns_link#${MODULE_PATH}/}" "${smartdns_link_now}"
    [ "${smartdns_link_now}" = "存在" ] || smartdns_link_missing=1
done
[ "${smartdns_link_missing}" = "1" ] && \
    echo "  >>> 软链不可用会导致 setuidgid: can't execute 'smartdns'。执行 service.sh restart 由 ensure_module_links 重建(悬空链会自动删除重建)"
kv "  smartdns 可执行" "$([ -x "${MODULE_PATH}/etc/SmartDNS/smartdns" ] && echo yes || echo NO)"
kv "  AdGuardHome 可执行" "$([ -x "${MODULE_PATH}/bin/AdGuardHome" ] && echo yes || echo NO)"

# ── 2. 服务进程与端口 ────────────────────────────────────
sec "2. 服务进程 / 端口"

for bin in smartdns AdGuardHome mihomo; do
    pid=$(pidof "${bin}" 2>/dev/null)
    kv "${bin}" "${pid:-未运行}"
done

echo ""
echo "监听端口(53/1053/3721/5300/3000/9090):"
if command -v ss > /dev/null 2>&1; then
    ss -lnut 2>/dev/null | grep -E ":(53|1053|3721|5300|3000|9090)[[:space:]]" || echo "  无匹配"
elif command -v netstat > /dev/null 2>&1; then
    netstat -lnut 2>/dev/null | grep -E ":(53|1053|3721|5300|3000|9090)[[:space:]]" || echo "  无匹配"
else
    echo "  缺少 ss / netstat"
    for p in 53 1053 3721 5300 3000; do
        grep -q ":$(printf '%04X' "${p}") " /proc/net/tcp 2>/dev/null && echo "  tcp ${p} 在监听"
    done
fi

echo ""
echo "AGH 配置自检:"
if [ -x "${MODULE_PATH}/bin/AdGuardHome" ]; then
    agh_check_work="${TMP_PATH}/diag.agh.$$"
    mkdir -p "${agh_check_work}" 2>/dev/null
    agh_check_status=0
    agh_check=$("${MODULE_PATH}/bin/AdGuardHome" --check-config -c "${AGH_CONF}" -w "${agh_check_work}" 2>&1) || agh_check_status=$?
    rm -rf "${agh_check_work}" 2>/dev/null
    echo "${agh_check}" | sed 's/^/  /'
    kv "  check-config" "$([ ${agh_check_status} -eq 0 ] && echo PASS || echo "FAIL(${agh_check_status})")"
    kv "  schema_version" "$(grep -m1 '^schema_version:' "${AGH_CONF}" 2>/dev/null | awk '{print $2}')"
    if [ -s "${TMP_PATH}/agh.config.bad" ]; then
        kv "  已暂停自动拉起" "$(cat "${TMP_PATH}/agh.config.bad.reason" 2>/dev/null || echo 未知)"
    fi
    kv "  dns.port" "$(awk '/^dns:/{f=1} f&&/^  port:/{print $2; exit}' "${AGH_CONF}" 2>/dev/null)"
    echo "  upstream_dns:"
    awk '/^  upstream_dns:/{f=1;next} f&&/^    - /{print "    "$2} f&&!/^    - /{exit}' "${AGH_CONF}" 2>/dev/null | sed 's/^/  /'
else
    echo "  AdGuardHome 不可执行，跳过"
fi

echo ""
echo "服务日志尾部:"
# smartdns.log 是 SmartDNS 自己的运行日志(log-file ../../tmp/smartdns.log)，
# smartdns.out 只是 stdout/stderr。排查"上游慢"要看 smartdns.log，不是 .out。
for f in "${TMP_PATH}/AdGuardHome.log" "${TMP_PATH}/smartdns.log" "${TMP_PATH}/smartdns.out" "${TMP_PATH}/mihomo.log"; do
    if [ -f "${f}" ]; then
        echo "  --- ${f} (最后 15 行) ---"
        tail -n 15 "${f}" 2>/dev/null | sed 's/^/    /'
    fi
done

echo ""
echo "错误聚合(三个服务日志中的 error/warn):"
for f in "${TMP_PATH}/AdGuardHome.log" "${TMP_PATH}/smartdns.log"; do
    [ -f "${f}" ] || continue
    err_count=$(grep -icE "error|warn|fail|timeout" "${f}" 2>/dev/null)
    kv "  ${f##*/} 命中行数" "${err_count:-0}"
    grep -iE "error|warn|fail|timeout" "${f}" 2>/dev/null | tail -n 12 | sed 's/^/    /'
done

if [ -f "${TMP_PATH}/module.log" ]; then
    echo "  --- module.log 中的 ERROR (最后 15 条) ---"
    grep "ERROR" "${TMP_PATH}/module.log" 2>/dev/null | tail -n 15 | sed 's/^/    /'
fi

# ── 3. 防火墙规则 ────────────────────────────────────────
sec "3. 防火墙规则"

echo "IPv4 nat (DNS 劫持):"
iptables -w 100 -t nat -S REDIRECT_DNS 2>&1 | sed 's/^/  /'
iptables -w 100 -t nat -S OUTPUT 2>/dev/null | grep -E "REDIRECT|BLOCK" | sed 's/^/  OUTPUT: /'

echo ""
echo "DNS 入口(规则期望端口 vs 当前监听):"
sh "${MODULE_PATH}/scripts/iptables/dns.sh" check 2>&1 | sed 's/^/  /'

echo ""
echo "IPv6 filter (DNS 阻断，含计数):"
ip6tables -w 100 -t filter -L BLOCK_IPV6_DNS -v -n 2>&1 | sed 's/^/  /'
kv "  阻断方式" "$(cat "${TMP_PATH}/ipv6.block.mode" 2>/dev/null || echo 未记录)"

echo ""
echo "IPv6 nat 支持:"
# 必须区分「内核没有 nat 表」和「当前身份没有权限」：
# 权限不足时 ip6tables 返回非 0，直接看退出码会把后者误判成前者
v6nat_out=$(ip6tables -w 100 -t nat -L 2>&1)
case "${v6nat_out}" in
    *"Permission denied"*|*"must be root"*)
        echo "  无法判断(权限不足)" ;;
    *"can't initialize"*|*"does not exist"*|*"No such file"*)
        echo "  no(该内核无 ip6tables nat)" ;;
    *)
        echo "  yes" ;;
esac

echo ""
echo "TUN 转发规则:"
iptables -w 100 -S FORWARD 2>/dev/null | grep -E "Meta|tun" | sed 's/^/  /' || echo "  无"

# ── 4. 当前网络与 DNS 服务器 ─────────────────────────────
sec "4. 当前网络 / 系统 DNS"

net_type="未知"
if command -v cmd > /dev/null 2>&1; then
    wifi_status=$(cmd wifi status 2>/dev/null)
    case "${wifi_status}" in
        *"Wifi is enabled"*|*"enabled"*)
            ssid=$(echo "${wifi_status}" | sed -n 's/.*SSID: "\(.*\)".*/\1/p' | head -n 1)
            [ -n "${ssid}" ] && net_type="WiFi(${ssid})"
            ;;
    esac
fi
kv "网络类型" "${net_type}"

echo ""
echo "系统下发的 DNS 服务器(dumpsys connectivity):"
if command -v dumpsys > /dev/null 2>&1; then
    dumpsys connectivity 2>/dev/null | grep -oE "DnsAddresses: \[[^]]*\]" | head -3 | sed 's/^/  /'
else
    echo "  无 dumpsys"
fi

echo ""
echo "私人 DNS(Private DNS):"
if command -v settings > /dev/null 2>&1; then
    private_dns_mode=$(settings get global private_dns_mode 2>/dev/null)
    private_dns_host=$(settings get global private_dns_specifier 2>/dev/null)
    echo "  mode: ${private_dns_mode:-未知}  host: ${private_dns_host:-无}"
    case "${private_dns_mode}" in
        off|null|"") ;;
        *) echo "  >>> 已开启时会走 853 端口，不经过本模块的 53 重定向；计数不动时先检查这里" ;;
    esac
else
    echo "  无 settings 命令"
fi

echo ""
echo "IPv6 DNS 地址(系统配置):"
if command -v dumpsys > /dev/null 2>&1; then
    dumpsys connectivity 2>/dev/null | grep -oE "DnsAddresses: \[[^]]*\]" | head -3 | grep -oE "[0-9a-fA-F]{1,4}(:[0-9a-fA-F]{0,4}){2,}" | head -5 | sed 's/^/  /'
    echo "  (若上面有地址、而下面 counters 在涨，就是 WiFi 慢的主因)"
fi

echo ""
echo "接口 MTU:"
ip -o link 2>/dev/null | awk '{print "  "$2" mtu "$5}' | head -10

# ── 5. 解析耗时实测 ─────────────────────────────────────
sec "5. DNS 解析耗时实测(走模块链路)"

if command -v curl > /dev/null 2>&1; then
    for d in www.baidu.com www.qq.com github.com; do
        t=$(curl -s -o /dev/null -m 8 -w "%{time_namelookup}" "https://${d}/" 2>/dev/null)
        kv "  ${d}" "${t}s"
    done
else
    echo "  无 curl，改用 ping 首次解析"
    for d in www.baidu.com github.com; do
        ping -c 1 -W 3 "${d}" > /dev/null 2>&1 && echo "  ${d} 解析成功" || echo "  ${d} 解析失败/超时"
    done
fi

echo ""
echo "SmartDNS 关键参数:"
for k in "response-mode" "speed-check-mode" "rr-ttl-min" "dualstack-ip-selection" "cache-size"; do
    kv "  ${k}" "$(grep -m1 "^${k} " "${SD_CONF}" 2>/dev/null | cut -d' ' -f2-)"
done
echo ""
echo "模块设置:"
for k in SMARTDNS_RESPONSE_MODE SMARTDNS_SPEED_CHECK SMARTDNS_TTL_MIN SMARTDNS_DUALSTACK \
         BLOCK_IPV6_DNS MODULE_DNS_MODE LAN_ACCESS NETWORK_REFRESH BYPASS_ENABLE \
         MIHOMO_ENABLE AGH_ENABLE SMARTDNS_ENABLE; do
    kv "  ${k}" "$(cfg "${k}")"
done

# ── 6. IPv6 阻断增量采样 ───────────────────────────────
if [ "${WATCH_SEC}" -gt 0 ]; then
    sec "6. IPv6 DNS 阻断增量采样(${WATCH_SEC}s)"
    count_v6_block(){
        ip6tables -w 100 -t filter -L BLOCK_IPV6_DNS -v -n 2>/dev/null | \
            awk '/udp/ && (/DROP/ || /REJECT/) {sum += $1} END {print sum + 0}'
    }
    before=$(count_v6_block)
    echo "  起始计数: ${before:-0}"
    sleep "${WATCH_SEC}"
    after=$(count_v6_block)
    echo "  结束计数: ${after:-0}"
    delta=$(( ${after:-0} - ${before:-0} ))
    echo "  增量: ${delta} 个 IPv6 DNS 包被阻断"
    echo "  >>> 增量 > 0 且网络是 WiFi 时，说明系统在向 IPv6 DNS 发查询并被本模块拦截。"
    echo "      REJECT 会立即回退 IPv4；若诊断上方显示阻断方式为 DROP，则仍可能等超时。"
fi

echo ""
echo "服务停止取证(区分系统杀后台 / 模块自身停止):"
kv "  service.state" "$(cat "${TMP_PATH}/service.state" 2>/dev/null || echo 无)"
kv "  service.abnormal" "$(cat "${TMP_PATH}/service.abnormal" 2>/dev/null || echo 无)"
kv "  watchdog.heartbeat" "$(cat "${TMP_PATH}/watchdog.heartbeat" 2>/dev/null || echo 无)"
for service_name in smartdns AdGuardHome mihomo watchdog.sh; do
    service_pid=$(pidof "${service_name}" 2>/dev/null)
    [ -z "${service_pid}" ] && service_pid=$(pgrep -f "${service_name}" 2>/dev/null | head -n 1)
    if [ -n "${service_pid}" ]; then
        kv "  ${service_name} oom_score_adj" "$(cat "/proc/${service_pid}/oom_score_adj" 2>/dev/null)"
    fi
done
for f in "${TMP_PATH}/module.log" "${TMP_PATH}/module.log.1" "${TMP_PATH}/module.log.boot.1"; do
    [ -f "${f}" ] || continue
    echo "  --- ${f##*/} 中的 SERVICE-EVENT/ERROR (最后 20 条) ---"
    grep -E "SERVICE-EVENT|ERROR" "${f}" 2>/dev/null | tail -n 20 | sed 's/^/    /'
done

echo ""
echo "小米/系统后台限制线索:"
kv "  MIUI 版本" "$(getprop ro.miui.ui.version.name 2>/dev/null)"
kv "  Android 版本" "$(getprop ro.build.version.release 2>/dev/null)"
kv "  SELinux" "$(getenforce 2>/dev/null || echo 未知)"
if command -v dumpsys > /dev/null 2>&1; then
    echo "  deviceidle 白名单:"
    dumpsys deviceidle whitelist 2>/dev/null | grep -E "SAM|smartdns|AdGuardHome|mihomo" | sed 's/^/    /'
    echo "  最近 LMKD/ActivityManager 杀进程线索:"
    logcat -d -t 500 2>/dev/null | grep -iE "lowmemorykiller|lmkd|ActivityManager.*kill|Force stopping|Scheduling restart" | tail -n 20 | sed 's/^/    /'
else
    echo "  无 dumpsys，无法读取系统后台限制信息"
fi

echo ""
echo "建议采集命令(发生自动停止后立即执行):"
echo "  su -c 'sh ${MODULE_PATH}/scripts/diagnose.sh --watch 15'"
echo "  su -c 'logcat -d -t 1000 | grep -iE \"lmkd|ActivityManager|kill|Scheduling restart\"'"
echo "  su -c 'dumpsys deviceidle whitelist'"
echo "  小米设置中将 SAM/SmartDNS/AdGuardHome/Mihomo 设为无限制后台、关闭电池优化，并锁定最近任务"

echo ""
sep
echo "诊断结束。把整段输出回传即可定位。"
