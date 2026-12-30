# 加载基础脚本
source "/data/adb/modules/SAM/scripts/base.sh"

out_content=""

start_service="🟢已运行: "
stop_service="🔴已停止: "
services=(${SMARTDNS_BIN} ${AGH_BIN} ${MIHOMO_BIN})
for i in ${services[@]}
do
    isRun ${i} && {
        start_service+="[${i}]"
    } || {
        stop_service+="[${i}]"
    }
done
[ ${#start_service} -gt 15 ] && out_content+=${start_service}
[ ${#stop_service} -gt 15 ] && out_content+=" ${stop_service}"

out_content+=" 🤖Smart内核: "
mihomo -v | grep -q "smart" && out_content+="[✅]" || out_content+="[❌]"

out_content+=" ⚙️模式: "
if [ ${ENABLE_WHITELIST} = true ]; then
    [ ${WHITELIST_MODE} = 1 ] && out_content+="[白名单 1]" || out_content+="[白名单 2]"
else
    out_content+="[黑名单]"
fi

out_content+=" 📊监控: "
isRun "${INOTIFY_PATH}/module.sh" && out_content+="[模块✅]" || out_content+="[模块❌]"
isRun "${INOTIFY_PATH}/host.sh" && out_content+="[Hosts✅]" || out_content+="[Hosts❌]"

out_content+=" 🌐Host: "
if [ "${HOST_ENABLE}" = true ]; then
    out_content+="[${HOST_METHOD}]"
else
    out_content+="[已禁用]"
fi
out_content+=" 🚦直通: "
[ "${BYPASS_ENABLE}" = true ] && out_content+="[已开启]" || out_content+="[已关闭]"
out_content+=" 🏠局域网: "
[ "${LAN_ACCESS}" = true ] && out_content+="[已开放]" || out_content+="[仅本机]"
out_content+=" 🛡️IPv6DNS: "
[ "${BLOCK_IPV6_DNS}" = true ] && out_content+="[已阻断]" || out_content+="[放行]"
out_content+=" ⏰定时: "
[ ${CRONTAB_ENABLE} = true ] && out_content+="[已启用]" || out_content+="[已禁用]"
out_content+=" 🩺守护: "
if pgrep -f "${SCRIPTS_PATH}/watchdog.sh" >/dev/null 2>&1; then
    [ ${#stop_service} -gt 15 ] && out_content+="[存活·缺服务]" || out_content+="[存活]"
    # 守护已回来: 清掉 desc 自己写下的缺失标记(不动其它来源的异常标记)
    if [ -f "${TMP_PATH}/service.abnormal" ] && grep -q "desc-watchdog-missing" "${TMP_PATH}/service.abnormal" 2>/dev/null; then
        rm -f "${TMP_PATH}/service.abnormal" 2>/dev/null || true
    fi
else
    out_content+="[缺失]"
    # 描述刷新时发现守护缺失：只在模块自称 running 时记事件并触发拉起，
    # 停止态(stopped*/stopped-by-wifi)不拉起，避免把用户主动停掉的服务又拉活
    case "$(cat "${TMP_PATH}/service.state" 2>/dev/null)" in
        running)
            # 打上异常标记: diagnose/collect 的 service.abnormal 段能直接看到这次缺失，
            # 并把当时缺的具体服务名(如 [mihomo])一起写进去
            down_services=$(echo "${stop_service}" | sed 's/🔴已停止: //')
            [ -z "${down_services}" ] && down_services="none"
            echo "desc-watchdog-missing $(date '+%Y-%m-%d %H:%M:%S') down=${down_services}" > "${TMP_PATH}/service.abnormal" 2>/dev/null || true
            # 同步刷新诊断缓存(tmp/diag.view)，WebUI 进页面就能看到这次缺失的结论
            desc_diag_out=$(sh "${SCRIPTS_PATH}/diagnose.sh" --view 2>/dev/null)
            desc_conclusion=$(echo "${desc_diag_out}" | sed -n 's/^conclusion=//p' | head -n 1)
            # 事件行带上诊断结论前缀([最近有守护缺失] ...)，日志里一条就能看出当时状态，
            # 无需再回查 diag.view
            if [ -n "${desc_conclusion}" ]; then
                record_service_event "desc: watchdog missing down=${down_services} conclusion=${desc_conclusion}"
            else
                record_service_event "desc: watchdog missing down=${down_services}"
            fi
            log "e" "描述刷新: 守护进程缺失，触发拉起 supervisor/watchdog"
            if [ "${SAM_DESC_NO_SPAWN:-0}" != "1" ]; then
                if pgrep -f "${SCRIPTS_PATH}/supervisor.sh" >/dev/null 2>&1; then
                    detach_exec sh "${SCRIPTS_PATH}/watchdog.sh" >/dev/null 2>&1
                else
                    detach_exec sh "${SCRIPTS_PATH}/supervisor.sh" >/dev/null 2>&1
                fi
            fi
            ;;
        *)
            ;;
    esac
fi

out_content+=" 📢注意: 所有服务默认账号和密码都是root"

sed -i "s/description=.*/description=${out_content}/g" "${MODULE_PATH}/module.prop"

log "i" "更新模块描述"