# 加载基础脚本
source "/data/adb/modules/SAM/scripts/base.sh"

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
    if [ ${MODULE_DNS_MODE} = 2 ]; then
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
    # 添加 DNS 规则
    ${IPTABLES_PATH}/dns.sh enable
    # 添加屏蔽 IP 规则
    [ ${IP_IPTABLES} = true ] && ${IPTABLES_PATH}/ip.sh enable
    # 启动 crontabs
    ${SERVICE_PATH}/crontabs.sh start
    # 屏蔽 app 广告文件
    ${SCRIPTS_PATH}/ad.sh block        
    # 判断 host 启用，则更新 host(更新后按 HOST_METHOD 同步到生效面)
    if [ "${HOST_ENABLE}" = true ]; then
        ${UPDATE_PATH}/host.sh update
    fi
    # 更新描述
    ${UPDATE_PATH}/desc.sh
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
}

# 添加指令
case "$1" in
    # 启动
    start)        
        [ -d "${TMP_PATH}" ] || mkdir -p "${TMP_PATH}"
        rm -rf ${TMP_PATH}/* 2> /dev/null
        echo running > "${TMP_PATH}/service.state"
        log "i" "start >>>"
        start
        log "i" "<<< start"
        ensure_watchdog
        ;;
    # 停止
    stop)
        [ -d "${TMP_PATH}" ] || mkdir -p "${TMP_PATH}"
        echo stopped > "${TMP_PATH}/service.state"
        > ${LOG_FILE}
        log "i" "stop >>>"
        stop        
        log "i" "<<< stop"
        ;;
    # 重启
    restart)
        [ -d "${TMP_PATH}" ] || mkdir -p "${TMP_PATH}"
        echo stopped > "${TMP_PATH}/service.state"
        log "i" "restart >>>"
        stop  
        start      
        echo running > "${TMP_PATH}/service.state"
        log "i" "<<< restart"
        ;;
    # 受控重载(配置指纹变化时由 watchdog 调用): 重读配置后重启服务，不写 stopped、不清 tmp
    reload)
        log "i" "reload >>>"
        source "/data/adb/modules/SAM/setting.conf"
        [ -z "${HOST_METHOD}" ] && HOST_METHOD="dns"
        stop
        start
        log "i" "<<< reload"
        ;;
esac