# 加载设置
source "/data/adb/modules/SAM/setting.conf"
# 加载配置
source "/data/adb/modules/SAM/scripts/config.sh"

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
