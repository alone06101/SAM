#!/usr/bin/env python3
"""supervisor / initrc 托管回归"""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
sup = (REPO / 'scripts' / 'supervisor.sh').read_text(encoding='utf-8')
rc = (REPO / 'initrc' / 'sam.rc').read_text(encoding='utf-8')
svc = (REPO / 'scripts' / 'service.sh').read_text(encoding='utf-8')
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


check('supervisor 单实例锁', 'sam_lock_acquire "supervisor_instance" 2 || exit 0' in sup)
check('supervisor 退出释放锁', 'sam_lock_release "supervisor_instance"' in sup)
check('supervisor 检测 watchdog', 'pgrep -f "${SCRIPTS_PATH}/watchdog.sh"' in sup)
check('supervisor 重新拉起', 'detach_exec sh "${SCRIPTS_PATH}/watchdog.sh"' in sup)
check('supervisor 30 秒周期', 'sleep 30' in sup)
check('supervisor 记事件', 'supervisor restart watchdog' in sup)
check('supervisor 停止态不拉起', 'stopped*)' in sup)
check('supervisor 保护自身', 'protect_process "$$"' in sup)

check('initrc 服务名', 'service sam-supervisor' in rc)
check('initrc 执行 supervisor.sh', '/data/adb/modules/SAM/scripts/supervisor.sh' in rc)
check('initrc user root', 'user root' in rc)
check('initrc seclabel ksu', 'seclabel u:r:ksu:s0' in rc)
check('initrc late_start', 'class late_start' in rc)

check('service.sh 定义 ensure_watchdog', 'ensure_watchdog(){' in svc)
check('ensure_watchdog 拉起 watchdog', 'detach_exec sh "${SCRIPTS_PATH}/watchdog.sh"' in svc)
check('ensure_watchdog 拉起 supervisor', 'detach_exec sh "${SCRIPTS_PATH}/supervisor.sh"' in svc)
check('start 末尾调用 ensure_watchdog', 'ensure_watchdog' in svc.split('case "$1" in')[-1])

if fails:
    print('[x] supervisor/initrc 回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] supervisor/initrc 回归通过: 单实例锁/拉起/兜底/init 托管字段')
