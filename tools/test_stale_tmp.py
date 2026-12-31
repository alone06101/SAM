#!/usr/bin/env python3
"""过期 tmp 清理回归: watchdog.sh cleanup_stale_tmp() 静态+动态

覆盖:
  1. 静态: watchdog.sh 定义 cleanup_stale_tmp()，覆盖 install.warn / service.abnormal /
     diag.view（30 天）与 backup.stamp / backup.retry.stamp（7 天），循环体每轮调用
  2. 动态: 抽取函数到沙盒 tmp 目录执行：
     - 5 类过期文件全部被删，逐文件日志 + 汇总「守护: 清理 5 个过期 tmp 文件」
     - 5 个新文件全部保留且不写日志
     - backup.stamp 20 天（≥7 且 <30）被删，diag.view 20 天（<30 天）保留
     - service.abnormal 40 天但无 desc-watchdog-missing 标记保留
"""
import os
import pathlib
import shutil
import subprocess
import sys
import time

REPO = pathlib.Path(__file__).resolve().parent.parent
SANDBOX = pathlib.Path('/tmp/sam_stale_tmp')
fails = []


def check(name, cond, detail=''):
    if cond:
        print(f'  [v] {name}')
    else:
        print(f'  [x] {name} {detail}'.rstrip())
        fails.append(f'{name} {detail}'.strip())


def shell():
    for candidate in ('bash', 'mksh', 'sh'):
        if shutil.which(candidate):
            return candidate
    return 'sh'


wd_src = (REPO / 'scripts' / 'watchdog.sh').read_text(encoding='utf-8')

check('watchdog.sh 定义 cleanup_stale_tmp 并每轮调用',
      'cleanup_stale_tmp(){' in wd_src and '    cleanup_stale_tmp' in wd_src)
check('覆盖七个文件', 'for cs_f in install.warn service.abnormal diag.view cleanup.stamp desc-fail.stamp backup.stamp backup.retry.stamp; do' in wd_src)
check('watchdog.sh 写 cleanup_prev_at/count/prev_boot 并在清前读旧戳',
      'cleanup_prev_at=%s cleanup_prev_count=%s cleanup_prev_boot=%s cleanup_prev_names=%s' in wd_src
      and 'cs_prev_names=$(sed -n' in wd_src
      and 'cs_prev_boot=$(sed -n' in wd_src
      and 'cs_prev_at=$(sed -n' in wd_src and 'cs_prev_n=$(sed -n' in wd_src)
check('watchdog.sh 写 cleanup_boot',
      'cleanup_boot=%s' in wd_src and 'cs_boot=$(cat "${TMP_PATH}/boot.count"' in wd_src)
check('名单截断: 超 6 项写 (+N) 并另存 cleanup_full',
      'cs_full="${cs_names}"' in wd_src and 'if [ ${cs_n} -gt 6 ]; then' in wd_src
      and 'cs_names="${cs_short}(+$((cs_n - 6)))"' in wd_src
      and 'cleanup_full=%s' in wd_src and 'awk -F,' in wd_src)
check('清理后写 cleanup_names', 'cs_names="${cs_names},${cs_f}"' in wd_src
      and 'cleanup_names=%s' in wd_src)
check('30 天与 7 天阈值', '2592000' in wd_src and '604800' in wd_src
      and 'cs_label="30 天"' in wd_src and 'cs_label="7 天"' in wd_src)
check('service.abnormal 需 desc-watchdog-missing 标记',
      'if [ "${cs_f}" = "service.abnormal" ]; then' in wd_src
      and 'grep -q "desc-watchdog-missing"' in wd_src)
check('逐文件日志与汇总日志',
      '守护: 清理过期 ${cs_f}(超过 ${cs_label})' in wd_src
      and '守护: 清理 ${cs_n} 个过期 tmp 文件' in wd_src)
check('mtime 非纯数字跳过', "''|*[!0-9]*) continue ;;" in wd_src)
check('清理后写 cleanup.stamp', 'cleanup.stamp' in wd_src
      and "cleanup_at=%s cleanup_count=%s" in wd_src)

# --- 动态 ---
try:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    (SANDBOX / 'tmp').mkdir(parents=True, exist_ok=True)
    start = wd_src.index('cleanup_stale_tmp(){')
    end = wd_src.index('\n}\n', start) + len('\n}\n')
    (SANDBOX / 'fn.sh').write_text(wd_src[start:end], encoding='utf-8')
    driver = SANDBOX / 'driver.sh'
    driver.write_text(
        f'TMP_PATH={SANDBOX}/tmp\n'
        f'log(){{ echo "[$1] $2" >> "{SANDBOX}/log"; }}\n'
        f'. {SANDBOX}/fn.sh\n'
        'cleanup_stale_tmp\n', encoding='utf-8')

    def run():
        log_file = SANDBOX / 'log'
        if log_file.exists():
            log_file.unlink()
        res = subprocess.run([shell(), str(driver)], capture_output=True, text=True, timeout=60)
        out = log_file.read_text(encoding='utf-8') if log_file.exists() else ''
        return res, out

    now = time.time()
    day = 86400

    def mk(name, age_days, content='x\n'):
        f = SANDBOX / 'tmp' / name
        f.write_text(content, encoding='utf-8')
        t = now - age_days * day
        os.utime(f, (t, t))
        return f

    # 场景 A: 五类过期文件
    fa = [
        mk('install.warn', 40, 'conf-restored 2026-11-10 00:00:00 origin_lines=1 lines=129 source=default\n'),
        mk('service.abnormal', 40, 'desc-watchdog-missing 2026-11-10 00:00:00 down=[mihomo]\n'),
        mk('diag.view', 40, 'state=running\n'),
        mk('backup.stamp', 8, '1790000000\n'),
        mk('backup.retry.stamp', 8, '1790000000\n'),
    ]
    res, out = run()
    check('A 退出 0', res.returncode == 0, res.stderr[-200:])
    check('A 五个过期文件全部删除', all(not f.exists() for f in fa),
          str([f.name for f in fa if f.exists()]))
    check('A 逐文件日志 30 天', '守护: 清理过期 install.warn(超过 30 天)' in out
          and '守护: 清理过期 service.abnormal(超过 30 天)' in out
          and '守护: 清理过期 diag.view(超过 30 天)' in out, out[-300:])
    check('A 逐文件日志 7 天', '守护: 清理过期 backup.stamp(超过 7 天)' in out
          and '守护: 清理过期 backup.retry.stamp(超过 7 天)' in out, out[-300:])
    check('A 汇总日志 5 个', '守护: 清理 5 个过期 tmp 文件' in out, out[-300:])
    cs_stamp = SANDBOX / 'tmp' / 'cleanup.stamp'
    check('A 写出 cleanup.stamp 含 cleanup_count=5 与五个名字',
          cs_stamp.exists()
          and 'cleanup_count=5' in cs_stamp.read_text(encoding='utf-8')
          and 'cleanup_at=' in cs_stamp.read_text(encoding='utf-8')
          and 'cleanup_names=install.warn,service.abnormal,diag.view,backup.stamp,backup.retry.stamp'
              in cs_stamp.read_text(encoding='utf-8'), 'cleanup.stamp 内容不符')

    # 场景 B: 全新文件
    fb = [mk(n, 0, 'desc-watchdog-missing 2026-12-30 00:00:00 down=[mihomo]\n' if n == 'service.abnormal' else 'x\n')
          for n in ('install.warn', 'service.abnormal', 'diag.view', 'backup.stamp', 'backup.retry.stamp')]
    res, out = run()
    check('B 新文件全部保留', all(f.exists() for f in fb), str([f.name for f in fb if not f.exists()]))
    check('B 无清理日志', '清理过期' not in out and '个过期 tmp 文件' not in out, out[-200:])
    check('B 未清理时不改写 cleanup.stamp',
          (SANDBOX / 'tmp' / 'cleanup.stamp').exists()
          and 'cleanup_count=5' in (SANDBOX / 'tmp' / 'cleanup.stamp').read_text(encoding='utf-8'),
          'B 改写了 cleanup.stamp')
    for f in fb:
        f.unlink()

    # 场景 C: 7 天阈值 vs 30 天阈值
    f_stamp = mk('backup.stamp', 20, 'x\n')
    f_diag = mk('diag.view', 20, 'x\n')
    res, out = run()
    check('C backup.stamp 20 天被删', not f_stamp.exists(), 'backup.stamp 仍存在')
    check('C diag.view 20 天保留', f_diag.exists(), 'diag.view 被误删')
    check('C 汇总 1 个', '守护: 清理 1 个过期 tmp 文件' in out, out[-200:])
    if f_diag.exists():
        f_diag.unlink()

    # 场景 D: service.abnormal 无 desc 标记
    f_ab = mk('service.abnormal', 40, 'other-marker 2026-11-10 00:00:00\n')
    res, out = run()
    check('D 无 desc 标记的 service.abnormal 保留', f_ab.exists(), 'service.abnormal 被误删')
    check('D 不写日志', '清理过期' not in out, out[-200:])
    if f_ab.exists():
        f_ab.unlink()

    # 场景 E: cleanup.stamp 自身超 30 天被清掉并重写
    f_cs = mk('cleanup.stamp', 40, 'cleanup_at=1790000000 cleanup_count=9 cleanup_names=old\n')
    res, out = run()
    check('E 过期 cleanup.stamp 被删并重写', f_cs.exists()
          and 'cleanup_names=cleanup.stamp' in f_cs.read_text(encoding='utf-8')
          and 'cleanup_count=1' in f_cs.read_text(encoding='utf-8'), 'cleanup.stamp 未重写')
    check('E 过期 cleanup.stamp 计入清理日志',
          '守护: 清理过期 cleanup.stamp(超过 30 天)' in out
          and '守护: 清理 1 个过期 tmp 文件' in out, out[-300:])

    # 场景 F: 7 项全过期 → cleanup_names 截到 6 项带 (+1)，cleanup_full 存完整 7 项
    mk('install.warn', 40, 'conf-restored 2026-11-01 00:00:00 origin_lines=1 lines=129 source=default\n')
    mk('service.abnormal', 40, 'desc-watchdog-missing 2026-11-01 00:00:00 down=[mihomo]\n')
    mk('diag.view', 40, 'state=running\n')
    mk('desc-fail.stamp', 40, '1790000000\n')
    mk('backup.stamp', 8, '1790000000\n')
    mk('backup.retry.stamp', 8, '1790000000\n')
    mk('cleanup.stamp', 40, 'cleanup_at=1790000000 cleanup_count=9 cleanup_names=old\n')
    res, out = run()
    cs_text = (SANDBOX / 'tmp' / 'cleanup.stamp').read_text(encoding='utf-8')
    check('F 汇总 7 个', '守护: 清理 7 个过期 tmp 文件' in out, out[-200:])
    check('F cleanup_names 截为 6 项 + (+1)',
          'cleanup_names=install.warn,service.abnormal,diag.view,cleanup.stamp,desc-fail.stamp,backup.stamp(+1)' in cs_text,
          cs_text.strip())
    check('F cleanup_full 保留完整 7 项',
          'cleanup_full=install.warn,service.abnormal,diag.view,cleanup.stamp,desc-fail.stamp,backup.stamp,backup.retry.stamp' in cs_text,
          cs_text.strip())
    check('F cleanup_count=7', 'cleanup_count=7' in cs_text, cs_text.strip())

    # 场景 G: 清理戳带上 cleanup_boot(本次开机 boot.count) 且 2 项不截断
    mk('boot.count', 0, '140\n')
    mk('install.warn', 40, 'conf-restored 2026-11-01 00:00:00 origin_lines=1 lines=129 source=backup\n')
    mk('backup.stamp', 8, '1790000000\n')
    res, out = run()
    cs_g = (SANDBOX / 'tmp' / 'cleanup.stamp').read_text(encoding='utf-8')
    check('G cleanup_boot 写当次 boot.count=140', 'cleanup_boot=140' in cs_g, cs_g.strip())
    check('G 2 项不截断 names 完整', 'cleanup_names=install.warn,backup.stamp' in cs_g, cs_g.strip())
    check('G 无 (+N) 尾缀', '(+' not in cs_g.split('cleanup_names=')[1].split()[0], cs_g.strip())
    check('G cleanup_full 与 names 同为 2 项',
          'cleanup_full=install.warn,backup.stamp' in cs_g, cs_g.strip())

    # 场景 H: 第二次清理把上一次的 at/count 带进 cleanup_prev_*
    cs_h = SANDBOX / 'tmp' / 'cleanup.stamp'
    if cs_h.exists():
        cs_h.unlink()
    mk('backup.stamp', 8, '1790000000\n')
    res, out = run()
    first = cs_h.read_text(encoding='utf-8')
    check('H 首次清理 prev_at=none prev_count=0',
          'cleanup_prev_at=none' in first and 'cleanup_prev_count=0' in first, first.strip())
    check('H 首次清理 prev_boot=none', 'cleanup_prev_boot=none' in first, first.strip())
    check('H 首次清理 prev_names=none', 'cleanup_prev_names=none' in first, first.strip())
    first_at = first.split('cleanup_at=')[1].split()[0]
    mk('backup.stamp', 8, '1790000000\n')
    res, out = run()
    second = cs_h.read_text(encoding='utf-8')
    check('H 第二次 prev_at=上一次 cleanup_at', 'cleanup_prev_at=' + first_at in second, second.strip())
    check('H 第二次 prev_count=上一次 count(1)', 'cleanup_prev_count=1' in second, second.strip())
    check('H 第二次 count=1', 'cleanup_count=1' in second, second.strip())
    check('H 第二次 prev_boot=上一次 boot(140)', 'cleanup_prev_boot=140' in second, second.strip())
    check('H 第二次 prev_names=上一次名单(backup.stamp)',
          'cleanup_prev_names=backup.stamp' in second, second.strip())

    # 场景 I: 上一轮名单截断含 (+1) → 下次清理 prev_names 原样带 (+1)
    cs_h.write_text('cleanup_at=1790000000 cleanup_count=7 cleanup_names=a,b,c,d,e,f(+1) '
                    'cleanup_full=a,b,c,d,e,f,g cleanup_boot=140\n', encoding='utf-8')
    mk('backup.stamp', 8, '1790000000\n')
    res, out = run()
    third = cs_h.read_text(encoding='utf-8')
    check('I prev_names 带 (+1) 原样继承',
          'cleanup_prev_names=a,b,c,d,e,f(+1)' in third, third.strip())
    check('I 本次 names=backup.stamp', 'cleanup_names=backup.stamp' in third, third.strip())
    check('I prev_full 继承上一次 cleanup_full(a,b,c,d,e,f,g)',
          'cleanup_prev_full=a,b,c,d,e,f,g' in third, third.strip())
except Exception as exc:  # noqa: BLE001
    check('动态段无异常', False, repr(exc))

if fails:
    print('[x] 过期 tmp 清理回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 过期 tmp 清理回归通过: 30 天三残留 / 7 天双备份戳 / 新文件与无标记保留 / 汇总日志')
