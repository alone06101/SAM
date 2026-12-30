#!/system/bin/sh
# 加载基础脚本
source "/data/adb/modules/SAM/scripts/base.sh"

# 服务状态文件(守护循环据此决定是否自动拉起)
STATE_FILE="${TMP_PATH}/service.state"

# 确保守护循环与监督进程在运行
ensure_watchdog(){
    if ! pgrep -f "${SCRIPTS_PATH}/watchdog.sh" > /dev/null 2>&1; then
        detach_exec sh "${SCRIPTS_PATH}/watchdog.sh" > /dev/null 2>&1
    fi
    if ! pgrep -f "${SCRIPTS_PATH}/supervisor.sh" > /dev/null 2>&1; then
        detach_exec sh "${SCRIPTS_PATH}/supervisor.sh" > /dev/null 2>&1
    fi
}

# 启动
start(){
    # WiFi 黑名单优先于手动/自动启动，避免黑名单网络下被 boot/watchdog 拉起
    wifi_blacklist_state
    wifi_state_rc=$?
    if [ ${wifi_state_rc} -eq 0 ]; then
        echo "stopped-by-wifi" > "${STATE_FILE}"
        record_service_event "start skipped: WiFi blacklist matched"
        log "i" "当前 WiFi 在黑名单中，跳过启动"
        return 0
    elif [ ${wifi_state_rc} -eq 2 ]; then
        case "$(cat "${STATE_FILE}" 2> /dev/null)" in
            stopped-by-wifi*)
                record_service_event "start blocked: WiFi state unknown while stopped-by-wifi"
                log "e" "WiFi 状态未知且此前因黑名单停止，保持停止"
                return 0
                ;;
        esac
        record_service_event "start warning: WiFi state unknown"
        log "e" "WiFi 状态未知，仍尝试启动；若当前应在黑名单请检查 WiFi 查询权限"
    fi

    # 补齐 SmartDNS 的 PATH 软链与 musl 解释器软链(软重启/临时 root 下开机脚本不会执行)
    ensure_module_links

    # Hosts 生效面准备: dns=启动 AGH 前登记本地过滤器; mount=重挂 hosts; 关闭=清干净
    if hosts_dns_enabled; then
        [ "${AGH_ENABLE}" = "true" ] || log "e" "HOST_METHOD=dns 依赖 AdGuardHome，当前 AGH_ENABLE=${AGH_ENABLE}，Hosts 规则不会生效"
        ${UPDATE_PATH}/agh_hosts.sh sync
    elif hosts_mount_enabled; then
        ${UPDATE_PATH}/agh_hosts.sh clear
        remount_hosts
    else
        ${UPDATE_PATH}/agh_hosts.sh clear
        hosts_mounted && umount_hosts
    fi

    # 启动 SmartDNS
    ${SERVICE_PATH}/sd.sh start
    if [ "${BYPASS_ENABLE}" = "true" ]; then
        # 直通模式的目的: 系统改用网络下发的 DNS。
        # Mihomo 的 TUN(auto-route + dns-hijack) 会在路由层继续劫持 DNS，必须停掉；
        # 只保留 SmartDNS/AdGuardHome 供 WebUI 查看与订阅更新
        log "i" "直通模式已开启: 暂停 ${MIHOMO_BIN}、跳过 DNS 劫持"
        ${SERVICE_PATH}/mihomo.sh stop
        ${IPTABLES_PATH}/mihomo.sh del
        ${SERVICE_PATH}/agh.sh start
    elif [ ${MODULE_DNS_MODE} = 2 ]; then
        # 启动 AdGuardHome
        ${SERVICE_PATH}/agh.sh start
        # 启动 Mihomo
        ${SERVICE_PATH}/mihomo.sh start
    else
        # 启动 Mihomo
        ${SERVICE_PATH}/mihomo.sh start
        # 启动 AdGuardHome
        ${SERVICE_PATH}/agh.sh start
    fi
    # 添加 DNS 规则(直通模式下不劫持，服务进程与 WebUI 照常运行)
    if [ "${BYPASS_ENABLE}" = "true" ]; then
        log "i" "直通模式已开启，跳过 DNS 劫持规则"
    else
        ${IPTABLES_PATH}/dns.sh enable
    fi
    # 添加屏蔽 IP 规则
    [ ${IP_IPTABLES} = true ] && ${IPTABLES_PATH}/ip.sh enable
    # 启动 crontabs
    ${SERVICE_PATH}/crontabs.sh start
    # 屏蔽 App 广告文件: 关闭开关时恢复已屏蔽的文件
    if [ "${AD_BLOCK_ENABLE}" = "true" ]; then
        ${SCRIPTS_PATH}/ad.sh block
    else
        ${SCRIPTS_PATH}/ad.sh recovery
    fi
    # 判断 host 启用，则更新 host(更新后按 HOST_METHOD 同步到生效面)
    if [ "${HOST_ENABLE}" = true ]; then
        ${UPDATE_PATH}/host.sh update
    fi
    # 更新描述
    ${UPDATE_PATH}/desc.sh
    record_service_event "start complete"
}

# 停止
stop(){
    # 停止 SmartDNS
    ${SERVICE_PATH}/sd.sh stop
    # 停止 AdGuardHome
    ${SERVICE_PATH}/agh.sh stop
    # 停止 Mihomo
    ${SERVICE_PATH}/mihomo.sh stop
    # 删除 DNS 规则
    ${IPTABLES_PATH}/dns.sh disable
    # 删除 TUN 规则
    ${IPTABLES_PATH}/mihomo.sh del
    # 添加屏蔽 IP 规则
    [ ${IP_IPTABLES} = true ] && ${IPTABLES_PATH}/ip.sh disable
    # 停止 crontabs
    ${SERVICE_PATH}/crontabs.sh stop
    # 停止状态清理 Hosts 生效面(摘残留挂载，清 DNS 重写)
    if hosts_dns_enabled; then
        ${UPDATE_PATH}/agh_hosts.sh clear
    fi
    if hosts_mounted; then
        umount_hosts
    fi
    # 更新描述
    ${UPDATE_PATH}/desc.sh
    record_service_event "stop complete"
}

# 添加指令
# 所有入口都拿 "service" 目录锁: 与 watchdog 的守护循环互斥，避免 stop/start 与自愈同时改状态
case "$1" in
    # 启动
    start)
        [ -d "${TMP_PATH}" ] || mkdir -p "${TMP_PATH}"
        # 跨重启保留清单(见 setting.sh 的 TMP_KEEP_LIST): 先挪成点前缀(* 不匹配隐藏文件)，rm 后挪回
        # 变量为空/缺项时回落内置默认，避免 setting.sh 被改坏后连兜底都没有
        sr_keep="${TMP_KEEP_LIST:-}"
        [ -z "${sr_keep}" ] && sr_keep="cleanup.stamp desc-fail.stamp install.warn"
        for sr_f in ${sr_keep}; do
            [ -f "${TMP_PATH}/${sr_f}" ] && mv "${TMP_PATH}/${sr_f}" "${TMP_PATH}/.keep.${sr_f}" 2> /dev/null
        done
        rm -rf ${TMP_PATH}/*
        for sr_f in ${sr_keep}; do
            [ -f "${TMP_PATH}/.keep.${sr_f}" ] && mv "${TMP_PATH}/.keep.${sr_f}" "${TMP_PATH}/${sr_f}" 2> /dev/null
        done
        echo running > "${TMP_PATH}/service.state"
        if ! sam_lock_acquire "service" 30; then
            log "e" "服务操作正在进行，跳过 start"
            exit 1
        fi
        export SAM_SERVICE_LOCK_HELD=1
        log "i" "start >>>"
        start
        start_rc=$?
        log "i" "<<< start"
        ensure_watchdog
        sam_lock_release "service"
        exit ${start_rc}
        ;;
    # 停止
    stop)
        [ -d "${TMP_PATH}" ] || mkdir -p "${TMP_PATH}"
        if ! sam_lock_acquire "service" 120; then
            log "e" "服务操作正在进行，跳过 stop"
            exit 1
        fi
        export SAM_SERVICE_LOCK_HELD=1
        echo stopped > "${TMP_PATH}/service.state"
        > ${LOG_FILE}
        log "i" "stop >>>"
        stop
        log "i" "<<< stop"
        sam_lock_release "service"
        ;;
    # 重启
    restart)
        [ -d "${TMP_PATH}" ] || mkdir -p "${TMP_PATH}"
        echo stopped > "${TMP_PATH}/service.state"
        if ! sam_lock_acquire "service" 180; then
            log "e" "服务操作正在进行，跳过 restart"
            exit 1
        fi
        export SAM_SERVICE_LOCK_HELD=1
        log "i" "restart >>>"
        stop
        start
        echo running > "${TMP_PATH}/service.state"
        log "i" "<<< restart"
        ensure_watchdog
        sam_lock_release "service"
        ;;
    # 受控重载(配置指纹变化时由 watchdog 调用):
    # 重读配置(含默认值/BOM/CRLF 修复) -> 按新配置 stop + start；
    # 不写 stopped、不清 tmp、不截断日志；停止失败则放弃本次重载
    reload)
        log "i" "reload >>>"
        source "/data/adb/modules/SAM/setting.conf"
        [ -z "${HOST_METHOD}" ] && HOST_METHOD="dns"
        load_setting "${MODULE_PATH}/setting.conf"
        ensure_module_links
        case "$(cat "${STATE_FILE}" 2> /dev/null)" in
            stopped*)
                log "i" "当前为停止状态，跳过 reload"
                log "i" "<<< reload"
                exit 0
                ;;
        esac
        if ! sam_lock_acquire "service" 180; then
            log "e" "服务操作正在进行，跳过 reload"
            log "i" "<<< reload"
            exit 1
        fi
        export SAM_SERVICE_LOCK_HELD=1
        if stop; then
            start
        else
            log "e" "reload 停止阶段失败，放弃本次重载"
        fi
        ensure_watchdog
        sam_lock_release "service"
        log "i" "<<< reload"
        ;;
esac
