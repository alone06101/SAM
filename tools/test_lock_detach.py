#!/usr/bin/env python3
"""目录锁 / detach_exec / protect_process 回归"""
import pathlib
import os
import subprocess
import sys
import tempfile
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
base = (REPO / 'scripts' / 'base.sh').read_text(encoding='utf-8')
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


def extract_function(text, name):
    start = text.index(name + '(){')
    end = text.index('\n}', start) + 2
    return text[start:end + 2]


check('protect_process 写 oom_score_adj -1000', 'echo -1000 > "/proc/${protect_pid}/oom_score_adj"' in base)
check('protect_process 迁移 cgroup', 'protect_cgroup "${protect_pid}"' in base)
check('protect_cgroup 存在', 'protect_cgroup(){' in base)
check('detach_exec setsid 优先', 'if has_cmd setsid' in base and 'setsid "$@" &' in base)
check('detach_exec nohup 回退', 'nohup "$@" &' in base)
check('目录锁用 mkdir 原子创建', 'while ! mkdir "${sam_lock_dir}"' in base)
check('目录锁 pid 判活', 'kill -0 "${sam_lock_pid}"' in base)
check('解锁仅持有者可删', '[ "${sam_release_pid}" = "$$" ]' in base)

fns = '\n'.join(extract_function(base, n)
                for n in ('has_cmd', 'detach_exec', 'sam_lock_acquire', 'sam_lock_release'))

with tempfile.TemporaryDirectory() as tmp:
    script = f'''TMP_PATH="{tmp}"
{fns}
sam_lock_acquire "unit" 1; echo "first=$?"
sam_lock_acquire "unit" 1; echo "second=$?"
sam_lock_release "unit"
sam_lock_acquire "unit" 1; echo "third=$?"
mkdir -p "${{TMP_PATH}}/.stale.lock"; echo 999999 > "${{TMP_PATH}}/.stale.lock/pid"
sam_lock_acquire "stale" 1; echo "stale=$?"
'''
    r = subprocess.run(['bash', '-c', script], capture_output=True, text=True, timeout=60)
    check('首次加锁成功', 'first=0' in r.stdout, r.stdout)
    check('同进程重复加锁被拒', 'second=1' in r.stdout, r.stdout)
    check('释放后可再加锁', 'third=0' in r.stdout, r.stdout)
    check('死 pid 锁可接管', 'stale=0' in r.stdout, r.stdout)

    out = pathlib.Path(tmp) / 'detached.out'
    script = f'''{extract_function(base, 'has_cmd')}
{extract_function(base, 'detach_exec')}
detach_exec sh -c 'echo detached-ok > "{out}"'
'''
    subprocess.run(['bash', '-c', script], capture_output=True, text=True, timeout=60)
    time.sleep(1)
    check('detach_exec 后台执行成功', out.is_file() and 'detached-ok' in out.read_text())

if fails:
    print('[x] 锁/detach 回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 锁/detach 回归通过: 目录锁互斥/死 pid 接管/setsid 剥离/oom 保护')
