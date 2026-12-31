#!/system/bin/sh
# 守护循环 - 每 5 秒自检一次
# 1. 服务掉线自动拉起(退避 6 轮 = 30 秒)
# 2. DNS 重定向链 / IPv6 阻断 / TUN 转发 / IP 屏蔽规则被清自动重建(每 10 秒检查一次)；直通模式撤销劫持
# 3. 日志超限自动轮转(保留尾 200 行)
# 4. setting.conf 运行指纹变化触发受控 reload
# 5. boot.count 补写，区分整组进程被清理与系统重启
#
# scripts/service.sh stop 会写 stopped，守护看到 stopped 只休眠、不拉起

source "/data/adb/modules/SAM/scripts/base.sh"

sam_lock_acquire "watchdog_instance" 2 || exit 0
trap 'log "e" "守护循环收到退出信号，已停止"; sam_lock_release "watchdog_instance"; exit 0' HUP INT TERM

STATE_FILE="${TMP_PATH}/service.state"
SETTING_FILE="${MODULE_PATH}/setting.conf"
LOG_MAX_SIZE=102400
BACKOFF_ROUNDS=6

if ! has_cmd pgrep && ! has_cmd pidof; then
    log "e" "缺少 pgrep/pidof，守护循环退出(避免反复重启服务)"
    exit 0
fi

protect_process "$$"

# 记录本次启动时的系统 boot_count；若变化把旧值写 boot.count.previous 并记事件
record_boot_count(){
    boot_now=$(settings get global boot_count 2> /dev/null)
    case "${boot_now}" in
        ''|null|*[!0-9]*) return 0 ;;
    esac
    boot_prev=$(cat "${TMP_PATH}/boot.count" 2> /dev/null)
    case "${boot_prev}" in
        ''|null|*[!0-9]*) boot_prev="" ;;
    esac
    if [ -n "${boot_prev}" ] && [ "${boot_prev}" != "${boot_now}" ]; then
        printf '%s\n' "${boot_prev}" > "${TMP_PATH}/boot.count.previous" 2> /dev/null
        record_service_event "boot count changed ${boot_prev} -> ${boot_now} (system/framework restarted)"
    fi
    printf '%s\n' "${boot_now}" > "${TMP_PATH}/boot.count" 2> /dev/null
}
record_boot_count

# 影响运行进程/端口/防火墙/Hosts 生效面的设置指纹
runtime_config_fingerprint(){
    printf '%s\n' \
        "${SMARTDNS_ENABLE}" "${AGH_ENABLE}" "${MIHOMO_ENABLE}" \
        "${AGH_DNS_PORT}" "${MIHOMO_DNS_PORT}" "${MODULE_DNS_MODE}" \
        "${HOST_ENABLE}" "${HOST_METHOD}" \
        "${MIHOMO_DNS_MODE}" "${TUN_DEVICE}" "${BLOCK_IPV6_DNS}" \
        "${IP_IPTABLES}" "${CRONTAB_ENABLE}" "${AD_BLOCK_ENABLE}" \
        "${BYPASS_ENABLE}" "${LAN_ACCESS}" "${NETWORK_REFRESH}" \
        "${SMARTDNS_RESPONSE_MODE}" "${SMARTDNS_SPEED_CHECK}" \
        "${SMARTDNS_TTL_MIN}" "${SMARTDNS_DUALSTACK}" \
        "${SUB_URL[*]}" "${EXCLUDE_NODE}" "${ENABLE_WHITELIST}" \
        "${WHITELIST_MODE}" "${BLACKLIST_WIFI[*]}"
}

# 日志轮转: 保留最后 200 行而不是整份清空
rotate_log(){
    [ -f "${LOG_FILE}" ] || return 0
    [ "$(wc -c < "${LOG_FILE}")" -ge ${LOG_MAX_SIZE} ] || return 0
    tail -n 200 "${LOG_FILE}" > "${LOG_FILE}.rot" 2> /dev/null && mv -f "${LOG_FILE}.rot" "${LOG_FILE}"
}

# 服务 stdout 用 O_APPEND 打开，不能 mv(进程仍写旧 inode): 取尾部后原地截断重写
rotate_append_log(){
    rotate_target="${1}"
    [ -f "${rotate_target}" ] || return 0
    [ "$(wc -c < "${rotate_target}")" -ge ${LOG_MAX_SIZE} ] || return 0
    tail -n 200 "${rotate_target}" > "${rotate_target}.rot" 2> /dev/null && \
        cat "${rotate_target}.rot" > "${rotate_target}" 2> /dev/null
    rm -f "${rotate_target}.rot"
}

rotate_all_logs(){
    rotate_log
    rotate_append_log "${TMP_PATH}/smartdns.log"
    rotate_append_log "${TMP_PATH}/${AGH_BIN}.log"
    rotate_append_log "${TMP_PATH}/${MIHOMO_BIN}.log"
}

# 清理过期的 tmp 诊断残留: install.warn / service.abnormal(仅守护缺失标记) / diag.view，超过 30 天丢弃
cleanup_stale_tmp(){
    cs_now=$(date +%s)
    cs_n=0
    cs_names=""
    # 清前先读旧戳(本轮可能把 cleanup.stamp 自己清掉)，写进新戳做「上一次」对照
    cs_prev_at=$(sed -n 's/^cleanup_at=\([0-9]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
    cs_prev_n=$(sed -n 's/.*cleanup_count=\([0-9]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
    cs_prev_names=$(sed -n 's/.*cleanup_names=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
    cs_prev_full=$(sed -n 's/.*cleanup_full=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
    case "${cs_prev_at}" in ''|*[!0-9]*) cs_prev_at="none" ;; esac
    case "${cs_prev_n}" in ''|*[!0-9]*) cs_prev_n="0" ;; esac
    case "${cs_prev_names}" in ''|null) cs_prev_names="none" ;; esac
    case "${cs_prev_full}" in ''|null) cs_prev_full="none" ;; esac
    cs_prev_boot=$(sed -n 's/.*cleanup_boot=\([^ ]*\).*/\1/p' "${TMP_PATH}/cleanup.stamp" 2> /dev/null | head -n 1)
    case "${cs_prev_boot}" in ''|*[!0-9]*) cs_prev_boot="none" ;; esac
    for cs_f in install.warn service.abnormal diag.view cleanup.stamp desc-fail.stamp backup.stamp backup.retry.stamp; do
        cs_path="${TMP_PATH}/${cs_f}"
        [ -f "${cs_path}" ] || continue
        if [ "${cs_f}" = "service.abnormal" ]; then
            grep -q "desc-watchdog-missing" "${cs_path}" 2> /dev/null || continue
        fi
        cs_mtime=$(stat -c %Y "${cs_path}" 2> /dev/null)
        case "${cs_mtime}" in
            ''|*[!0-9]*) continue ;;
        esac
        case "${cs_f}" in
            backup.stamp|backup.retry.stamp)
                cs_limit=604800
                cs_label="7 天"
                ;;
            *)
                cs_limit=2592000
                cs_label="30 天"
                ;;
        esac
        if [ $((cs_now - cs_mtime)) -ge ${cs_limit} ]; then
            rm -f "${cs_path}" 2> /dev/null
            cs_n=$((cs_n + 1))
            if [ -z "${cs_names}" ]; then
                cs_names="${cs_f}"
            else
                cs_names="${cs_names},${cs_f}"
            fi
            log "i" "守护: 清理过期 ${cs_f}(超过 ${cs_label})"
        fi
    done
    if [ ${cs_n} -gt 0 ]; then
        log "i" "守护: 清理 ${cs_n} 个过期 tmp 文件"
        # 名单超 6 项时截断显示(尾缀 (+N))，完整名单另存 cleanup_full，避免长行挤爆监控卡
        cs_full="${cs_names}"
        if [ ${cs_n} -gt 6 ]; then
            cs_short=$(printf '%s' "${cs_full}" | awk -F, '{s=""; for(i=1;i<=6 && i<=NF;i++){s=(s=="")?$i:(s","$i)}; print s}')
            cs_names="${cs_short}(+$((cs_n - 6)))"
        fi
        # 记下这次清理发生在哪次开机(boot.count)，监控卡据此打「本次开机」标记
        cs_boot=$(cat "${TMP_PATH}/boot.count" 2> /dev/null)
        case "${cs_boot}" in ''|*[!0-9]*) cs_boot="none" ;; esac
        printf 'cleanup_at=%s cleanup_count=%s cleanup_names=%s cleanup_full=%s cleanup_boot=%s cleanup_prev_at=%s cleanup_prev_count=%s cleanup_prev_boot=%s cleanup_prev_names=%s cleanup_prev_full=%s\n' "$(date +%s)" "${cs_n}" "${cs_names}" "${cs_full}" "${cs_boot}" "${cs_prev_at}" "${cs_prev_n}" "${cs_prev_boot}" "${cs_prev_names}" "${cs_prev_full}" > "${TMP_PATH}/cleanup.stamp" 2> /dev/null
    fi
}

any_dns_service(){
    isRun ${SMARTDNS_BIN} || isRun ${AGH_BIN} || isRun ${MIHOMO_BIN}
}

sd_backoff=0
agh_backoff=0
mihomo_backoff=0
service_state_changed=0
bypass_switched=""
no_dns_cleaned=""

# 服务存活检查 + 掉线拉起(退避 6 轮，避免每 5 秒刷日志 + 反复 fork)
ensure_service(){
    if [ "${SMARTDNS_ENABLE}" = "true" ]; then
        if isRun ${SMARTDNS_BIN}; then
            sd_backoff=0
        elif [ ${sd_backoff} -eq 0 ]; then
            log "e" "守护: ${SMARTDNS_BIN} 掉线，重新拉起"
            record_service_event "watchdog start ${SMARTDNS_BIN}"
            ${SERVICE_PATH}/sd.sh start
            sd_backoff=1
            service_state_changed=1
        else
            sd_backoff=$((sd_backoff + 1))
            [ ${sd_backoff} -ge ${BACKOFF_ROUNDS:-6} ] && sd_backoff=0
        fi
    fi
    if [ "${AGH_ENABLE}" = "true" ]; then
        if isRun ${AGH_BIN}; then
            agh_backoff=0
        elif [ ${agh_backoff} -eq 0 ]; then
            log "e" "守护: ${AGH_BIN} 掉线，重新拉起"
            record_service_event "watchdog start ${AGH_BIN}"
            ${SERVICE_PATH}/agh.sh start
            agh_backoff=1
            service_state_changed=1
        else
            agh_backoff=$((agh_backoff + 1))
            [ ${agh_backoff} -ge ${BACKOFF_ROUNDS:-6} ] && agh_backoff=0
        fi
    fi
    if mihomo_expected; then
        if isRun ${MIHOMO_BIN}; then
            mihomo_backoff=0
        elif [ ${mihomo_backoff} -eq 0 ]; then
            log "e" "守护: ${MIHOMO_BIN} 掉线，重新拉起"
            record_service_event "watchdog start ${MIHOMO_BIN}"
            ${SERVICE_PATH}/mihomo.sh start
            mihomo_backoff=1
            service_state_changed=1
        else
            mihomo_backoff=$((mihomo_backoff + 1))
            [ ${mihomo_backoff} -ge ${BACKOFF_ROUNDS:-6} ] && mihomo_backoff=0
        fi
    fi
}

# 当前 DNS 入口端口(与 scripts/iptables/dns.sh 判定同序)
current_dns_port(){
    port=""
    if [ "${MODULE_DNS_MODE}" = "1" ] && [ "${AGH_ENABLE}" = "true" ] && isRun ${AGH_BIN}; then
        port=${AGH_DNS_PORT}
    elif [ "${MIHOMO_ENABLE}" = "false" ] && [ "${AGH_ENABLE}" = "true" ] && isRun ${AGH_BIN}; then
        port=${AGH_DNS_PORT}
    elif [ "${MODULE_DNS_MODE}" = "2" ] && [ "${MIHOMO_ENABLE}" = "true" ] && isRun ${MIHOMO_BIN}; then
        port=${MIHOMO_DNS_PORT}
    elif [ "${MODULE_DNS_MODE}" = "false" ] && [ "${AGH_ENABLE}" = "false" ] && isRun ${SMARTDNS_BIN}; then
        port=$(sed -n 's/^bind .*:\([0-9][0-9]*\).*$/\1/p' "${SMARTDNS_CONF}" 2> /dev/null | head -n 1)
    fi
    echo "${port}"
}

# DNS 重定向链 / IPv6 阻断自愈
ensure_dns_rules(){
    # 直通模式: 撤销 DNS 劫持，不重建任何重定向/阻断规则
    if [ "${BYPASS_ENABLE}" = "true" ]; then
        if [ "${bypass_switched}" != "on" ]; then
            log "i" "守护: 直通模式开启，撤销 DNS 劫持并暂停 Mihomo"
            ${IPTABLES_PATH}/dns.sh disable
            bypass_switched="on"
        fi
        if isRun ${MIHOMO_BIN}; then
            ${SERVICE_PATH}/mihomo.sh stop
            ${IPTABLES_PATH}/mihomo.sh del
            mihomo_backoff=0
        fi
        return 0
    fi

    # 从直通切回正常过滤: 立即重建规则
    if [ "${bypass_switched}" = "on" ]; then
        log "i" "守护: 直通模式关闭，恢复 DNS 劫持"
        bypass_switched=""
        service_state_changed=1
    fi

    ${IPTABLES_PATH}/dns.sh check > /dev/null 2>&1
    dns_check_rc=$?
    case ${dns_check_rc} in
        2)
            # 有进程但端口没在监听: 清理一次避免 DNS 黑洞
            if [ "${no_dns_cleaned}" != "1" ]; then
                log "e" "守护: 有 DNS 进程但端口未监听，移除重定向避免黑洞"
                ${IPTABLES_PATH}/dns.sh disable
                no_dns_cleaned=1
            fi
            ;;
        *)
            if [ ${dns_check_rc} -ne 0 ]; then
                log "i" "守护: DNS 重定向链缺失或端口不匹配，重新添加"
                ${IPTABLES_PATH}/dns.sh enable
            fi
            no_dns_cleaned=""
            ;;
    esac

    if [ "${BLOCK_IPV6_DNS}" = "true" ]; then
        ${ip6tables_w} -t filter -C OUTPUT -j BLOCK_IPV6_DNS > /dev/null 2>&1 || {
            log "i" "守护: IPv6 DNS 阻断规则丢失，重新添加"
            ${IPTABLES_PATH}/dns.sh enable
        }
        # 只有跳转存在还不够: 链体为空时等于没有阻断
        if ${ip6tables_w} -t filter -L BLOCK_IPV6_DNS > /dev/null 2>&1; then
            ${ip6tables_w} -t filter -L BLOCK_IPV6_DNS -n 2>/dev/null | grep -qE "DROP|REJECT" || {
                log "i" "守护: IPv6 DNS 阻断链为空，重新添加"
                ${IPTABLES_PATH}/dns.sh enable
            }
        fi
    else
        # 只清理 IPv6 侧规则: disable 会连带删掉 IPv4 的 REDIRECT_DNS
        ${ip6tables_w} -t filter -C OUTPUT -j BLOCK_IPV6_DNS > /dev/null 2>&1 && {
            log "i" "守护: IPv6 DNS 阻断已关闭，清理旧规则"
            ${IPTABLES_PATH}/dns.sh disablev6
        }
        ${ip6tables_w} -t nat -L REDIRECT_IPV6_DNS > /dev/null 2>&1 && {
            log "i" "守护: IPv6 DNS 重定向链残留，清理"
            ${IPTABLES_PATH}/dns.sh disablev6
        }
    fi
}

# IP 屏蔽规则自愈(ip.sh 直接在 OUTPUT 里按 IP 加 DROP 规则)
ensure_ip_rules(){
    ip_script="${IPTABLES_PATH}/ip.sh"
    probe_ip=$(sed -n '/^REJECT_IP_LIST="/,/^"$/p' "${ip_script}" 2>/dev/null | \
        grep -Eo '^([0-9]{1,3}\.){3}[0-9]{1,3}$' | head -n 1)
    [ -n "${probe_ip}" ] || return 0

    if [ "${IP_IPTABLES}" = "true" ]; then
        ${iptables_w} -C OUTPUT -d "${probe_ip}" -j DROP > /dev/null 2>&1 && return 0
        log "i" "守护: IP 屏蔽规则缺失，重新添加"
        ${IPTABLES_PATH}/ip.sh enable
    else
        ${iptables_w} -C OUTPUT -d "${probe_ip}" -j DROP > /dev/null 2>&1 && {
            log "i" "守护: IP 屏蔽已关闭，清理旧规则"
            ${IPTABLES_PATH}/ip.sh disable
        }
    fi
}

# TUN 转发规则丢失则重建
ensure_tun_rules(){
    isRun ${MIHOMO_BIN} || return 0
    tun_rule_missing=0
    ${iptables_w} -C FORWARD -o ${TUN_DEVICE} -j ACCEPT > /dev/null 2>&1 || tun_rule_missing=1
    ${iptables_w} -C FORWARD -i ${TUN_DEVICE} -j ACCEPT > /dev/null 2>&1 || tun_rule_missing=1
    if ${ip6tables_w} -L FORWARD > /dev/null 2>&1; then
        ${ip6tables_w} -C FORWARD -o ${TUN_DEVICE} -j ACCEPT > /dev/null 2>&1 || tun_rule_missing=1
        ${ip6tables_w} -C FORWARD -i ${TUN_DEVICE} -j ACCEPT > /dev/null 2>&1 || tun_rule_missing=1
    fi
    [ ${tun_rule_missing} -eq 0 ] && return 0
    log "i" "守护: TUN 转发规则缺失，重新添加"
    ${IPTABLES_PATH}/mihomo.sh add
}

# 初始状态: 没有状态文件时视为运行中
[ -f "${STATE_FILE}" ] || echo running > "${STATE_FILE}"

loop_count=0
setting_sum=""
runtime_print=""
runtime_print=$(runtime_config_fingerprint)
log "i" "守护循环已启动(每 5 秒自检)"
date +%s > "${TMP_PATH}/watchdog.heartbeat" 2> /dev/null

while true; do
    loop_count=$((loop_count + 1))
    date +%s > "${TMP_PATH}/watchdog.heartbeat" 2> /dev/null

    # 模块更新会换 tmp 目录，boot.count 随之丢失；缺文件就补写
    [ -f "${TMP_PATH}/boot.count" ] || record_boot_count

    # 手动停止 / WiFi 黑名单触发的停止都不自动拉起
    case "$(cat "${STATE_FILE}" 2> /dev/null)" in
        stopped*)
            sleep 5
            continue
            ;;
    esac

    # 与 service.sh 的 start/stop/restart/reload 互斥: 不能只在一轮开头看一次状态
    if ! sam_lock_acquire "service" 5; then
        sleep 5
        continue
    fi
    export SAM_SERVICE_LOCK_HELD=1

    # 拿到锁后再确认一次状态，避免刚好在等待锁时用户停止
    case "$(cat "${STATE_FILE}" 2> /dev/null)" in
        stopped*)
            sam_lock_release "service"
            sleep 5
            continue
            ;;
    esac

    if [ $((loop_count % 2)) -eq 0 ]; then
        rotate_all_logs
    fi

    # 每 12 轮(约 60 秒)刷一次 module.prop 描述段，避免同步覆盖后描述段空窗
    if [ $((loop_count % 12)) -eq 0 ]; then
        if [ -x /system/bin/sh ]; then desc_sh=/system/bin/sh; else desc_sh=sh; fi
        SAM_DESC_NO_SPAWN=1 ${desc_sh} "${SCRIPTS_PATH}/update/desc.sh" > /dev/null 2>&1
        desc_rc=$?
        if [ ${desc_rc} -ne 0 ]; then
            # 失败只按小时记一次，避免每 12 轮刷日志
            df_last=$(cat "${TMP_PATH}/desc-fail.stamp" 2> /dev/null)
            case "${df_last}" in ''|*[!0-9]*) df_last=0 ;; esac
            df_now=$(date +%s)
            if [ $((df_now - df_last)) -ge 3600 ]; then
                echo "${df_now}" > "${TMP_PATH}/desc-fail.stamp" 2> /dev/null
                log "e" "守护: 刷新模块描述失败"
            fi
        else
            rm -f "${TMP_PATH}/desc-fail.stamp" 2> /dev/null
        fi
    fi

    cleanup_stale_tmp

    # 每天自动备份一次配置(BACKUP_CONF=true)；失败按小时重试，避免每轮刷日志
    if [ "${BACKUP_CONF}" = "true" ]; then
        backup_now=$(date +%s)
        backup_last=$(cat "${TMP_PATH}/backup.stamp" 2> /dev/null)
        [ -z "${backup_last}" ] && backup_last=0
        backup_retry=$(cat "${TMP_PATH}/backup.retry.stamp" 2> /dev/null)
        [ -z "${backup_retry}" ] && backup_retry=0
        if [ $((backup_now - backup_last)) -ge 86400 ] && [ $((backup_now - backup_retry)) -ge 3600 ]; then
            if sh "${SCRIPTS_PATH}/backup.sh" save > /dev/null 2>&1; then
                echo "${backup_now}" > "${TMP_PATH}/backup.stamp" 2> /dev/null
                rm -f "${TMP_PATH}/backup.retry.stamp" 2> /dev/null
                log "i" "守护: 每日自动备份完成"
            else
                echo "${backup_now}" > "${TMP_PATH}/backup.retry.stamp" 2> /dev/null
                log "e" "守护: 自动备份失败，1 小时后重试"
            fi
        fi
    fi

    # 配置指纹: setting.conf 变化后重读，运行值变化才 reload
    new_sum=$(cksum "${SETTING_FILE}" 2> /dev/null)
    if [ "${new_sum}" != "${setting_sum}" ]; then
        setting_sum="${new_sum}"
        source "${SETTING_FILE}" 2> /dev/null
        [ -z "${HOST_METHOD}" ] && HOST_METHOD="dns"
        new_print=$(runtime_config_fingerprint)
        if [ -n "${runtime_print}" ] && [ "${new_print}" != "${runtime_print}" ]; then
            log "i" "守护: 配置运行指纹变化，执行受控 reload"
            runtime_print="${new_print}"
            # service.sh reload 自己会拿 service 锁，这里先释放避免自锁
            unset SAM_SERVICE_LOCK_HELD
            sam_lock_release "service"
            sh "${SCRIPTS_PATH}/service.sh" reload > /dev/null 2>&1
            service_state_changed=1
            sleep 5
            continue
        else
            runtime_print="${new_print}"
        fi
    fi

    ensure_service

    if [ ${service_state_changed} -eq 1 ] || [ $((loop_count % 2)) -eq 0 ]; then
        ensure_dns_rules
        ensure_tun_rules
        ensure_ip_rules
        service_state_changed=0
    fi

    sam_lock_release "service"
    sleep 5
done
