#!/system/bin/sh
# PopCat headless 集成一键安装（设备上 root 运行）
# 用法：把本仓库放到设备后执行  sh <仓库路径>/popcat/install-popcat.sh
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
MOD=/data/adb/modules/SAM
CORE=$MOD/popcat/core
PKG=com.popcat.app

[ -d "$MOD" ] || { echo "[!] 未找到 SAM 模块：$MOD"; exit 1; }
APK=$(ls /data/app/*/$PKG*/base.apk /data/app/$PKG*/base.apk 2>/dev/null | head -1)
[ -n "$APK" ] || { echo "[!] 未安装 PopCat"; exit 1; }
mkdir -p "$CORE"

# 1) libbox.so（按设备 ABI）
ABI=$(getprop ro.product.cpu.abi)
case "$ABI" in
  arm64*) LIB="lib/arm64-v8a/libbox.so" ;;
  *)      LIB="lib/armeabi-v7a/libbox.so" ;;
esac
echo "[*] 抽取 $LIB"
unzip -p "$APK" "$LIB" > "$CORE/libbox.so"

# 2) 找到含 io.nekohasekai.libbox 的 dex（不同版本可能是 classes2/3/5）
echo "[*] 定位 libbox 类所在 dex"
FOUND=""
for d in classes.dex classes2.dex classes3.dex classes4.dex classes5.dex classes6.dex classes7.dex classes8.dex; do
  if unzip -p "$APK" "$d" > /data/local/tmp/.sam_popcat_dex 2>/dev/null \
     && grep -q "io/nekohasekai/libbox/Libbox" /data/local/tmp/.sam_popcat_dex; then
    mv -f /data/local/tmp/.sam_popcat_dex "$CORE/classes5.dex"
    FOUND=$d
    break
  fi
done
rm -f /data/local/tmp/.sam_popcat_dex
[ -n "$FOUND" ] || { echo "[!] 没找到 libbox 类所在 dex"; exit 1; }
echo "    -> $FOUND"

# 3) loader / 配置
cp -f "$HERE/dex/loader.dex" "$CORE/loader.dex"
cp -f "$HERE/dex/kstest.dex" "$CORE/kstest.dex"
cp -f "$HERE/config.json"    "$CORE/config.json"
chmod 644 "$CORE/libbox.so" "$CORE/loader.dex" "$CORE/kstest.dex" "$CORE/classes5.dex" "$CORE/config.json"
touch "$CORE/cache.db"

# 4) 用 App 自己的 uid 解 hydra key（provider 解封用）
APP_UID=$(stat -c %u "/data/data/$PKG")
B64=$(sed -n 's/.*name="popcat_hydra_key">\([^<]*\)<.*/\1/p' "/data/data/$PKG/shared_prefs/popcat_secrets.xml" \
      | sed 's/&quot;/"/g;s/&amp;/\&/g;s/&lt;/</g;s/&gt;/>/g')
[ -n "$B64" ] || { echo "[!] 读不到 popcat_hydra_key，先在 PopCat 里登录一次"; exit 1; }
echo "[*] 解密 hydra key (uid=$APP_UID)"
H=$(busybox setuidgid "$APP_UID:$APP_UID" app_process \
      -Djava.class.path="$CORE/kstest.dex" / KsTest "$B64" 2>/dev/null | sed -n 's/^PLAINTEXT=//p')
[ -n "$H" ] || { echo "[!] hydra key 解密失败"; exit 1; }
printf '%s' "$H" > "$CORE/hydra.b64"
chmod 600 "$CORE/hydra.b64"

# 5) mihomo 侧：provider + 官方身份头 + 分组 + 直连规则
cp -f "$HERE/popcat.yaml" "$MOD/etc/mihomo/proxy_provider/popcat.yaml"
cp -f "$HERE/apply-mihomo.sh" "$MOD/popcat/apply-mihomo.sh"
chmod 755 "$MOD/popcat/apply-mihomo.sh"
sh "$MOD/popcat/apply-mihomo.sh"

# 6) 开机自启
cp -f "$HERE/99-popcat-headless.sh" /data/adb/service.d/99-popcat-headless.sh
chmod 755 /data/adb/service.d/99-popcat-headless.sh
mkdir -p /data/adb/service.d

# 7) 立即启动
echo "[*] 启动 headless 内核"
sh /data/adb/service.d/99-popcat-headless.sh
sleep 10
if busybox netstat -ltn | grep -q 23334; then
  echo "[ok] 23334 已监听"
  echo "     curl -x http://127.0.0.1:7890 https://api.ipify.org"
else
  echo "[!] 23334 未起来，看 $CORE/loader.log"
fi
