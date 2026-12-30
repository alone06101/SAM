#!/usr/bin/env python3
"""Hosts DNS 重写回归: etc/hosts -> AdGuardHome $dnsrewrite 本地过滤器(不挂载)"""
import pathlib
import re
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
SANDBOX = pathlib.Path('/data/adb/modules/SAM')
FILTER = SANDBOX / 'etc' / 'AdGuardHome' / 'data' / 'userfilters' / 'sam-hosts.txt'
CONF = SANDBOX / 'etc' / 'AdGuardHome' / 'AdGuardHome.yaml'
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


def prepare():
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    (SANDBOX / 'etc' / 'AdGuardHome').mkdir(parents=True)
    shutil.copytree(REPO / 'scripts', SANDBOX / 'scripts')
    shutil.copy2(REPO / 'setting.conf', SANDBOX / 'setting.conf')
    shutil.copy2(REPO / 'etc' / 'hosts', SANDBOX / 'etc' / 'hosts')
    shutil.copy2(REPO / 'etc' / 'AdGuardHome' / 'AdGuardHome.yaml', CONF)
    conf = (SANDBOX / 'setting.conf').read_text(encoding='utf-8')
    for key, value in (('SMARTDNS_ENABLE', 'false'), ('AGH_ENABLE', 'false'),
                       ('MIHOMO_ENABLE', 'false'), ('HOST_ENABLE', 'true'),
                       ('HOST_METHOD', 'dns')):
        conf = re.sub(rf'^{key}=.*$', f'{key}={value}', conf, flags=re.M)
    (SANDBOX / 'setting.conf').write_text(conf, encoding='utf-8')


def run(op):
    return subprocess.run(['bash', str(SANDBOX / 'scripts' / 'update' / 'agh_hosts.sh'), op],
                          capture_output=True, text=True, timeout=180)


try:
    prepare()
    sync = run('sync')
    check('sync 退出 0', sync.returncode == 0, sync.stderr[-400:])
    check('过滤器文件已生成', FILTER.is_file())
    text = FILTER.read_text(encoding='utf-8') if FILTER.is_file() else ''
    check('过滤器头', '! SAM Hosts DNS rewrite' in text)
    check('A 规则 dnsrewrite',
          '||bigota.d.miui.com^$dnsrewrite=NOERROR;A;110.43.121.13' in text,
          text[:200])
    check('IPv6 规则输出为 AAAA',
          any('^$dnsrewrite=NOERROR;AAAA;' in line for line in text.splitlines()))
    check('不输出被跳过的 localhost 规则', '||localhost^' not in text)
    check('不输出 /etc/hosts 自身注释域名', '||ip6-localhost^' not in text)
    yaml = CONF.read_text(encoding='utf-8')
    check('AGH 配置登记过滤器条目', 'sam-hosts.txt' in yaml)
    check('AGH 过滤器 id 固定', 'id: 900000001' in yaml)
    check('AGH 过滤器名称', 'name: SAM Hosts (DNS)' in yaml)
    check('AGH 条目 enabled', 'enabled: true' in yaml)

    cleared = run('clear')
    check('clear 退出 0', cleared.returncode == 0, cleared.stderr[-400:])
    after = FILTER.read_text(encoding='utf-8') if FILTER.is_file() else ''
    check('clear 后无 dnsrewrite 规则', 'dnsrewrite' not in after)
    check('clear 后保留过滤器头', '! SAM Hosts DNS rewrite' in after)
    check('sync/clear 后未调用 mount 挂载 /system/etc/hosts',
          'mount -o bind' not in (SANDBOX / 'scripts' / 'update' / 'agh_hosts.sh').read_text())
finally:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)

if fails:
    print('[x] Hosts DNS 重写回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] Hosts DNS 重写回归通过: sync/clear/过滤器条目/AAAA 规则')
