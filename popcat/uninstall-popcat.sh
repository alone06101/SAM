#!/system/bin/sh
# 卸载 PopCat headless 集成，恢复 mihomo 原配置
set -e
MOD=/data/adb/modules/SAM
CORE=/data/adb/popcat-core
pkill -f "$CORE/loader.dex" 2>/dev/null || true
rm -f /data/adb/service.d/99-popcat-headless.sh
rm -f "$MOD/etc/mihomo/proxy_provider/popcat.yaml"
[ -f "$MOD/etc/mihomo/config.yaml.bak.popcat" ] && cp -f "$MOD/etc/mihomo/config.yaml.bak.popcat" "$MOD/etc/mihomo/config.yaml"
rm -rf /data/adb/popcat-core
echo "[ok] 已移除 popcat 集成"
