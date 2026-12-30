#!/usr/bin/env python3
"""版本号一致性校验(CI 门禁)

发版要同时改: module.prop(version/versionCode)、update.json、update_smart.json
(version/versionCode/zipUrl)、changelog(版本节)。漏一处就会出故障——版号没跟上
则设备 OTA 认为无需升级，zipUrl 没跟上则下载 404。本仓是双产物(普通 + Smart),
两条 zipUrl 都受检。

校验项:
  1. module.prop 的 version      == update.json 的 version == update_smart.json 的 version
  2. module.prop 的 versionCode  == update.json / update_smart.json 的 versionCode
  3. update.json 的 zipUrl 资产名 == SAM_<version>_release.zip
  4. update_smart.json 的 zipUrl 资产名 == SAM_Smart_<version>_release.zip
  5. module.prop 的 updateJson 指向 alone06101/SAM 的 main/update.json
  6. changelog 存在该版本的节(version 20260907 对应 "# 2026.09.07")
  7. changelog 第一个版本节就是当前版本(防止旧节残留)
  8. README 声明的默认密码 == smartdns.conf 的 smartdns-ui.password
  9. desc.sh / customize.sh 的凭据文案 == smartdns.conf 的 user/password
 10. module.prop 的 description 不能是占位值「模块未启动」

用法:
    python tools/check_version_sync.py        # 校验并在失败时 exit 1
    python tools/check_version_sync.py -v     # 打印每一项的检查过程
"""

import argparse
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent


def read_module_prop(path):
    props = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        key, sep, value = line.partition('=')
        if sep:
            props[key.strip()] = value.strip()
    return props


def changelog_header(version):
    """把 20260907 转成 changelog 版本节形态 "# 2026.09.07"

    本仓 changelog 的版本节是一级标题(# 2026.09.07)；也接受二级标题。
    不支持解析的版本号返回 None(由调用方报错，不猜格式)
    """
    m = re.match(r'^(\d{4})(\d{2})(\d{2})(?:\.(\d+))?$', version)
    if not m:
        return None
    year, month, day, serial = m.groups()
    suffix = f'.{serial}' if serial else ''
    return f'{year}.{month}.{day}{suffix}'


def first_backticked(text, keyword):
    match = re.search(keyword + r'[^`\n]*`([^`]+)`', text)
    return match.group(1) if match else ''


def credential_pairs(text, pattern):
    return sorted(set(re.findall(pattern, text)))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('-v', '--verbose', action='store_true')
    args = parser.parse_args()

    failures = []
    checks = 0

    def check(name, actual, expected, actual_label='实际', expected_label='期望'):
        nonlocal checks
        checks += 1
        if actual == expected:
            if args.verbose:
                print(f'  OK    {name}: {actual}')
            return
        failures.append(f'{name}\n        {expected_label}: {expected!r}\n        {actual_label}: {actual!r}')

    prop_path = REPO / 'module.prop'
    update_path = REPO / 'update.json'
    smart_path = REPO / 'update_smart.json'
    changelog_path = REPO / 'changelog.md'

    for path in (prop_path, update_path, smart_path, changelog_path):
        if not path.is_file():
            print(f'[x] 缺少文件: {path.name}')
            return 1

    props = read_module_prop(prop_path)
    try:
        update = json.loads(update_path.read_text(encoding='utf-8'))
        smart = json.loads(smart_path.read_text(encoding='utf-8'))
    except json.JSONDecodeError as exc:
        print(f'[x] update json 不是合法 JSON: {exc}')
        return 1

    prop_version = props.get('version', '')
    prop_code = props.get('versionCode', '')
    update_version = str(update.get('version', ''))
    update_code = str(update.get('versionCode', ''))
    smart_version = str(smart.get('version', ''))
    smart_code = str(smart.get('versionCode', ''))

    check('module.prop 与 update.json 版本一致', prop_version, update_version,
          actual_label='module.prop', expected_label='update.json')
    check('module.prop 与 update_smart.json 版本一致', prop_version, smart_version,
          actual_label='module.prop', expected_label='update_smart.json')
    check('module.prop 与 update.json versionCode 一致', prop_code, update_code,
          actual_label='module.prop', expected_label='update.json')
    check('module.prop 与 update_smart.json versionCode 一致', prop_code, smart_code,
          actual_label='module.prop', expected_label='update_smart.json')

    if not prop_code.isdigit():
        failures.append(f'versionCode 必须是数字\n        实际: {prop_code!r}')

    check('update.json zipUrl 指向本版本的资产',
          str(update.get('zipUrl', '')).rsplit('/', 1)[-1],
          f'SAM_{prop_version}_release.zip')
    check('update_smart.json zipUrl 指向本版本的 Smart 资产',
          str(smart.get('zipUrl', '')).rsplit('/', 1)[-1],
          f'SAM_Smart_{prop_version}_release.zip')

    update_json_url = props.get('updateJson', '')
    check('module.prop updateJson 指向本仓库', update_json_url,
          'https://raw.githubusercontent.com/alone06101/SAM/main/update.json')

    expected_version = changelog_header(prop_version)
    if expected_version is None:
        failures.append(f'版本号无法解析为 YYYYMMDD[.N]: {prop_version!r}')
    else:
        changelog_text = changelog_path.read_text(encoding='utf-8')
        lines = [line.strip() for line in changelog_text.splitlines()]
        sections = [line.lstrip('#').strip() for line in lines
                    if re.match(r'^#{1,2}\s+\d{4}\.\d{2}\.\d{2}', line)]
        check(f'changelog 存在版本节 {expected_version}', expected_version in sections, True)
        check('changelog 首个版本节就是当前版本',
              sections[0] if sections else '', expected_version)

    smartdns_conf = REPO / 'etc' / 'SmartDNS' / 'smartdns.conf'
    conf_text = smartdns_conf.read_text(encoding='utf-8') if smartdns_conf.is_file() else ''
    conf_match = re.search(r'^smartdns-ui\.password\s+(\S+)', conf_text, re.MULTILINE)
    conf_password = conf_match.group(1) if conf_match else ''
    if not conf_password:
        failures.append('无法从 etc/SmartDNS/smartdns.conf 读取 smartdns-ui.password')
    conf_user_match = re.search(r'^smartdns-ui\.user\s+(\S+)', conf_text, re.MULTILINE)
    conf_user = conf_user_match.group(1) if conf_user_match else ''
    if not conf_user:
        failures.append('无法从 etc/SmartDNS/smartdns.conf 读取 smartdns-ui.user')

    readme_path = REPO / 'README.md'
    readme_password = first_backticked(readme_path.read_text(encoding='utf-8'), '默认密码') \
        if readme_path.is_file() else ''
    check('README 默认密码与 SmartDNS 配置一致', readme_password, conf_password,
          actual_label='README', expected_label='smartdns.conf')

    expected_pairs = [(conf_user, conf_password)]
    desc_text = (REPO / 'scripts' / 'update' / 'desc.sh').read_text(encoding='utf-8') \
        if (REPO / 'scripts' / 'update' / 'desc.sh').is_file() else ''
    desc_pairs = credential_pairs(desc_text, r'默认账号和密码都是\s*([^\s"]+)')
    desc_found = sorted(set(re.findall(r'默认账号和密码都是\s*([^\s"`]+)', desc_text)))
    check('desc.sh 面板凭据与 SmartDNS 配置一致',
          [(conf_user, p) for p in desc_found], expected_pairs,
          actual_label='desc.sh', expected_label='smartdns.conf')

    customize_text = (REPO / 'customize.sh').read_text(encoding='utf-8') \
        if (REPO / 'customize.sh').is_file() else ''
    customize_pairs = credential_pairs(
        customize_text, r'账号:\s*([^\s|]+)\s*\|\s*密码:\s*([^\s)]+)')
    check('customize.sh 安装提示凭据与 SmartDNS 配置一致', customize_pairs, expected_pairs,
          actual_label='customize.sh', expected_label='smartdns.conf')

    expected_changelog_url = 'https://raw.githubusercontent.com/alone06101/SAM/main/changelog.md'
    for json_name, json_data in (('update.json', update), ('update_smart.json', smart)):
        check(f'{json_name} 的 changelog 链接指向本仓 changelog.md',
              json_data.get('changelog'), expected_changelog_url,
              actual_label=json_name, expected_label='changelog URL')
    if changelog_path.is_file():
        changelog_text = changelog_path.read_text(encoding='utf-8')
        check('本地 changelog.md 含当前版本节(changelog 链接的目标必须有内容)',
              changelog_header(prop_version) in changelog_text, True,
              actual_label='changelog.md', expected_label='当前版本节存在')

    description = props.get('description', '').strip()
    if description == '模块未启动':
        failures.append('module.prop 的 description 仍是占位值「模块未启动」，发版前请写成正式文案')

    if failures:
        print(f'[x] 版本/文档一致性检查失败（检查 {checks} 项）:')
        for item in failures:
            print(f'    - {item}')
        return 1

    print(f'[√] 版本/文档一致性通过: {prop_version} / {prop_code}（检查 {checks} 项）')
    return 0


if __name__ == '__main__':
    sys.exit(main())
