#!/usr/bin/env python3
"""SmartDNS 参数门禁: rr-ttl-min 600 / cache-size 4096 / bind-tcp / first-ping"""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
conf = (REPO / 'etc' / 'SmartDNS' / 'smartdns.conf').read_text(encoding='utf-8')
lines = {line.strip() for line in conf.splitlines() if line.strip()}
fails = []

for expected in ('bind 127.0.0.1:3721', 'bind-tcp 127.0.0.1:3721', 'cache-size 4096',
                 'rr-ttl-min 600', 'rr-ttl-max 86400', 'serve-expired-reply-ttl 5',
                 'response-mode first-ping', 'dualstack-ip-selection yes',
                 'smartdns-ui.user root', 'smartdns-ui.password root'):
    if expected not in lines:
        fails.append(f'缺少参数行: {expected}')

for forbidden in ('rr-ttl-min 5', 'cache-size -1', 'bind 0.0.0.0', 'bind-tcp 0.0.0.0'):
    if any(line == forbidden or line.startswith(forbidden + ' ') for line in lines):
        fails.append(f'仍含旧参数: {forbidden}')

if 'smartdns-ui.password' not in conf:
    fails.append('缺 smartdns-ui.password')

if fails:
    print('[x] SmartDNS 参数门禁失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] SmartDNS 参数门禁通过: rr-ttl-min/cache-size/bind-tcp/first-ping')
