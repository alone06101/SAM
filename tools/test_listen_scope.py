#!/usr/bin/env python3
"""监听地址收敛门禁: AGH 3000 / SmartDNS 3721 / mihomo 9090+1053 全走 127.0.0.1"""
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


agh = (REPO / 'etc' / 'AdGuardHome' / 'AdGuardHome.yaml').read_text(encoding='utf-8')
sd = (REPO / 'etc' / 'SmartDNS' / 'smartdns.conf').read_text(encoding='utf-8')
mh = (REPO / 'etc' / 'mihomo' / 'base.yaml').read_text(encoding='utf-8')

check('AGH bind 127.0.0.1:3000', re.search(r'^\s*address:\s*127\.0\.0\.1:3000\s*$', agh, re.M))
check('SmartDNS bind 127.0.0.1:3721', re.search(r'^bind\s+127\.0\.0\.1:3721\s*$', sd, re.M))
check('SmartDNS bind-tcp 127.0.0.1:3721', re.search(r'^bind-tcp\s+127\.0\.0\.1:3721\s*$', sd, re.M))
check('SmartDNS UI 127.0.0.1:6080', 'smartdns-ui.ip http://127.0.0.1:6080' in sd)
check('mihomo external-controller 127.0.0.1:9090',
      re.search(r'^external-controller:\s*127\.0\.0\.1:9090\s*$', mh, re.M))
check('mihomo dns listen 127.0.0.1:1053', re.search(r'^\s*listen:\s*127\.0\.0\.1:1053\s*$', mh, re.M))
check('allow-lan 保持 true', re.search(r'^allow-lan:\s*true\s*$', mh, re.M))
check('bind-address 保持 "*"', re.search(r'^bind-address:\s*"\*"\s*$', mh, re.M))

for text, label in ((sd, 'smartdns.conf'), (mh, 'base.yaml'), (agh, 'AdGuardHome.yaml')):
    check(f'{label} 不含 0.0.0.0 监听', '0.0.0.0' not in text)

if fails:
    print('[x] 监听收敛门禁失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 监听收敛门禁通过: 4 处 127.0.0.1, allow-lan/bind-address 未改')
