# 加载配置(路径、日志文件、程序名等)
source "/data/adb/modules/SAM/scripts/config.sh"
# 缓存目录(日志写入依赖此目录，临时 root 下可能尚未创建)
[ -d "${TMP_PATH}" ] || mkdir -p "${TMP_PATH}" 2> /dev/null

# 添加环境
[ -d "/data/adb/magisk" ] && export PATH="/data/adb/magisk:${PATH}"
[ -d "/data/adb/ksu/bin" ] && export PATH="/data/adb/ksu/bin:${PATH}"
[ -d "/data/adb/ap/bin" ] && export PATH="/data/adb/ap/bin:${PATH}"
export PATH="${BIN_PATH}:${PATH}"
export SSL_CERT_DIR="/system/etc/security/cacerts/"
export TZ="Asia/Shanghai"

# 防火墙指令
iptables_w="iptables -w 100"
ip6tables_w="ip6tables -w 100"

# 占位符
placeholder(){
    i=0
    out=""
    while(( i<${1} ))
    do
        out+="▇"
        let "i++"
    done
    echo ${out}
}

# 日志
log(){
    # 时间
    time=$(date "+%Y-%m-%d %H:%M:%S")
    # 输出内容
    out="[${time}]"
    # 判断日志格式
    if [ "${1}" = "i" ]; then
        out+="[INFO]"
    elif [ "${1}" = "e" ]; then
        out+="[ERROR]"
    fi
    out+=": ${2}"
    echo ${2}
    echo ${out} >> "${LOG_FILE}"
}

# 程序是否运行
isRun(){
    echo "${1}" | grep -q "/" && pid=$(pgrep -f ${1}) || pid=$(pidof ${1})
    if [ "${pid}" ]; then
        [ "${2}" = "pid" ] && echo ${pid}
        return 0
    fi
    return 1
}

# 杀死进程
kill_process(){
    pid=$(isRun ${1} "pid") && {
        sleep 1
        kill -9 ${pid} && return 0 || return 1
    } || return 1
}

# ===== Hosts 生效面（HOST_METHOD=dns|mount）=====
# 旧 setting.conf 升级后没有 HOST_METHOD 键，缺省走 dns
[ -z "${HOST_METHOD}" ] && HOST_METHOD="dns"

# 判断 hosts 规则是否走 AGH DNS 重写
# 默认路径: 不修改 /system/etc/hosts，也不在 mountinfo 留下挂载条目
hosts_dns_enabled(){
    [ "${HOST_ENABLE}" = "true" ] && [ "${HOST_METHOD}" = "dns" ]
}

# 判断是否启用传统 hosts bind-mount
hosts_mount_enabled(){
    [ "${HOST_ENABLE}" = "true" ] && [ "${HOST_METHOD}" = "mount" ]
}

# 判断 hosts 文件是否已挂载到系统路径
hosts_mounted(){
    mount | grep -q " /system/etc/hosts "
}

# 卸载 hosts 绑定挂载：循环摘到没有为止（上限 8 层防死循环）
# 历史实现每次只 umount 一层，重复挂载会留下叠层残留；
# 单次 umount 失败(目标忙)立即停止，避免刷日志。
umount_hosts(){
    umount_try=0
    while mount | grep -q " /system/etc/hosts "; do
        umount_try=$((umount_try + 1))
        [ "${umount_try}" -le 8 ] || break
        umount /system/etc/hosts 2>/dev/null || break
    done
    return 0
}

# 把当前 hosts 文件重新挂到系统路径
# mv 替换文件后 inode 会变，bind 挂载点仍指向旧 inode，必须 umount 后重挂
remount_hosts(){
    hosts_mount_enabled || return 0
    [ -f "${HOSTS_FILE}" ] || return 1
    umount_hosts
    mount -o bind "${HOSTS_FILE}" /system/etc/hosts 2>/dev/null
}

# 按 HOST_METHOD 把 hosts 数据同步到实际生效面
sync_hosts_runtime(){
    if hosts_dns_enabled; then
        sh "${UPDATE_PATH}/agh_hosts.sh" sync
    else
        remount_hosts
    fi
}

# 配置切换时同时清理旧生效面，避免停止状态下仍残留挂载/过滤器
apply_hosts_runtime(){
    if hosts_dns_enabled; then
        if hosts_mounted; then
            umount_hosts
            hosts_mounted && return 1
        fi
        sh "${UPDATE_PATH}/agh_hosts.sh" sync
    elif hosts_mount_enabled; then
        sh "${UPDATE_PATH}/agh_hosts.sh" clear || return 1
        remount_hosts
    else
        operation_rc=0
        sh "${UPDATE_PATH}/agh_hosts.sh" clear || operation_rc=1
        if hosts_mounted; then
            umount_hosts
            hosts_mounted && operation_rc=1
        fi
        return ${operation_rc}
    fi
}

# 清洗配置文件里的 UTF-8 BOM 与 CRLF
# 返回: 0 正常/已清洗, 1 文件缺失或读取失败, 2 检测到 UTF-16(不自动转换)
sanitize_config(){
    clean_file="${1}"
    [ -f "${clean_file}" ] || return 1

    clean_head=$(head -c 2 "${clean_file}" 2>/dev/null | od -An -tx1 | tr -d ' \n')
    case "${clean_head}" in
        fffe|feff)
            log "e" "配置文件是 UTF-16，未自动转换(请另存为 UTF-8): ${clean_file}"
            return 2
            ;;
    esac

    mkdir -p "${TMP_PATH}" 2>/dev/null
    clean_tmp="${TMP_PATH}/$(basename "${clean_file}").clean.$$"
    if [ "$(head -c 3 "${clean_file}" 2>/dev/null | od -An -tx1 | tr -d ' \n')" = "efbbbf" ]; then
        tail -c +4 "${clean_file}" > "${clean_tmp}" 2>/dev/null || { rm -f "${clean_tmp}"; return 1; }
    else
        cp -f "${clean_file}" "${clean_tmp}" 2>/dev/null || { rm -f "${clean_tmp}"; return 1; }
    fi
    sed -i 's/\r$//' "${clean_tmp}" 2>/dev/null
    if cmp -s "${clean_tmp}" "${clean_file}"; then
        rm -f "${clean_tmp}"
    else
        mv -f "${clean_tmp}" "${clean_file}" || { rm -f "${clean_tmp}"; return 1; }
    fi
    return 0
}

# ===== 守护自愈基础设施 =====
# 判断命令是否存在
has_cmd(){
    command -v "${1}" > /dev/null 2>&1
}

# 只写日志文件，不输出到 stdout(供 WebUI 调用的脚本使用)
log_file(){
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] ${1}" >> "${LOG_FILE}" 2> /dev/null
}

# 记录服务生命周期事件，供自动停止排查
record_service_event(){
    log_file "[SERVICE-EVENT] ${1}"
}

# 把进程从当前会话/进程组剥离: setsid 优先，回退 nohup
detach_exec(){
    if has_cmd setsid; then
        setsid "$@" &
    elif has_cmd nohup; then
        nohup "$@" &
    else
        "$@" &
    fi
}

# 保护进程不被 LMKD/OOM killer 回收
protect_process(){
    for protect_pid in ${1}; do
        [ -n "${protect_pid}" ] || continue
        [ -w "/proc/${protect_pid}/oom_score_adj" ] || continue
        echo -1000 > "/proc/${protect_pid}/oom_score_adj" 2> /dev/null
        protect_cgroup "${protect_pid}"
    done
}

# 把进程迁出调用方 cgroup(best-effort): 整组清理时不被连带 SIGKILL
protect_cgroup(){
    pc_pid="${1}"
    [ -f "/proc/${pc_pid}/cgroup" ] || return 0
    pc_current=$(sed -n 's/^0:://p' "/proc/${pc_pid}/cgroup" 2> /dev/null)
    case "${pc_current}" in
        /system|/system/*) return 0 ;;
    esac
    for pc_target in /sys/fs/cgroup/system/cgroup.procs /sys/fs/cgroup/cgroup.procs; do
        [ -w "${pc_target}" ] || continue
        if echo "${pc_pid}" > "${pc_target}" 2> /dev/null; then
            log_file "cgroup: pid=${pc_pid} ${pc_current:-未知} -> ${pc_target%/*}"
            return 0
        fi
    done
    log_file "cgroup: pid=${pc_pid} 仍在 ${pc_current:-未知}(迁出失败)"
    return 0
}

# 统一目录锁: 锁目录内记录持有者 PID，只有持有者已死才允许接管
sam_lock_acquire(){
    sam_lock_name="${1}"
    sam_lock_timeout="${2:-30}"
    sam_lock_dir="${TMP_PATH}/.${sam_lock_name}.lock"
    mkdir -p "${TMP_PATH}" 2> /dev/null
    sam_lock_try=0
    while ! mkdir "${sam_lock_dir}" 2> /dev/null; do
        sam_lock_pid=$(cat "${sam_lock_dir}/pid" 2> /dev/null)
        if [ -n "${sam_lock_pid}" ] && ! kill -0 "${sam_lock_pid}" 2> /dev/null; then
            rm -rf "${sam_lock_dir}" 2> /dev/null
            continue
        fi
        sam_lock_try=$((sam_lock_try + 1))
        [ ${sam_lock_try} -ge ${sam_lock_timeout} ] && return 1
        sleep 1
    done
    printf '%s\n' "$$" > "${sam_lock_dir}/pid" 2> /dev/null
    return 0
}

sam_lock_release(){
    sam_release_name="${1}"
    sam_release_dir="${TMP_PATH}/.${sam_release_name}.lock"
    sam_release_pid=$(cat "${sam_release_dir}/pid" 2> /dev/null)
    [ "${sam_release_pid}" = "$$" ] && rm -rf "${sam_release_dir}" 2> /dev/null
    return 0
}

# ===== 端口 / DNS 入口 / 服务启动辅助 =====

# 取 SmartDNS 实际监听端口(只认以 bind 开头的行)
smartdns_port(){
    sed -n 's/^bind .*:\([0-9][0-9]*\).*$/\1/p' "${SMARTDNS_CONF}" 2>/dev/null | head -n 1
}

# 判断端口是否有进程在监听: TCP/UDP 任一在听即视为可用
is_port_listening(){
    listen_port="${1}"
    [ -n "${listen_port}" ] || return 1

    if has_cmd ss; then
        listen_udp=$(ss -lun 2>/dev/null) || listen_udp=""
        listen_tcp=$(ss -ltn 2>/dev/null) || listen_tcp=""
        echo "${listen_udp}" | grep -qE "[:.]${listen_port}[[:space:]]" && return 0
        echo "${listen_tcp}" | grep -qE "[:.]${listen_port}[[:space:]]" && return 0
        return 1
    fi
    if has_cmd netstat; then
        listen_udp=$(netstat -lnu 2>/dev/null) || listen_udp=""
        listen_tcp=$(netstat -lnt 2>/dev/null) || listen_tcp=""
        echo "${listen_udp}" | grep -qE "[:.]${listen_port}[[:space:]]" && return 0
        echo "${listen_tcp}" | grep -qE "[:.]${listen_port}[[:space:]]" && return 0
        return 1
    fi
    return 0
}

# Mihomo 是否应该参与运行: 启用 + 有订阅地址 + 非直通模式
mihomo_expected(){
    [ "${MIHOMO_ENABLE}" = "true" ] && [ "${#SUB_URL[@]}" -gt 0 ] && [ "${BYPASS_ENABLE}" != "true" ]
}

# 计算当前 DNS 入口: 按 MODULE_DNS_MODE 逐级回退，输出 "名称:端口"，无可用入口输出空
dns_entry_port(){
    dns_agh_port=""
    dns_mihomo_port=""
    dns_smartdns_port=""
    dns_sd_listen_port=""
    if isRun ${SMARTDNS_BIN}; then
        dns_sd_listen_port=$(smartdns_port)
        if [ -n "${dns_sd_listen_port}" ] && is_port_listening "${dns_sd_listen_port}"; then
            dns_smartdns_port=${dns_sd_listen_port}
        fi
    fi
    isRun ${AGH_BIN} && is_port_listening "${AGH_DNS_PORT}" && dns_agh_port=${AGH_DNS_PORT}
    isRun ${MIHOMO_BIN} && is_port_listening "${MIHOMO_DNS_PORT}" && dns_mihomo_port=${MIHOMO_DNS_PORT}
    if [ "${MODULE_DNS_MODE}" = "2" ]; then
        [ -n "${dns_mihomo_port}" ] && { echo "Mihomo:${dns_mihomo_port}"; return 0; }
        [ -n "${dns_agh_port}" ] && { echo "AdGuardHome:${dns_agh_port}"; return 0; }
    else
        [ -n "${dns_agh_port}" ] && { echo "AdGuardHome:${dns_agh_port}"; return 0; }
        [ -n "${dns_mihomo_port}" ] && { echo "Mihomo:${dns_mihomo_port}"; return 0; }
    fi
    [ -n "${dns_smartdns_port}" ] && echo "SmartDNS:${dns_smartdns_port}"
    return 0
}

# 等待端口可用(最多 5 秒)
wait_port(){
    wait_port_value="${1}"
    wait_port_try=0
    [ -n "${wait_port_value}" ] || return 1
    while [ ${wait_port_try} -lt 10 ]; do
        is_port_listening "${wait_port_value}" && return 0
        sleep 0.5 2>/dev/null || sleep 1
        wait_port_try=$((wait_port_try + 1))
    done
    return 1
}

# 建立/修复一条模块内软链(相对目标，避免模块更新后悬空)
repair_module_link(){
    [ -e "${1}" ] && return 0
    mkdir -p "$(dirname "${1}")" 2>/dev/null
    rm -f "${1}" 2>/dev/null
    ln -s "${2}" "${1}" 2>/dev/null || log "e" "创建软链失败: ${1} -> ${2}"
}

# 补齐 SmartDNS 的 PATH 软链与 musl 解释器软链(软重启/临时 root 下开机脚本不执行)
ensure_module_links(){
    [ -d "${BIN_PATH}" ] || mkdir -p "${BIN_PATH}" 2>/dev/null
    repair_module_link "${BIN_PATH}/${SMARTDNS_BIN}" "../etc/SmartDNS/${SMARTDNS_BIN}"
    repair_module_link "${SMARTDNS_PATH}/lib/ld-musl-aarch64.so.1" "libc.so"
    repair_module_link "${SMARTDNS_PATH}/lib/ld-linux.so" "ld-musl-aarch64.so.1"
}

# 以指定 用户:组 启动服务: setsid 脱离调用方会话，setuidgid 不可用时降级 root 启动
service_exec(){
    service_user_group="${1}"
    shift

    if has_cmd busybox && busybox setuidgid "${service_user_group}" true > /dev/null 2>&1; then
        detach_exec busybox setuidgid "${service_user_group}" "$@"
        return $?
    fi
    if has_cmd setuidgid && setuidgid "${service_user_group}" true > /dev/null 2>&1; then
        detach_exec setuidgid "${service_user_group}" "$@"
        return $?
    fi
    if [ "${SERVICE_EXEC_FALLBACK_LOGGED}" != "1" ]; then
        log "e" "没有可用的 setuidgid，服务降级为 root 启动；请安装 busybox 或检查 setuidgid"
        SERVICE_EXEC_FALLBACK_LOGGED=1
    fi
    detach_exec "$@"
}

# 安全加载设置(BOM/CRLF/语法错误/缺失项自动修复)
source "${MODULE_PATH}/scripts/setting.sh"
load_setting "${MODULE_PATH}/setting.conf"
