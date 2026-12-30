#!/system/bin/sh
# watchdog 的监督进程
# 职责: 只做一件事——watchdog 不在了就重新拉起；不碰服务、规则与配置
# 启动: KernelSU 由 initrc/sam.rc 交 init 托管；Magisk 或未加载 initrc 时
#       由 scripts/service.sh start 兜底拉起

source "/data/adb/modules/SAM/scripts/base.sh"

sam_lock_acquire "supervisor_instance" 2 || exit 0
trap 'sam_lock_release "supervisor_instance"' EXIT
trap 'sam_lock_release "supervisor_instance"; exit 0' HUP INT TERM

protect_process "$$"

log "i" "监督进程已启动(每 30 秒确认 watchdog 存活)"
while true; do
    if ! pgrep -f "${SCRIPTS_PATH}/watchdog.sh" > /dev/null 2>&1; then
        case "$(cat "${TMP_PATH}/service.state" 2> /dev/null)" in
            stopped*) ;;
            *)
                log "e" "监督: watchdog 不在运行，重新拉起"
                record_service_event "supervisor restart watchdog"
                detach_exec sh "${SCRIPTS_PATH}/watchdog.sh" > /dev/null 2>&1
                ;;
        esac
    fi
    sleep 30
done
