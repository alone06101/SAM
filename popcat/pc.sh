#!/system/bin/sh
# PopCat headless 内核的节点控制（内核自带 clash API：127.0.0.1:9091，secret=popcat）
# 用法：
#   pc.sh list            列出内核里全部节点
#   pc.sh list 香港       只列含关键字的节点
#   pc.sh 日本01          切到该节点（支持只写关键字，取第一个匹配）
#   pc.sh now             看当前是哪个
API=http://127.0.0.1:9091
H="Authorization: Bearer popcat"
urlenc(){ printf '%s' "$1" | od -An -tu1 -v | awk '{for(i=1;i<=NF;i++){c=$i; if((c>=48&&c<=57)||(c>=65&&c<=90)||(c>=97&&c<=122)||c==45||c==46||c==95||c==126) printf "%c",c; else printf "%%%02X",c}}'; }
nodes(){ curl -s -H "$H" "$API/proxies/$(urlenc 默认)" | sed 's/.*"all": *\[//; s/\]}.*//' | tr ',' '\n' | tr -d '"' ; }
case "$1" in
  ""|list)
    nodes | while read -r n; do
      [ -z "$n" ] && continue
      case "$2" in "") echo "$n" ;; *) case "$n" in *"$2"*) echo "$n" ;; esac ;; esac
    done ;;
  now)
    curl -s -H "$H" "$API/proxies/$(urlenc 默认)" | grep -o '"now": *"[^"]*"' | head -1 ;;
  *)
    want="$1"
    exact=$(nodes | grep -Fx "$want" | head -1)
    [ -z "$exact" ] && exact=$(nodes | grep -F "$want" | head -1)
    [ -z "$exact" ] && { echo "[!] 没找到节点: $want"; exit 1; }
    esc=$(printf '%s' "$exact" | sed 's/"/\\"/g')
    code=$(curl -s -o /dev/null -w '%{http_code}' -X PUT -H "$H" -H 'Content-Type: application/json' \
      "$API/proxies/$(urlenc 默认)" -d "{\"name\":\"$esc\"}")
    echo "[$code] -> $exact" ;;
esac
