#!/system/bin/sh
SKIPUNZIP=1

# 模块路径
MODULE_PATH="/data/adb/modules/SAM"

ui_print "📥 开始安装"
ui_print "📥 解压模块文件"
unzip -o "${ZIPFILE}" "*" -x "META-INF/*" -d "${MODPATH}" >/dev/null 2>&1
ui_print "💾 文件解压完成"

ui_print "🔒 设置权限"
chmod -R +x "${MODPATH}/bin"
chmod +x "${MODPATH}/etc/SmartDNS/smartdns"
chmod +x "${MODPATH}/etc/SmartDNS/smartdns_ui.so"
chmod -R +x "${MODPATH}/etc/SmartDNS/lib"
chown root:net_raw "${MODPATH}/etc/SmartDNS/smartdns"
chown root:net_raw "${MODPATH}/bin/AdGuardHome"
chown root:net_admin "${MODPATH}/bin/mihomo"
find "${MODPATH}" -type f -name "*.sh" -exec chmod +x {} \;

# 临时 root/软重启场景可能等不到正常模块加载，留下一个模块外的免重启恢复入口。
# 只复制 manual.sh 即可：它按固定路径激活 modules_update 或 SAM.previous。
if [ -f "${MODPATH}/scripts/manual.sh" ]; then
    cp -f "${MODPATH}/scripts/manual.sh" "/data/adb/SAM-activate.sh" 2>/dev/null
    chmod 700 "/data/adb/SAM-activate.sh" 2>/dev/null
fi

# 包里带一份默认配置副本: 安装脚本写坏且没有可用备份时的兜底
cp -f "${MODPATH}/setting.conf" "${MODPATH}/setting.conf.default" 2>/dev/null

# 设置输出内容
out_content=$(cat "${MODPATH}/setting.conf")
# 旧设置内容
old_content=$(cat "${MODULE_PATH}/setting.conf")

# 修改设置
# 只认行首 `键=` 赋值行: 注释里出现同名键(如 "# true 时默认走 HOST_METHOD=dns")不算旧值，
# 也不算行号。曾经未锚定时 HOST_METHOD 命中 注释+赋值 两行，line_number 变成
# "59\n65"，`sed "${line_number}c ${old_value}"` 被拆成多条命令，整份 setting.conf
# 被压成最后一步那一行(只剩 SMARTDNS_DUALSTACK=true)，订阅/端口/开关全部丢。
# 行号取不到时直接 return，绝不让 sed 在空地址下把整文件替换成一行。
modify_setting(){
    # 旧值(只取第一处赋值行)
    old_value=$(echo "${1}" | grep -m1 "^${3}=")
    # 判断内容为空则返回
    [ -z "${old_value}" ] && return 0
    # 替换行(只取第一处赋值行号，必须单个纯数字)
    line_number=$(echo "${2}" | grep -n "^${3}=" | head -n 1 | cut -d: -f1)
    case "${line_number}" in
        ''|*[!0-9]*) return 0 ;;
    esac
    # 替换: 优先 awk(值里带 & | / 也不会破坏替换)，缺 awk 时用转义后的 sed
    if command -v awk >/dev/null 2>&1; then
        out_content=$(echo "${2}" | awk -v ln="${line_number}" -v val="${old_value}" 'NR==ln {print val; next} {print}')
    else
        esc_value=$(echo "${old_value}" | sed 's/[\/&]/\\&/g')
        out_content=$(echo "${2}" | sed "${line_number}s/.*/${esc_value}/")
    fi
}

# 更新设置
update_setting(){
    modify_setting "${old_content}" "${out_content}" "SMARTDNS_ENABLE"
    modify_setting "${old_content}" "${out_content}" "AGH_ENABLE"
    modify_setting "${old_content}" "${out_content}" "AGH_DNS_PORT"
    modify_setting "${old_content}" "${out_content}" "BLOCK_IPV6_DNS"
    modify_setting "${old_content}" "${out_content}" "MIHOMO_ENABLE"
    modify_setting "${old_content}" "${out_content}" "MIHOMO_IPV6"
    modify_setting "${old_content}" "${out_content}" "MIHOMO_DNS_PORT"
    modify_setting "${old_content}" "${out_content}" "MIHOMO_DNS_MODE"
    modify_setting "${old_content}" "${out_content}" "TUN_DEVICE"
    modify_setting "${old_content}" "${out_content}" "IP_IPTABLES"
    modify_setting "${old_content}" "${out_content}" "HOST_ENABLE"
    modify_setting "${old_content}" "${out_content}" "HOST_METHOD"
    modify_setting "${old_content}" "${out_content}" "CRONTAB_ENABLE"
    modify_setting "${old_content}" "${out_content}" "MODULE_DNS_MODE"
    modify_setting "${old_content}" "${out_content}" "BACKUP_CONF"
    modify_setting "${old_content}" "${out_content}" "EXCLUDE_NODE"
    modify_setting "${old_content}" "${out_content}" "SUB_URL"
    modify_setting "${old_content}" "${out_content}" "ENABLE_WHITELIST"
    modify_setting "${old_content}" "${out_content}" "WHITELIST_MODE"
    modify_setting "${old_content}" "${out_content}" "BLACKLIST_WIFI"
    modify_setting "${old_content}" "${out_content}" "BYPASS_ENABLE"
    modify_setting "${old_content}" "${out_content}" "LAN_ACCESS"
    modify_setting "${old_content}" "${out_content}" "NETWORK_REFRESH"
    modify_setting "${old_content}" "${out_content}" "AD_BLOCK_ENABLE"
    modify_setting "${old_content}" "${out_content}" "SMARTDNS_RESPONSE_MODE"
    modify_setting "${old_content}" "${out_content}" "SMARTDNS_SPEED_CHECK"
    modify_setting "${old_content}" "${out_content}" "SMARTDNS_TTL_MIN"
    modify_setting "${old_content}" "${out_content}" "SMARTDNS_DUALSTACK"
    echo "${out_content}" > "${MODPATH}/setting.conf"
}

if [ -e "${MODULE_PATH}/setting.conf" ]; then
    ui_print "🏷️ 使用已有配置"
    # 更新设置
    update_setting
    # 复制黑白名单和hosts文件
    find "${MODULE_PATH}/etc" -maxdepth 1 -type f -exec cp {} "${MODPATH}/etc" \;
    # 复制 SmartDNS 使用缓存
    cp -R -f "${MODULE_PATH}/etc/SmartDNS/data/." "${MODPATH}/etc/SmartDNS/data"
    # 复制 AdGuardHome 使用缓存
    find "${MODULE_PATH}/etc/AdGuardHome/data" -maxdepth 1 -type f -exec cp {} "${MODPATH}/etc/AdGuardHome/data" \;
    # 复制 Mihomo 使用缓存
    cp -R -f "${MODULE_PATH}/etc/mihomo/proxy_provider/." "${MODPATH}/etc/mihomo/proxy_provider"
    cp -R -f "${MODULE_PATH}/etc/mihomo/rule_provider/." "${MODPATH}/etc/mihomo/rule_provider"    
    cp -f "${MODULE_PATH}/etc/mihomo/cache.db" "${MODPATH}/etc/mihomo/cache.db"
fi

ui_print "🌐 SmartDNS ( 账号: root | 密码: root )"
ui_print "🌐 SmartDNS ( WebUI: 127.0.0.1:6080 )"
ui_print "🔰 AdGuardHome ( 账号: root | 密码: root )"
ui_print "🔰 AdGuardHome ( WebUI: 127.0.0.1:3000 )"
ui_print "✈️ Mihomo ( WebUI: 127.0.0.1:9090/ui/ )"

# 安装收尾自检: setting.conf 是 shell 片段，安装脚本/编辑器把它写坏(例如压成一行)时
# 订阅/端口/开关会全丢且服务起不来。行数异常(<20 行)就从 /data/adb/SAM-backup 最新的
# 有效备份(>=20 行)回填，并明确打印出来，避免用户拿着坏配置以为服务坏了。
setting_line_count(){
    wc -l < "${1}" 2>/dev/null | tr -d ' '
}
conf_lines=$(setting_line_count "${MODPATH}/setting.conf")
case "${conf_lines}" in ''|*[!0-9]*) conf_lines=0 ;; esac
if [ "${conf_lines}" -lt 20 ]; then
    conf_orig_lines="${conf_lines}"
    # 坏配置留证，方便事后比对丢了什么
    cp -f "${MODPATH}/setting.conf" "${MODPATH}/setting.conf.broken" 2>/dev/null
    conf_restored=""
    for backup_dir in $(ls -1dt /data/adb/SAM-backup/*/ 2>/dev/null); do
        backup_conf="${backup_dir}setting.conf"
        [ -f "${backup_conf}" ] || continue
        backup_lines=$(setting_line_count "${backup_conf}")
        case "${backup_lines}" in ''|*[!0-9]*) continue ;; esac
        [ "${backup_lines}" -ge 20 ] || continue
        if cp -f "${backup_conf}" "${MODPATH}/setting.conf"; then
            conf_restored="${backup_conf}"
            conf_lines="${backup_lines}"
        fi
        break
    done
    if [ -n "${conf_restored}" ]; then
        ui_print "⚠️ setting.conf 行数异常，已从备份回填: ${conf_restored} (${conf_lines} 行；坏文件已存 setting.conf.broken)"
        mkdir -p "${MODPATH}/tmp" 2>/dev/null
        echo "conf-restored $(date '+%Y-%m-%d %H:%M:%S') origin_lines=${conf_orig_lines} lines=${conf_lines} source=backup" > "${MODPATH}/tmp/install.warn" 2>/dev/null
    else
        default_lines=$(setting_line_count "${MODPATH}/setting.conf.default")
        case "${default_lines}" in ''|*[!0-9]*) default_lines=0 ;; esac
        if [ "${default_lines}" -ge 20 ] && cp -f "${MODPATH}/setting.conf.default" "${MODPATH}/setting.conf"; then
            conf_lines="${default_lines}"
            ui_print "⚠️ 无有效备份，已回退为包内默认配置: ${conf_lines} 行（坏文件已存 setting.conf.broken）"
            mkdir -p "${MODPATH}/tmp" 2>/dev/null
            echo "conf-restored $(date '+%Y-%m-%d %H:%M:%S') origin_lines=${conf_orig_lines} lines=${conf_lines} source=default" > "${MODPATH}/tmp/install.warn" 2>/dev/null
        else
            ui_print "⚠️ setting.conf 只有 ${conf_lines} 行且无可用默认配置，请在 WebUI 或手工补回订阅与开关"
        fi
    fi
fi
ui_print "📄 setting.conf: ${conf_lines} 行"

# 临时 root / 只能软重启的环境：安装器返回后由独立进程自动激活。
# 不能在 customize.sh 里直接 mv MODPATH，因为管理器还在这个目录上做收尾。
auto_log="/data/adb/SAM-activate.log"
if [ -f "/data/adb/SAM-activate.sh" ] && [ "$(getprop sys.boot_completed 2>/dev/null)" = "1" ]; then
    ui_print "🚀 将自动执行免重启激活，无需手动输入命令"
    if command -v setsid > /dev/null 2>&1; then
        setsid sh "/data/adb/SAM-activate.sh" autoactivate > "${auto_log}" 2>&1 &
    elif command -v nohup > /dev/null 2>&1; then
        nohup sh "/data/adb/SAM-activate.sh" autoactivate > "${auto_log}" 2>&1 &
    else
        sh "/data/adb/SAM-activate.sh" autoactivate > "${auto_log}" 2>&1 &
    fi
    ui_print "📄 自动激活日志: /data/adb/SAM-activate.log"
fi

ui_print "🎉 安装完成"