#!/usr/bin/env python3
"""叠挂卸载回归: umount_hosts 循环摘到干净, 上限 8 层, 单次失败立即停"""
import os
import pathlib
import stat
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


def extract_function(text, name):
    start = text.index(name + '(){')
    end = text.index('\n}', start) + 2
    return text[start:end + 2]


base = (REPO / 'scripts' / 'base.sh').read_text(encoding='utf-8')
module_sh = (REPO / 'scripts' / 'inotify' / 'module.sh').read_text(encoding='utf-8')
check('module.sh 保留 umount_hosts_all', 'umount_hosts_all(){' in module_sh)
check('module.sh 上限 8 层', '-le 8 ] || break' in module_sh)

fn = extract_function(base, 'umount_hosts')

with tempfile.TemporaryDirectory() as tmp:
    mock = pathlib.Path(tmp) / 'bin'
    mock.mkdir()
    state = pathlib.Path(tmp) / 'state'
    log = pathlib.Path(tmp) / 'umount.log'
    mount_sh = mock / 'mount'
    mount_sh.write_text('''#!/bin/sh
n=$(cat "${MOCK_STATE:-/tmp/state}" 2>/dev/null || echo 0)
i=0
while [ "$i" -lt "$n" ]; do
    echo "tmpfs on /system/etc/hosts type tmpfs (rw,seclabel)"
    i=$((i+1))
done
exit 0
''')
    umount_sh = mock / 'umount'
    umount_sh.write_text('''#!/bin/sh
echo "$1" >> "${MOCK_LOG:-/tmp/umount.log}"
if [ "${MOCK_FAIL:-0}" = "1" ]; then
    exit 32
fi
n=$(cat "${MOCK_STATE:-/tmp/state}" 2>/dev/null || echo 0)
echo $((n-1)) > "${MOCK_STATE:-/tmp/state}"
exit 0
''')
    for path in (mount_sh, umount_sh):
        path.chmod(path.stat().st_mode | stat.S_IEXEC)

    def run_case(layers, fail):
        state.write_text(str(layers))
        log.write_text('')
        env = dict(os.environ)
        env['PATH'] = f'{mock}:{env.get("PATH", "")}'
        env['MOCK_STATE'] = str(state)
        env['MOCK_LOG'] = str(log)
        env['MOCK_FAIL'] = '1' if fail else '0'
        script = fn + '\numount_hosts\n'
        result = subprocess.run(['bash', '-c', script], env=env, capture_output=True, text=True)
        return result, int(state.read_text() or 0), len(log.read_text().splitlines())

    result, left, calls = run_case(3, False)
    check('3 层叠挂全部摘除', left == 0 and calls == 3 and result.returncode == 0,
          f'left={left} calls={calls} rc={result.returncode}')

    result, left, calls = run_case(12, False)
    check('超 8 层时停在 8 次', calls == 8 and left == 4, f'left={left} calls={calls}')

    result, left, calls = run_case(3, True)
    check('umount 失败立即停止', calls == 1 and left == 3 and result.returncode == 0,
          f'left={left} calls={calls} rc={result.returncode}')

if fails:
    print('[x] 叠挂卸载回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 叠挂卸载回归通过: 循环摘净/上限 8 层/失败即停')
