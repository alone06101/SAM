#!/usr/bin/env python3
"""打包器门禁: LF/去BOM/0755/回读/必需文件/Smart 变体"""
import importlib.util
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location('pack_module', REPO / 'tools' / 'pack_module.py')
pm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pm)

fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


check('去 BOM 且 CRLF/CR 转 LF',
      pm.normalize_bytes(b'\xef\xbb\xbfa\r\nb\rc\n') == b'a\nb\nc\n')
check('0755: 脚本', pm.file_mode('scripts/watchdog.sh') == 0o755)
check('0755: bin', pm.file_mode('bin/mihomo') == 0o755)
check('0755: update-binary', pm.file_mode('META-INF/com/google/android/update-binary') == 0o755)
check('0755: smartdns', pm.file_mode('etc/SmartDNS/smartdns') == 0o755)
check('0755: smartdns_ui.so', pm.file_mode('etc/SmartDNS/smartdns_ui.so') == 0o755)
check('0644: 配置', pm.file_mode('setting.conf') == 0o644)
check('0644: webroot', pm.file_mode('webroot/index.html') == 0o644)
check('文本: .sh', pm.is_text_file('scripts/base.sh'))
check('文本: initrc/sam.rc', pm.is_text_file('initrc/sam.rc'))
check('非文本: 二进制', not pm.is_text_file('bin/AdGuardHome'))
check('非文本: vendor wwwroot', not pm.is_text_file('etc/SmartDNS/wwwroot/index.html'))
check('非文本: mihomo webui', not pm.is_text_file('etc/mihomo/webui/x.js'))
check('SMART_ONLY 仅 Model.bin', pm.SMART_ONLY == {'etc/mihomo/Model.bin'})

files = pm.collect_files(str(REPO))
check('不打包 tools/', not any(f.startswith('tools/') for f in files))
check('不打包 .github/', not any(f.startswith('.github/') for f in files))
check('不打包 .git/', not any(f.startswith('.git/') for f in files))
check('包含 module.prop', 'module.prop' in files)
check('包含 etc/mihomo/base.yaml', 'etc/mihomo/base.yaml' in files)

source = (REPO / 'tools' / 'pack_module.py').read_text(encoding='utf-8')
for required in ('scripts/watchdog.sh', 'scripts/supervisor.sh', 'initrc/sam.rc',
                 'etc/AdGuardHome/AdGuardHome.yaml', 'etc/SmartDNS/smartdns',
                 'bin/AdGuardHome', 'bin/mihomo'):
    check(f'必需文件清单含 {required}', f'"{required}"' in source)
check('支持 --smart', '--smart' in source)
check('支持 --check', '--check' in source)
check('支持 --no-write', '--no-write' in source)
check('默认输出 SAM.zip', 'SAM.zip' in source)
check('默认输出目录 dist', '"dist"' in source)
check('smart 默认输出 dist/SAM_Smart.zip', 'SAM_Smart.zip' in source)

if fails:
    print('[x] pack 门禁失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] pack 门禁通过: 规范化/权限/必需清单/Smart 变体')
