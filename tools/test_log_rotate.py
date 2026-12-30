#!/usr/bin/env python3
"""日志轮转回归: rotate_log(mv) / rotate_append_log(原地截断, inode 不变), 保留尾 200 行"""
import os
import pathlib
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


wd = (REPO / 'scripts' / 'watchdog.sh').read_text(encoding='utf-8')
fn_log = extract_function(wd, 'rotate_log')
fn_append = extract_function(wd, 'rotate_append_log')

with tempfile.TemporaryDirectory() as tmp:
    body = '\n'.join(f'line-{i}' for i in range(300)) + '\n'

    log_path = pathlib.Path(tmp) / 'module.log'
    log_path.write_text(body)
    before_inode = log_path.stat().st_ino
    script = f'LOG_MAX_SIZE=1024\nLOG_FILE="{log_path}"\n{fn_log}\nrotate_log\n'
    r = subprocess.run(['bash', '-c', script], capture_output=True, text=True)
    lines = log_path.read_text().splitlines()
    check('rotate_log 退出 0', r.returncode == 0, r.stderr)
    check('rotate_log 保留 200 行', len(lines) == 200, str(len(lines)))
    check('rotate_log 保留最新行', lines[-1] == 'line-299', lines[-1] if lines else '')
    check('rotate_log 用 mv 换 inode', log_path.stat().st_ino != before_inode)

    append_path = pathlib.Path(tmp) / 'smartdns.log'
    append_path.write_text(body)
    before_inode = append_path.stat().st_ino
    script = (f'LOG_MAX_SIZE=1024\n{fn_append}\nrotate_append_log "{append_path}"\n')
    r = subprocess.run(['bash', '-c', script], capture_output=True, text=True)
    lines = append_path.read_text().splitlines()
    check('rotate_append_log 退出 0', r.returncode == 0, r.stderr)
    check('rotate_append_log 保留 200 行', len(lines) == 200, str(len(lines)))
    check('rotate_append_log 保留最新行', lines[-1] == 'line-299', lines[-1] if lines else '')
    check('rotate_append_log 保持 inode(O_APPEND 安全)', append_path.stat().st_ino == before_inode)

    small = pathlib.Path(tmp) / 'small.log'
    small.write_text(body)
    script = f'LOG_MAX_SIZE=999999\nLOG_FILE="{small}"\n{fn_log}\nrotate_log\n'
    subprocess.run(['bash', '-c', script], capture_output=True, text=True)
    check('未超限时不动日志', len(small.read_text().splitlines()) == 300)

if fails:
    print('[x] 日志轮转回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 日志轮转回归通过: 200 行保留 / mv 与原地截断语义')
