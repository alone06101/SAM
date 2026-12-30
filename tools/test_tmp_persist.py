#!/usr/bin/env python3
"""service.sh start 的 tmp 保留回归: TMP_KEEP_LIST 名单里的文件跨重启存活

覆盖:
  1. 静态: setting.sh 定义 TMP_KEEP_LIST；service.sh 用 ${TMP_KEEP_LIST:-} 并在为空时
     回落内置默认(cleanup.stamp desc-fail.stamp install.warn)；mv .keep. → rm -rf → mv 回
  2. 动态: 抽取该段到沙盒执行，三种名单各跑一遍:
     - 不设变量 → 回落默认三项，cleanup.stamp/desc-fail.stamp/install.warn 保留，其余被清
     - TMP_KEEP_LIST="cleanup.stamp" → 只留 cleanup.stamp，desc-fail.stamp 与 install.warn 被清
     - TMP_KEEP_LIST="" → 回落默认
     - 三次都无 .keep.* 残留、service.state=running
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
setting_src = (REPO / 'scripts' / 'setting.sh').read_text(encoding='utf-8')

check('setting.sh 定义 TMP_KEEP_LIST 含三项',
      'TMP_KEEP_LIST="cleanup.stamp desc-fail.stamp install.warn"' in setting_src)
check('service.sh 读 TMP_KEEP_LIST 并带默认回落',
      'sr_keep="${TMP_KEEP_LIST:-}"' in src
      and 'sr_keep="cleanup.stamp desc-fail.stamp install.warn"' in src
      and 'for sr_f in ${sr_keep}; do' in src)
check('mv 成 .keep. 与 mv 回都用名单循环',
      'mv "${TMP_PATH}/${sr_f}" "${TMP_PATH}/.keep.${sr_f}"' in src
      and 'mv "${TMP_PATH}/.keep.${sr_f}" "${TMP_PATH}/${sr_f}"' in src)
check('mv 回写在 rm -rf 之后',
      src.index('mv "${TMP_PATH}/${sr_f}" "${TMP_PATH}/.keep.${sr_f}"')
      < src.index('rm -rf ${TMP_PATH}/*')
      < src.index('mv "${TMP_PATH}/.keep.${sr_f}" "${TMP_PATH}/${sr_f}"'))
check('service.sh 仍有 rm -rf ${TMP_PATH}/*', 'rm -rf ${TMP_PATH}/*' in src)

SEG_START = '        # 跨重启保留清单'
SEG_END = 'echo running > "${TMP_PATH}/service.state"'

try:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    (SANDBOX / 'tmp').mkdir(parents=True, exist_ok=True)
    seg_start = src.index(SEG_START)
    seg_end = src.index(SEG_END, seg_start)
    seg_end = src.index('\n', seg_end) + 1
    segment = src[seg_start:seg_end]
    check('抽取到 start 保留段', '.keep.${sr_f}' in segment and 'rm -rf' in segment
          and 'sr_keep=' in segment, segment[:200])

    def run_case(keep_var, label):
        tmp = SANDBOX / 'tmp'
        for p in list(tmp.iterdir()):
            if p.is_file():
                p.unlink()
        (tmp / 'cleanup.stamp').write_text(
            'cleanup_at=1790000000 cleanup_count=3 cleanup_names=a,b cleanup_full=a,b cleanup_boot=140\n',
            encoding='utf-8')
        (tmp / 'desc-fail.stamp').write_text('1790000123\n', encoding='utf-8')
        (tmp / 'install.warn').write_text('conf-restored x\n', encoding='utf-8')
        (tmp / 'diag.view').write_text('state=running\n', encoding='utf-8')
        (tmp / '.hidden-left').write_text('h\n', encoding='utf-8')
        driver = SANDBOX / f'driver_{label}.sh'
        pre = '' if keep_var is None else 'TMP_KEEP_LIST="%s"\n' % keep_var
        driver.write_text('TMP_PATH=' + str(SANDBOX) + '/tmp\n' + pre + segment, encoding='utf-8')
        res = subprocess.run([shell(), str(driver)], capture_output=True, text=True, timeout=60)
        check(f'{label} 退出 0', res.returncode == 0, res.stderr[-200:])
        return tmp

    # 场景 1: 不设变量 → 回落默认三项
    tmp = run_case(None, '默认名单')
    check('默认 三项保留',
          (tmp / 'cleanup.stamp').exists() and (tmp / 'desc-fail.stamp').exists()
          and (tmp / 'install.warn').exists(),
          str([n for n in ('cleanup.stamp', 'desc-fail.stamp', 'install.warn') if not (tmp / n).exists()]))
    check('默认 cleanup.stamp 内容不变',
          'cleanup_full=a,b' in (tmp / 'cleanup.stamp').read_text(encoding='utf-8'))
    check('默认 diag.view 被清', not (tmp / 'diag.view').exists(), '残留未清')
    check('默认 desc-fail 内容不变',
          (tmp / 'desc-fail.stamp').read_text(encoding='utf-8').strip() == '1790000123')
    check('默认 无 .keep.* 残留',
          not any(p.name.startswith('.keep.') for p in tmp.iterdir()), '.keep 残留')
    check('默认 service.state=running',
          (tmp / 'service.state').read_text(encoding='utf-8').strip() == 'running')

    # 场景 2: 自定义短名单只有 cleanup.stamp → 另两项被清
    tmp = run_case('cleanup.stamp', '短名单')
    check('短名单 只留 cleanup.stamp',
          (tmp / 'cleanup.stamp').exists() and not (tmp / 'desc-fail.stamp').exists()
          and not (tmp / 'install.warn').exists(),
          '短名单外的文件被误留')
    check('短名单 无 .keep.* 残留', not any(p.name.startswith('.keep.') for p in tmp.iterdir()))

    # 场景 3: 变量为空 → 回落默认三项
    tmp = run_case('', '空变量')
    check('空变量 回落默认三项保留',
          (tmp / 'cleanup.stamp').exists() and (tmp / 'desc-fail.stamp').exists()
          and (tmp / 'install.warn').exists(),
          '空变量未回落默认')
    check('空变量 service.state=running',
          (tmp / 'service.state').read_text(encoding='utf-8').strip() == 'running')
except Exception as exc:  # noqa: BLE001
    check('动态段无异常', False, repr(exc))

if fails:
    print('[x] tmp 保留回归失败:')
    for line in fails:
        print('    -', line)
    sys.exit(1)
print('[√] tmp 保留回归通过: TMP_KEEP_LIST 默认三项 / 自定义短名单 / 空变量回落 / 无 .keep 残留')
