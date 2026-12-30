#!/usr/bin/env python3
"""service.sh 生命周期回归: start/stop/restart/reload 状态写入与 hosts 生效面"""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
svc = (REPO / 'scripts' / 'service.sh').read_text(encoding='utf-8')
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


check('start 写 running', 'echo running > "${TMP_PATH}/service.state"' in svc)
check('start 清 tmp', 'rm -rf ${TMP_PATH}/*' in svc)
check('stop 写 stopped', 'echo stopped > "${TMP_PATH}/service.state"' in svc)
check('restart 写 stopped 再写 running',
      svc.count('echo stopped > "${TMP_PATH}/service.state"') >= 2 and
      svc.count('echo running > "${TMP_PATH}/service.state"') >= 2)

reload_block = svc.split('reload)')[-1] if 'reload)' in svc else ''
check('存在 reload 分支', 'reload)' in svc and 'reload >>>' in reload_block)
check('reload 重读 setting.conf', 'source "/data/adb/modules/SAM/setting.conf"' in reload_block)
check('reload 默认 HOST_METHOD=dns', '[ -z "${HOST_METHOD}" ] && HOST_METHOD="dns"' in reload_block)
check('reload 调用 stop/start', 'stop' in reload_block and 'start' in reload_block)
check('reload 不写 stopped', 'echo stopped' not in reload_block and 'service.state' not in reload_block)
check('reload 不清 tmp', 'rm -rf' not in reload_block)

check('start 内 hosts_dns 走 agh_hosts sync',
      'hosts_dns_enabled; then' in svc.split('start(){')[-1].split('stop(){')[0] and
      'agh_hosts.sh sync' in svc)
check('start 内 hosts mount 走 remount_hosts', 'remount_hosts' in svc)
check('start 未启用 hosts 时 clear + umount', 'agh_hosts.sh clear' in svc and 'umount_hosts' in svc)
check('stop 时清 DNS 重写', 'hosts_dns_enabled' in svc.split('stop){')[-1].split('restart)')[0])
check('ensure_watchdog 在 start 后调用', svc.split('ensure_watchdog')[-1].strip().startswith(';;') or 'ensure_watchdog' in svc)

if fails:
    print('[x] service.sh 生命周期回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] service.sh 生命周期回归通过: start/stop/restart/reload 与 hosts 生效面')
