#!/usr/bin/env python3
"""版本号三处对齐门禁: module.prop / update.json / update_smart.json / changelog"""
import importlib.util
import json
import pathlib
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent

spec = importlib.util.spec_from_file_location('check_version_sync', REPO / 'tools' / 'check_version_sync.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


check('changelog_header 20260907', mod.changelog_header('20260907') == '2026.09.07')
check('changelog_header 20260907.1', mod.changelog_header('20260907.1') == '2026.09.07.1')
check('changelog_header 非法返回 None', mod.changelog_header('v1') is None)

props = mod.read_module_prop(REPO / 'module.prop')
update = json.loads((REPO / 'update.json').read_text(encoding='utf-8'))
smart = json.loads((REPO / 'update_smart.json').read_text(encoding='utf-8'))

check('module.prop version 与 update.json 同步',
      props.get('version') == str(update.get('version')))
check('module.prop version 与 update_smart.json 同步',
      props.get('version') == str(smart.get('version')))
check('versionCode 三处同步',
      props.get('versionCode') == str(update.get('versionCode')) == str(smart.get('versionCode')))
check('update.json 资产名', str(update.get('zipUrl', '')).endswith(f"SAM_{props.get('version')}_release.zip"))
check('update_smart.json 资产名',
      str(smart.get('zipUrl', '')).endswith(f"SAM_Smart_{props.get('version')}_release.zip"))
check('updateJson 指向本仓库', props.get('updateJson') ==
      'https://raw.githubusercontent.com/alone06101/SAM/main/update.json')
check('description 非占位', props.get('description', '').strip() != '模块未启动')
check('description 非空', bool(props.get('description', '').strip()))

changelog = (REPO / 'changelog.md').read_text(encoding='utf-8')
expected_header = mod.changelog_header(str(props.get('version', '')))
check('changelog 首节为当前版本',
      expected_header is not None and
      any(line.strip().lstrip('#').strip() == expected_header for line in changelog.splitlines()[:5]))

result = subprocess.run([sys.executable, str(REPO / 'tools' / 'check_version_sync.py')],
                        capture_output=True, text=True)
check('check_version_sync.py 退出 0', result.returncode == 0, result.stdout + result.stderr)

if fails:
    print('[x] 版本同步门禁失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 版本同步门禁通过: 三处版本/资产名/changelog/凭据')
