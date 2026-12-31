#!/usr/bin/env python3
"""只读诊断与一键取证回归(diagnose.sh / collect.sh)

沙盒建在 /data/adb/modules/SAM，只做只读采集；报告写到 /data/adb/SAM-debug。
覆盖:
  1. diagnose.sh 全量模式退出 0 并输出各段(模块目录 / DNS 链路 / 服务)
  2. diagnose.sh --auto-stop 只输出自动停止分析
  3. collect.sh 生成 SAM-report-*.txt，内容含 diagnose 全量输出
  4. collect.sh list 能列出报告
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
SANDBOX = pathlib.Path('/data/adb/modules/SAM')
DEBUG_DIR = pathlib.Path('/data/adb/SAM-debug')
fails = []

if os.geteuid() != 0:
    print('[×] diagnose.sh 要求 uid=0 才能得到有效结论(非 root 下 iptables/dumpsys/模块目录全不可访问)，'
          '请用 sudo 运行本测试')
    sys.exit(1)


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}'.strip())


def clear_dir(path):
    """清空目录内容但保留目录本身: /data/adb 由 root 拥有，runner 无权删目录本身"""
    if not path.exists():
        return
    for child in path.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def shell():
    """POSIX 脚本在 bash 下行为稳定；CI 的 mksh 与本地差异不做依赖"""
    for candidate in ('bash', 'mksh', 'sh'):
        if shutil.which(candidate):
            return candidate
    return 'sh'


def prepare():
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    for sub in ('etc/AdGuardHome', 'etc/SmartDNS', 'etc/mihomo', 'etc/crontabs', 'tmp'):
        (SANDBOX / sub).mkdir(parents=True, exist_ok=True)
    shutil.copytree(REPO / 'scripts', SANDBOX / 'scripts')
    shutil.copy2(REPO / 'setting.conf', SANDBOX / 'setting.conf')
    shutil.copy2(REPO / 'module.prop', SANDBOX / 'module.prop')
    shutil.copy2(REPO / 'etc' / 'hosts', SANDBOX / 'etc' / 'hosts')
    shutil.copy2(REPO / 'etc' / 'AdGuardHome' / 'AdGuardHome.yaml',
                 SANDBOX / 'etc' / 'AdGuardHome' / 'AdGuardHome.yaml')
    shutil.copy2(REPO / 'etc' / 'SmartDNS' / 'smartdns.conf',
                 SANDBOX / 'etc' / 'SmartDNS' / 'smartdns.conf')
    shutil.copy2(REPO / 'etc' / 'crontabs' / 'root', SANDBOX / 'etc' / 'crontabs' / 'root')


def run(script, *args):
    return subprocess.run([shell(), str(SANDBOX / 'scripts' / script), *args],
                          capture_output=True, text=True, timeout=300)


try:
    prepare()
    version = re.search(r'^version=(.+)$', (REPO / 'module.prop').read_text(encoding='utf-8'), re.M).group(1)

    diag = run('diagnose.sh')
    check('diagnose 全量退出 0', diag.returncode == 0, diag.stderr[-300:])
    check('诊断报告标题存在', 'SAM 诊断报告' in diag.stdout)
    check('诊断含模块版本', version in diag.stdout, f'期望 {version}')
    check('诊断含模块目录段', '模块目录' in diag.stdout)
    check('诊断含关键命令段', '关键命令' in diag.stdout)
    check('诊断含 DNS 检查输出', 'dns.sh check' in diag.stdout or 'DNS' in diag.stdout)

    # 报告头「清理开机」行: cleanup_boot 与当前 tmp/boot.count 对照
    (SANDBOX / 'tmp' / 'boot.count').write_text('140\n', encoding='utf-8')
    (SANDBOX / 'tmp' / 'cleanup.stamp').write_text(
        'cleanup_at=1790000000 cleanup_count=2 cleanup_names=a,b cleanup_full=a,b cleanup_boot=140'
        ' cleanup_prev_at=1789990000 cleanup_prev_count=1 cleanup_prev_boot=140'
        ' cleanup_prev_names=a,b(+2)\n',
        encoding='utf-8')
    diag_boot = run('diagnose.sh')
    check('报告头清理开机与当前一致', '清理开机' in diag_boot.stdout
          and 'boot=140（与当前一致）' in diag_boot.stdout, diag_boot.stdout[:500])
    (SANDBOX / 'tmp' / 'boot.count').write_text('141\n', encoding='utf-8')
    diag_boot2 = run('diagnose.sh')
    check('报告头清理开机与当前一致', '上一次清理' in diag_boot.stdout
          and '1789990000 / 1 个 · boot=140（与当前一致）' in diag_boot.stdout,
          diag_boot.stdout[:600])
    check('报告头清理开机与当前不一致', 'boot=140（与当前不一致' in diag_boot2.stdout,
          diag_boot2.stdout[:500])
    check('报告头上一次清理与当前不一致', '1789990000 / 1 个 · boot=140（与当前不一致' in diag_boot2.stdout,
          diag_boot2.stdout[:600])
    check('报告头上次名单原值保留 (+2) 带省略项数', '上次名单' in diag_boot.stdout
          and 'a,b(+2)（短表省略 2 项）' in diag_boot.stdout, diag_boot.stdout[:700])
    for f in ('cleanup.stamp', 'boot.count'):
        fp = SANDBOX / 'tmp' / f
        if fp.exists():
            fp.unlink()

    auto = run('diagnose.sh', '--auto-stop')
    check('--auto-stop 退出 0', auto.returncode == 0, auto.stderr[-300:])
    check('--auto-stop 输出自动停止分析', '服务自动停止分析' in auto.stdout)
    check('--auto-stop 不输出模块目录段', '模块目录' not in auto.stdout)

    clear_dir(DEBUG_DIR)
    (SANDBOX / 'tmp' / 'boot.count').write_text('141\n', encoding='utf-8')
    (SANDBOX / 'tmp' / 'cleanup.stamp').write_text(
        'cleanup_at=1790000100 cleanup_count=3 cleanup_names=a,b,c cleanup_full=a,b,c cleanup_boot=141'
        ' cleanup_prev_at=1790000000 cleanup_prev_count=2 cleanup_prev_boot=141'
        ' cleanup_prev_names=a,b,c(+2)\n',
        encoding='utf-8')
    collected = run('collect.sh')
    check('collect 退出 0', collected.returncode == 0, collected.stderr[-300:])
    reports = sorted(DEBUG_DIR.glob('SAM-report-*.txt')) if DEBUG_DIR.exists() else []
    check('生成 SAM-report-*.txt', len(reports) >= 1, str(reports))
    if reports:
        text = reports[0].read_text(encoding='utf-8', errors='replace')
        check('报告含诊断全量输出', 'SAM 诊断报告' in text)
        check('报告含模块日志段', 'module.log' in text)
        check('报告头含清理开机/上次清理/描述刷新失败行',
              '清理开机' in text and '上次清理' in text and '描述刷新失败' in text)
        check('collect 报告头含上一次清理行(一致)带距今',
              '上一次清理: 1790000000 / 2 个（距今 ' in text
              and ' · boot=141（与当前一致）' in text)
        check('collect 报告头含上次名单行带省略项数',
              '上次名单: a,b,c(+2)（短表省略 2 项）' in text)
    listed = run('collect.sh', 'list')
    check('collect list 退出 0', listed.returncode == 0, listed.stderr[-200:])
    check('collect list 列出报告', 'SAM-report-' in listed.stdout)
finally:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    clear_dir(DEBUG_DIR)

if fails:
    print('[x] 只读诊断 / 一键取证回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 只读诊断 / 一键取证回归通过: diagnose 全量 / --auto-stop / collect 报告 / list')
