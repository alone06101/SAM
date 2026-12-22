#!/system/bin/sh
# 幂等注入 popcat 相关配置到 SAM 的 mihomo config.yaml
# 由 install-popcat.sh 安装，并被 scripts/update/mihomo.sh 末尾自动调用（配置每次重生都会补回）
CFG=${SAM_MIHOMO_CONF:-/data/adb/modules/SAM/etc/mihomo/config.yaml}
TMP=/data/local/tmp/.sam_popcat_cfg
[ -f "$CFG" ] || exit 0

# 0) 模块更新会删掉模块内的 proxy_provider/popcat.yaml，缺失就重建
PROV_DIR=/data/adb/modules/SAM/etc/mihomo/proxy_provider
PROV=$PROV_DIR/popcat.yaml
if [ ! -f "$PROV" ] && [ -d "$PROV_DIR" ]; then
  cat > "$PROV" <<'PROVEOF'
# PopCat headless 内核（/data/adb/popcat-core）提供的本地 socks5/http 入口
proxies:
  - name: "[PopCat] headless内核"
    type: socks5
    server: 127.0.0.1
    port: 23334
    udp: true
PROVEOF
fi

# 1) 新增 popcat 文件型 provider
if ! grep -q '^  popcat:' "$CFG"; then
  cp -f "$CFG" "$CFG.bak.popcat"
  awk '1
    /^proxy-providers:$/ {
      print "  popcat:"
      print "    type: file"
      print "    path: ./proxy_provider/popcat.yaml"
      print "    override:"
      print "      additional-prefix: \"\""
    }' "$CFG" > "$TMP" && mv -f "$TMP" "$CFG"
fi

# 2) provider1 请求头换成 PopCat 官方身份
if ! grep -q 'PopCat/1.1.0 (libbox)' "$CFG"; then
  awk '{
    print
    if ($0 ~ /^  provider1:$/) p1 = 1
    if (p1 && $0 ~ /^    <<: \*p$/) {
      print "    header:"
      print "      User-Agent:"
      print "        - \"PopCat/1.1.0 (libbox)\""
      print "      X-Brand-Id:"
      print "        - \"YZTCloud\""
      print "      X-Client-Version:"
      print "        - \"1.1.0\""
      print "      X-User-Agent:"
      print "        - \"PopCat/1.1.0\""
      p1 = 0
    }
  }' "$CFG" > "$TMP" && mv -f "$TMP" "$CFG"
fi

# 3) 把 popcat provider 挂进 A 锚点（智能选择/自动选择/负载均衡/故障转移）
if ! grep -q '^    - popcat$' "$CFG"; then
  awk '{
    print
    if ($0 ~ /^A: &A$/) a = 1
    if (a && $0 ~ /^    - provider[0-9]+$/) { print "    - popcat"; a = 0 }
  }' "$CFG" > "$TMP" && mv -f "$TMP" "$CFG"
fi

# 4) 直连规则：root(headless 内核) / pop-cat.com / 内核进程 / imina 节点服务器
#    内核以 uid0 运行，它的 urltest 与节点拨号如果不直连就会绕回 mihomo TUN 形成环路
for RULE in 'UID,0,DIRECT' 'DOMAIN-SUFFIX,pop-cat.com,DIRECT' 'PROCESS-NAME,app_process,DIRECT' 'IP-CIDR,36.140.39.67/32,DIRECT,no-resolve'; do
  if ! grep -qF "$RULE" "$CFG"; then
    awk -v r="  - \"$RULE\"" '1
      /^rules:$/ { print r }' "$CFG" > "$TMP" && mv -f "$TMP" "$CFG"
  fi
done

# 4.5) 新增 SELECT 分组 PopCat（fallback/urltest 会自动改选，必须用 select 才能锁定）
if ! grep -q 'name: "PopCat"' "$CFG"; then
  awk '1
    /^proxy-groups:$/ {
      print "  - name: \"PopCat\""
      print "    type: select"
      print "    use:"
      print "      - popcat"
    }' "$CFG" > "$TMP" && mv -f "$TMP" "$CFG"
fi
# 4.6) 把 PopCat 分组塞进 节点选择 的可选列表
if ! grep -q '^      - "PopCat"$' "$CFG"; then
  awk '{
    print
    if ($0 ~ /^  - name: "节点选择"$/) inN = 1
    if (inN && $0 ~ /^      - "智能选择"$/) { print "      - \"PopCat\""; inN = 0 }
  }' "$CFG" > "$TMP" && mv -f "$TMP" "$CFG"
fi

# 5) 校验 + 热重载（mihomo 在跑时走 9090 API，不重启服务）
if [ "${SAM_SKIP_VALIDATE:-0}" != "1" ] && [ -x /data/adb/modules/SAM/bin/mihomo ]; then
  if /data/adb/modules/SAM/bin/mihomo -d /data/adb/modules/SAM/etc/mihomo -f "$CFG" -t >/dev/null 2>&1; then
    curl -s --max-time 3 -o /dev/null -X PUT "http://127.0.0.1:9090/configs?force=true" \
      -H "Content-Type: application/json" -d "{\"path\":\"$CFG\"}" 2>/dev/null
  else
    [ -f "$CFG.bak.popcat" ] && cp -f "$CFG.bak.popcat" "$CFG"
    echo "[popcat] mihomo 配置校验失败，已回滚" >&2
    exit 1
  fi
fi
exit 0
