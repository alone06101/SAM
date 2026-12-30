#!/usr/bin/env python3
"""配置键五处一致性静态测试

新增配置键必须同步五处，否则会出现「WebUI 能改但服务读不到」或「升级后键丢失」。
五处分别是：
  1. setting.conf 真身
  2. scripts/setting.sh 的 setting_default 默认值
  3. scripts/webui.sh 的 BOOL/PORT/NUMBER/TEXT/ARRAY 分类列表
  4. customize.sh 的 update_setting 升级迁移列表
  5. webroot/js/main.js 的 SETTING_KEYS 镜像

只做静态解析(不需要设备路径，也不启动服务)，断言五处键集合完全一致、无重复键。

用法:
    python3 tools/test_setting_keys.py
"""
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}'.strip())


def read(path):
    return path.read_text(encoding='utf-8')


def extract_function(text, name):
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(f'{name}(){{')), None)
    if start is None:
        raise SystemExit(f'找不到函数 {name}(){{')
    end = next((i for i in range(start + 1, len(lines)) if lines[i] == '}'), None)
    if end is None:
        raise SystemExit(f'{name} 函数体没有闭合的 }}')
    return '\n'.join(lines[start:end + 1])


def setting_conf_keys():
    return re.findall(r'^([A-Z][A-Z0-9_]*)=', read(REPO / 'setting.conf'), re.MULTILINE)


def setting_default_keys():
    body = extract_function(read(REPO / 'scripts' / 'setting.sh'), 'setting_default')
    return re.findall(r'^\s+([A-Z][A-Z0-9_]*)=', body, re.MULTILINE)


def webui_keys():
    text = read(REPO / 'scripts' / 'webui.sh')
    keys = []
    for name in ('BOOL_KEYS', 'PORT_KEYS', 'NUMBER_KEYS', 'TEXT_KEYS', 'ARRAY_KEYS'):
        match = re.search(rf'^{name}="([^"]*)"', text, re.MULTILINE)
        if not match:
            fails.append(f'webui.sh 缺少 {name} 列表')
            continue
        keys.extend(match.group(1).split())
    return keys


def customize_keys():
    text = read(REPO / 'customize.sh')
    body = text.split('update_setting(){')[-1].split('\n}')[0]
    return re.findall(r'modify_setting\s+"\$\{old_content\}"\s+"\$\{out_content\}"\s+"([A-Z][A-Z0-9_]*)"', body)


def main_js_keys():
    text = read(REPO / 'webroot' / 'js' / 'main.js')
    match = re.search(r'export const SETTING_KEYS = \[(.*?)\];', text, re.DOTALL)
    if not match:
        return []
    return re.findall(r'"([A-Z][A-Z0-9_]*)"', match.group(1))


def main():
    groups = {
        'setting.conf': setting_conf_keys(),
        'scripts/setting.sh setting_default': setting_default_keys(),
        'scripts/webui.sh 分类列表': webui_keys(),
        'customize.sh update_setting': customize_keys(),
        'webroot/js/main.js SETTING_KEYS': main_js_keys(),
    }

    for name, keys in groups.items():
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        check(f'{name} 无重复键', not dupes, str(dupes))

    base_name = 'setting.conf'
    base = set(groups[base_name])
    check('setting.conf 键数量为 28', len(base) == 28, f'实际 {len(base)}')

    for name, keys in groups.items():
        key_set = set(keys)
        missing = sorted(base - key_set)
        extra = sorted(key_set - base)
        check(f'{name} 与 setting.conf 键集合一致', not missing and not extra,
              f'缺少 {missing} 多余 {extra}')

    if fails:
        print('[x] 配置键五处一致性失败:')
        for item in fails:
            print('    -', item)
        return 1
    print(f'[√] 配置键五处一致性通过: {len(base)} 键 × 5 处(setting.conf / setting.sh / webui.sh / customize.sh / main.js)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
