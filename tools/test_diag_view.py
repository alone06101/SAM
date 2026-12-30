#!/usr/bin/env python3
"""WebUI 监控页诊断结论回归(diagnose.sh --view / webui.sh diagview / 监控页诊断区)

覆盖:
  1. 静态: diagnose.sh 具备 --view 轻量模式与 diag_view()，输出 key=value 键集
  2. 静态: webui.sh 有 diagview 转发分支(转发 diagnose.sh --view)
  3. 静态: 监控页有 switch-state / diag-conclusion / diag-v6 / 刷新+采样按钮
  4. 静态: main.js 有 updateDiagView()，调用 webui.sh diagview，且初始化时刷新
  5. 动态: 沙盒执行 diagnose.sh --view 输出 12 个键，conclusion 非空
  6. 动态: diagnose.sh --view 3 走 watch 分支，watch_sec=3 且 v6_delta 为数字
  7. 动态: 关闭 MIHOMO_ENABLE 后该服务算 services_disabled 而非 services_down
"""
import pathlib
import re
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
SANDBOX = pathlib.Path('/data/adb/modules/SAM')
fails = []

KEYS = ('state', 'services_down', 'services_disabled', 'watchdog_dead', 'heartbeat_age',
        'boot_state', 'start_fail', 'wifi_stops', 'peer_alive', 'v6_block',
        'v6_delta', 'watch_sec', 'conclusion')


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}'.strip())


def shell():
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


def parse(text):
    result = {}
    for line in text.splitlines():
        sep = line.find('=')
        if sep > 0:
            result[line[:sep].strip()] = line[sep + 1:].strip()
    return result


diag_src = (REPO / 'scripts' / 'diagnose.sh').read_text(encoding='utf-8')
webui_src = (REPO / 'scripts' / 'webui.sh').read_text(encoding='utf-8')
html_src = (REPO / 'webroot' / 'index.html').read_text(encoding='utf-8')
js_src = (REPO / 'webroot' / 'js' / 'main.js').read_text(encoding='utf-8')

# --- 静态断言 ---
check('diagnose.sh 解析 --view', 'VIEW_MODE=1' in diag_src)
check('diagnose.sh 定义 diag_view', 'diag_view(){' in diag_src)
for key in KEYS:
    check(f'diagnose.sh 输出键 {key}', f'echo "{key}=' in diag_src)
check('diagnose.sh view 分支在门禁之后', diag_src.find('VIEW_MODE}" -eq 1') > diag_src.find('"$(id -u)" != "0"'))
check('webui.sh 有 diagview 分支', 'diagview)' in webui_src)
check('webui.sh diagview 转发 --view', 'diagnose.sh" --view' in webui_src)
check('webui.sh 用法含 diagview', 'diagview(监控页诊断结论)' in webui_src)
check('监控页有 switch-state', 'id="switch-state"' in html_src)
check('监控页有 diag-conclusion', 'id="diag-conclusion"' in html_src)
check('监控页有 diag-v6', 'id="diag-v6"' in html_src)
check('监控页有刷新按钮', 'id="diag-view-action"' in html_src)
check('监控页有采样按钮', 'id="diag-watch-action"' in html_src)
check('main.js 定义 updateDiagView', 'function updateDiagView(' in js_src)
check('main.js 调用 webui.sh diagview', 'webui.sh diagview' in js_src)
check('main.js 初始化调用 updateDiagView', 'updateDiagView();' in js_src)
check('main.js 初始化调用 updateSwitchState', 'updateSwitchState();' in js_src)
check('main.js 采样按钮传 15 秒', 'updateDiagView(15)' in js_src)

# --- 动态断言 ---
try:
    prepare()
    res = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                         capture_output=True, text=True, timeout=120)
    check('--view 退出 0', res.returncode == 0, res.stderr[-300:])
    kv = parse(res.stdout)
    for key in KEYS:
        check(f'--view 输出 {key}', key in kv, res.stdout[-300:])
    check('--view 不打印全量报告', 'SAM 诊断报告' not in res.stdout)
    check('--view conclusion 非空', bool(kv.get('conclusion')), res.stdout[-300:])
    check('--view state 有值', bool(kv.get('state')), res.stdout[-300:])
    check('--view v6_block 是数字', (kv.get('v6_block') or '').isdigit(), res.stdout[-300:])
    check('--view watch_sec 默认 0', kv.get('watch_sec') == '0', res.stdout[-300:])

    res2 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view', '3'],
                          capture_output=True, text=True, timeout=180)
    kv2 = parse(res2.stdout)
    check('--view 3 退出 0', res2.returncode == 0, res2.stderr[-300:])
    check('--view 3 记录 watch_sec=3', kv2.get('watch_sec') == '3', res2.stdout[-300:])
    check('--view 3 v6_delta 是数字', (kv2.get('v6_delta') or '').lstrip('-').isdigit(), res2.stdout[-300:])
    check('--view 3 结果含 conclusion', bool(kv2.get('conclusion')), res2.stdout[-300:])

    # 未启用的服务不计入 services_down，单列 services_disabled
    conf = SANDBOX / 'setting.conf'
    conf.write_text(conf.read_text(encoding='utf-8').replace('MIHOMO_ENABLE=true', 'MIHOMO_ENABLE=false'),
                    encoding='utf-8')
    res3 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                          capture_output=True, text=True, timeout=120)
    kv3 = parse(res3.stdout)
    check('禁用服务时 services_disabled=1', kv3.get('services_disabled') == '1', res3.stdout[-300:])
    down = int(kv3.get('services_down') or -1)
    dis = int(kv3.get('services_disabled') or -1)
    base_down = int(kv.get('services_down') or -1)
    base_dis = int(kv.get('services_disabled') or -1)
    # 宿主上 smartdns/AdGuardHome 可能本来就在跑，所以只比较"关闭后 down 不增、disabled 变 1"
    check('默认 services_disabled=0', base_dis == 0, f'dis={base_dis}')
    check('禁用后 disabled=1', dis == 1, f'dis={dis}')
    check('未启用服务不计入 down', down <= base_down, f'base_down={base_down} down={down}')
    check('down+disabled 不超过 3 个服务', base_down + base_dis <= 3 and down + dis <= 3,
          f'base={base_down}+{base_dis} now={down}+{dis}')
finally:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)

if fails:
    print('[x] 监控页诊断结论回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 监控页诊断结论回归通过: diagnose --view / webui.sh diagview / 监控页诊断区 / watch 增量')
