#!/usr/bin/env python3
"""service.sh start 的 tmp 保留回归: cleanup.stamp / desc-fail.stamp 跨重启存活

覆盖:
  1. 静态: start 分支先 mv 两枚戳为 .keep.<名>，再 rm -rf ${TMP_PATH}/*，最后 mv 回来
  2. 动态: 抽取该段到沙盒执行，四类文件行为正确:
     - cleanup.stamp / desc-fail.stamp 内容原样保留
     - install.warn 等普通残留被删
     - .keep.* 临时名无残留
     - service.state 写成 running
"""
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
SANDBOX = pathlib.Path('/tmp/sam_tmp_persist')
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


src = (REPO / 'scripts' / 'service.sh').read_text(encoding='utf-8')

check('service.sh 逐枚戳 mv 成点前缀',
      'for sr_f in cleanup.stamp desc-fail.stamp; do' in src
      and 'mv "${TMP_PATH}/${sr_f}" "${TMP_PATH}/.keep.${sr_f}"' in src
      and 'mv "${TMP_PATH}/.keep.${sr_f}" "${TMP_PATH}/${sr_f}"' in src)
check('mv 回写在 rm -rf 之后',
      src.index('mv "${TMP_PATH}/${sr_f}" "${TMP_PATH}/.keep.${sr_f}"')
      < src.index('rm -rf ${TMP_PATH}/*')
      < src.index('mv "${TMP_PATH}/.keep.${sr_f}" "${TMP_PATH}/${sr_f}"'))
check('service.sh 仍有 rm -rf ${TMP_PATH}/*',
      'rm -rf ${TMP_PATH}/*' in src)
check('保留名单只含两枚戳',
      'for sr_f in cleanup.stamp desc-fail.stamp; do' in src
      and 'install.warn' not in src[src.index('for sr_f in cleanup.stamp'):src.index('for sr_f in cleanup.stamp') + 400])

try:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    tmp = SANDBOX / 'tmp'
    tmp.mkdir(parents=True, exist_ok=True)
    seg_start = src.index('        for sr_f in cleanup.stamp desc-fail.stamp; do')
    seg_end = src.index('echo running > "${TMP_PATH}/service.state"', seg_start)
    seg_end = src.index('\n', seg_end) + 1
    segment = src[seg_start:seg_end]
    check('抽取到 start 保留段', '.keep.${sr_f}' in segment and 'rm -rf' in segment,
          segment[:200])
    (SANDBOX / 'tmp').joinpath('cleanup.stamp').write_text(
        'cleanup_at=1790000000 cleanup_count=3 cleanup_names=a,b cleanup_full=a,b\n', encoding='utf-8')
    (SANDBOX / 'tmp').joinpath('desc-fail.stamp').write_text('1790000123\n', encoding='utf-8')
    (SANDBOX / 'tmp').joinpath('install.warn').write_text('conf-restored x\n', encoding='utf-8')
    (SANDBOX / 'tmp').joinpath('diag.view').write_text('state=running\n', encoding='utf-8')
    (SANDBOX / 'tmp').joinpath('.hidden-left').write_text('h\n', encoding='utf-8')
    driver = SANDBOX / 'driver.sh'
    driver.write_text('TMP_PATH=' + str(SANDBOX) + '/tmp\n' + segment, encoding='utf-8')
    res = subprocess.run([shell(), str(driver)], capture_output=True, text=True, timeout=60)
    check('保留段退出 0', res.returncode == 0, res.stderr[-200:])
    cl = SANDBOX / 'tmp' / 'cleanup.stamp'
    df = SANDBOX / 'tmp' / 'desc-fail.stamp'
    check('cleanup.stamp 跨 start 保留且内容不变',
          cl.exists() and 'cleanup_full=a,b' in cl.read_text(encoding='utf-8'),
          'cleanup.stamp 丢失或被改写')
    check('desc-fail.stamp 跨 start 保留', df.exists()
          and df.read_text(encoding='utf-8').strip() == '1790000123', 'desc-fail.stamp 丢失')
    check('install.warn 仍被清掉', not (SANDBOX / 'tmp' / 'install.warn').exists(), '残留未清')
    check('diag.view 仍被清掉', not (SANDBOX / 'tmp' / 'diag.view').exists(), '残留未清')
    check('无 .keep.* 残留',
          not any(p.name.startswith('.keep.') for p in (SANDBOX / 'tmp').iterdir()), '.keep 残留')
    check('service.state 写成 running',
          (SANDBOX / 'tmp' / 'service.state').read_text(encoding='utf-8').strip() == 'running',
          'service.state 缺少')
except Exception as exc:  # noqa: BLE001
    check('动态段无异常', False, repr(exc))

if fails:
    print('[x] tmp 保留回归失败:')
    for line in fails:
        print('    -', line)
    sys.exit(1)
print('[√] tmp 保留回归通过: service.sh start 清 tmp 时保留 cleanup.stamp 与 desc-fail.stamp')
