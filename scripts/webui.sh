# 订阅遮蔽回显长度: sub_url_value 只留前 N 个字符
SUB_URL_MASK_LEN=20

# 加载基础脚本
source "/data/adb/modules/SAM/scripts/base.sh"

# 获取已启用服务的数量
get_service_number(){
    number=3
    if [ ${SMARTDNS_ENABLE} = false ]; then
        number=$((number - 1))
    fi
    if [ ${AGH_ENABLE} = false ]; then
        number=$((number - 1))
    fi
    if [ ${MIHOMO_ENABLE} = false ]; then
        number=$((number - 1))
    fi
    echo ${number}
}

# 获取进程数量
get_process_number(){
    pids=($(pgrep -f "${SMARTDNS_BIN}" -f "${AGH_BIN}" -f "${MIHOMO_BIN}"))
    echo ${#pids[@]}
}

# 获取挂载状态
get_mount_status(){
    # dns 模式不挂载 /system/etc/hosts，状态直接标为 DNS 重写
    if hosts_dns_enabled; then
        echo "DNS重写"
        return
    fi
    status=$(mount | grep "/system/etc/hosts")
    [ "${status}" ] && echo "已挂载" || echo "未挂载"
}

# 获取监控
get_monitor_status(){
    status=$(get_monitor_pid $1)
    [ "${status}" ] && echo "已运行" || echo "未运行"
}

# 获取监控 pid
get_monitor_pid(){
    pid=$(pgrep -f "${SCRIPTS_PATH}/wifi.monitor.sh")
    if [ ${1} = "wifi" ]; then
        echo ${pid}
        return
    fi
    pid=$(pgrep -f "${INOTIFY_PATH}/host.sh")
    if [ ${1} = "host" ]; then
        echo ${pid}
        return
    fi
    pid=$(pgrep -l -f "${INOTIFY_PATH}/module.sh" | grep -E "inotifyd|busybox" | sed "s/ .*$//g")
    if [ ${1} = "module" ]; then
        echo ${pid}
        return
    fi
    pid=$(pgrep -f "${SCRIPTS_PATH}/watchdog.sh")
    if [ ${1} = "watchdog" ]; then
        echo ${pid}
        return
    fi
    pid=$(pgrep -f "${SCRIPTS_PATH}/supervisor.sh")
    if [ ${1} = "supervisor" ]; then
        echo ${pid}
        return
    fi
}

# 杀死监控
kill_monitor(){
    pid=$(get_monitor_pid ${1})
    kill ${pid} || kill -9 ${pid} > /dev/null 2>&1    
    # 更新描述
    ${UPDATE_PATH}/desc.sh
}

# 启动监控
start_monitor(){
    pid=$(get_monitor_pid ${1})
    if [ $1 = "wifi" ] && [ -z "${pid}" ]; then
        ${SCRIPTS_PATH}/wifi.monitor.sh > /dev/null 2>&1 &
    elif [ ${1} = "host" ] && [ -z "${pid}" ]; then
        inotifyd "${INOTIFY_PATH}/host.sh" "${MODULE_PATH}/etc" &
    elif [ ${1} = "watchdog" ] && [ -z "${pid}" ]; then
        detach_exec sh "${SCRIPTS_PATH}/watchdog.sh" > /dev/null 2>&1
    elif [ ${1} = "supervisor" ] && [ -z "${pid}" ]; then
        detach_exec sh "${SCRIPTS_PATH}/supervisor.sh" > /dev/null 2>&1
    elif [ -z "$pid" ]; then
        inotifyd "${INOTIFY_PATH}/module.sh" "${MODULE_PATH}" &
    fi    
    # 更新描述
    ${UPDATE_PATH}/desc.sh
}


# ===== 配置键分类(与 setting.conf / scripts/setting.sh / customize.sh / webroot/js/main.js 同步) =====
BOOL_KEYS="SMARTDNS_ENABLE AGH_ENABLE BLOCK_IPV6_DNS MIHOMO_ENABLE MIHOMO_IPV6 IP_IPTABLES HOST_ENABLE CRONTAB_ENABLE BACKUP_CONF ENABLE_WHITELIST BYPASS_ENABLE NETWORK_REFRESH AD_BLOCK_ENABLE LAN_ACCESS SMARTDNS_DUALSTACK"
PORT_KEYS="AGH_DNS_PORT MIHOMO_DNS_PORT"
NUMBER_KEYS="SMARTDNS_TTL_MIN WHITELIST_MODE MODULE_DNS_MODE"
TEXT_KEYS="MIHOMO_DNS_MODE TUN_DEVICE HOST_METHOD SMARTDNS_RESPONSE_MODE SMARTDNS_SPEED_CHECK EXCLUDE_NODE"
ARRAY_KEYS="SUB_URL BLACKLIST_WIFI"

# 输出当前设置(供 WebUI 展示): key=value 每行一项
get_settings(){
    for setting_key in ${BOOL_KEYS} ${PORT_KEYS} ${NUMBER_KEYS} ${TEXT_KEYS}; do
        eval "setting_value=\${${setting_key}}"
        echo "${setting_key}=${setting_value}"
    done
    for setting_key in ${ARRAY_KEYS}; do
        eval "setting_value=\${${setting_key}[*]}"
        echo "${setting_key}=${setting_value}"
    done
}

# 运行开关概览: 直通 / 局域网 / IPv6 DNS 阻断
get_switch_state(){
    echo "bypass=${BYPASS_ENABLE}"
    sub_raw=$(grep -m1 '^SUB_URL=' "${MODULE_PATH}/setting.conf" 2>/dev/null | cut -d= -f2-)
    case "${sub_raw}" in
        ''|'()') echo "sub_url=empty" ;;
        *) echo "sub_url=set" ;;
    esac
    if [ -n "${sub_raw}" ] && [ "${sub_raw}" != "()" ]; then
        echo "sub_url_value=$(echo "${sub_raw}" | cut -c1-"${SUB_URL_MASK_LEN}")…"
    fi
    echo "lan=${LAN_ACCESS}"
    echo "block_ipv6_dns=${BLOCK_IPV6_DNS}"
    echo "ad_block=${AD_BLOCK_ENABLE}"
    echo "service_state=$(cat "${TMP_PATH}/service.state" 2> /dev/null)"
    echo "uptime=$(date +%s)"
    echo "heartbeat=$(cat "${TMP_PATH}/watchdog.heartbeat" 2> /dev/null)"
    inst_warn=$(head -n 1 "${TMP_PATH}/install.warn" 2>/dev/null)
    if [ -n "${inst_warn}" ]; then
        echo "install_warn=${inst_warn}"
        inst_warn_at=$(echo "${inst_warn}" | awk 'NF>=3 {print $2" "$3}')
        inst_warn_source=$(echo "${inst_warn}" | sed -n 's/.*source=\([^ ]*\).*/\1/p')
        inst_warn_origin=$(echo "${inst_warn}" | sed -n 's/.*origin_lines=\([^ ]*\).*/\1/p')
        inst_warn_lines=$(echo "${inst_warn}" | sed -n 's/.*lines=\([^ ]*\).*/\1/p')
        [ -n "${inst_warn_at}" ] && echo "install_warn_at=${inst_warn_at}"
        [ -n "${inst_warn_source}" ] && echo "install_warn_source=${inst_warn_source}"
        [ -n "${inst_warn_origin}" ] && echo "install_warn_origin=${inst_warn_origin}"
        [ -n "${inst_warn_lines}" ] && echo "install_warn_lines=${inst_warn_lines}"
    fi
}

# 添加指令
case "$1" in
    status)
        isRun ${2} && echo "已运行" || echo "未运行"
        ;;
    service)
        get_service_number
        ;;
    process)
        get_process_number
        ;;
    mount)
        get_mount_status
        ;;
    monitor)
        get_monitor_status ${2}
        ;;
    pid)
        get_monitor_pid ${2}
        ;;
    setting)
        get_settings
        ;;
    config)
        shift
        sh "${SCRIPTS_PATH}/setting_api.sh" "$@"
        ;;
    backup)
        shift
        sh "${SCRIPTS_PATH}/backup.sh" "$@"
        ;;
    diagnose)
        shift
        sh "${SCRIPTS_PATH}/diagnose.sh" "$@"
        ;;
    collect)
        shift
        sh "${SCRIPTS_PATH}/collect.sh" "$@"
        ;;
    diagview)
        shift
        sh "${SCRIPTS_PATH}/diagnose.sh" --view "$@"
        ;;
    manual)
        shift
        sh "${SCRIPTS_PATH}/manual.sh" "$@"
        ;;
    aghreset)
        shift
        sh "${SCRIPTS_PATH}/agh_reset.sh" "$@"
        ;;
    diagcached)
        if [ -s "${TMP_PATH}/diag.view" ]; then
            cat "${TMP_PATH}/diag.view"
        else
            echo "state=unknown"
            echo "conclusion=暂无缓存结论"
        fi
        ;;
    switches)
        get_switch_state
        ;;
    start)
        start_monitor ${2}
        ;;
    kill)
        kill_monitor ${2}
        ;;
    *)
        echo "使用: status(服务状态) | service(服务数量) | process(进程数量) | mount(挂载状态) | monitor(监控状态) | pid(监控pid) | start(启动监控) | kill(杀死监控) | setting(配置) | switches(开关) | config(配置读写) | backup(备份恢复) | diagnose(只读诊断) | collect(一键取证) | diagview(监控页诊断结论) | diagcached(诊断结论缓存) | manual(免重启激活/修复/卸载) | aghreset(AGH 配置重置)"
        exit 1
        ;;
esac