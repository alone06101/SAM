#!/system/bin/sh
# 开机启动 PopCat headless libbox（imina 协议），提供 127.0.0.1:23334
C=/data/adb/modules/SAM/popcat/core
LOG=$C/loader.log
[ -f "$C/loader.dex" ] || exit 0

i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ $i -lt 60 ]; do sleep 2; i=$((i+1)); done
# 等网络可用（最多 60s）
i=0
while [ $i -lt 30 ]; do
  ping -c 1 -W 1 223.5.5.5 >/dev/null 2>&1 && break
  sleep 2; i=$((i+1))
done
sleep 3
pgrep -f "$C/loader.dex" >/dev/null 2>&1 && exit 0
H=$(cat "$C/hydra.b64" 2>/dev/null)
[ -z "$H" ] && exit 0
exec >/dev/null 2>&1
nohup app_process -Djava.class.path="$C/loader.dex:$C/classes5.dex" -Djava.library.path="$C" \
  / Loader "$C/libbox.so" "$C/config.json" "$H" >> "$LOG" 2>&1 &
