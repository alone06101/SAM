#!/system/bin/sh
# 加载基础脚本
source "/data/adb/modules/SAM/scripts/base.sh"

EVENT=$1
MONITOR_DIR=$2
MONITOR_FILE=$3

# 日志文件
LOG_FILE="${TMP_PATH}/hosts.log"

# 监听 etc 目录时只处理 hosts 本身的变更；兼容旧版直接监听文件(此时 $3 为空)
if [ -n "${MONITOR_FILE}" ] && [ "${MONITOR_FILE}" != "hosts" ]; then
    exit 0
fi

# mv 会先产生 moved_to，保存则产生 close_write/modify；
# 这些事件都意味着磁盘 hosts 已换新内容，需按当前模式重新生效
case "${EVENT}" in
    m|0|w)
        [ "${HOST_ENABLE}" = "true" ] || exit 0
        log "i" "检测到 hosts 文件发生改变"
        if hosts_dns_enabled; then
            log "i" "重新生成 AGH Hosts DNS 重写规则"
            if sh "${UPDATE_PATH}/agh_hosts.sh" sync; then
                log "i" "DNS 重写规则已同步"
            else
                log "e" "DNS 重写规则同步失败"
            fi
        elif hosts_mount_enabled; then
            log "i" "重新挂载 hosts 文件"
            if remount_hosts; then
                log "i" "重新挂载成功"
            else
                log "e" "重新挂载失败"
            fi
        fi
        ;;
esac
