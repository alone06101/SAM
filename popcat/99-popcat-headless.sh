#!/system/bin/sh
# PopCat headless libbox（imina）开机自启 + 模块更新后自愈
# 所有关键文件都在 /data/adb/popcat-core（模块目录外），更新 SAM 不会覆盖
CORE=/data/adb/popcat-core
LOG=$CORE/loader.log
[ -f "$CORE/loader.dex" ] || exit 0

i=0
while [ "$(getprop sys.boot_completed)" != "1" ] && [ $i -lt 60 ]; do sleep 2; i=$((i+1)); done

i=0
while [ $i -lt 30 ]; do
  ping -c 1 -W 1 223.5.5.5 >/dev/null 2>&1 && break
  sleep 2; i=$((i+1))
done
sleep 3

# 1) 起内核（23334）
if ! pgrep -f "$CORE/loader.dex" >/dev/null 2>&1; then
  H=$(cat "$CORE/hydra.b64" 2>/dev/null)
  if [ -n "$H" ]; then
    nohup app_process -Djava.class.path="$CORE/loader.dex:$CORE/classes5.dex" \
      -Djava.library.path="$CORE" / Loader "$CORE/libbox.so" "$CORE/config.json" "$H" >> "$LOG" 2>&1 &
  fi
fi

# 2) 等 mihomo 起来后把注入补回（应对模块升级覆盖 config.yaml / provider 文件）
i=0
while [ $i -lt 20 ]; do
  if curl -s --max-time 2 -o /dev/null http://127.0.0.1:9090/version; then
    sh "$CORE/apply-mihomo.sh" >> "$CORE/apply.log" 2>&1
    break
  fi
  sleep 3; i=$((i+1))
done
