#!/usr/bin/env python3
"""WebUI 监控页回归: watchdog/supervisor 卡片 + monitorDesc + 自动按钮 + webui.sh 分支"""
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
html = (REPO / 'webroot' / 'index.html').read_text(encoding='utf-8')
js = (REPO / 'webroot' / 'js' / 'main.js').read_text(encoding='utf-8')
webui = (REPO / 'scripts' / 'webui.sh').read_text(encoding='utf-8')
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


for prefix in ('watchdog', 'supervisor'):
    for suffix in ('pid', 'status', 'action'):
        node_id = f'{prefix}-monitor-{suffix}'
        check(f'index.html 含 {node_id}', f'id="{node_id}"' in html)
check('index.html 守护卡片标题', '<h4>守护</h4>' in html)
check('index.html 监督卡片标题', '<h4>监督</h4>' in html)
check('卡片按钮 disable 样式', 'action-btn toggle-btn disable' in html)

check('main.js monitorDesc', 'function monitorDesc(value)' in js)
check('monitorDesc watchdog 5 秒说明', '每 5 秒自检' in js)
check('monitorDesc supervisor 30 秒说明', '每 30 秒确认守护循环存活' in js)
check('monitorDesc module/wifi/host 说明', all(k in js for k in ('监听模块开关', '监听已连接WIFI', '监听 hosts 文件')))
check('updateMonitorStatus 使用 monitorDesc', 'monitorDesc(value)' in js)
check('守护按钮显示 自动', 'monitor_action.textContent = "自动"' in js)
check('守护按钮强制 disable', 'monitor_action.classList.add(\'disable\')' in js)
check('updateServiceStatus 刷新 watchdog', 'updateMonitorStatus("watchdog"' in js)
check('updateServiceStatus 刷新 supervisor', 'updateMonitorStatus("supervisor"' in js)
check('守护/监督按钮点击提示', '无需手动开关' in js)

check('main.js 完整名单按钮文案带项数', '复制完整名单（共 ' in js and 'cleanup_count || "0"' in js)
check('main.js 上次清理行尾省略项数提示', ' · 省略 ' in js and 'cleanup_names_truncated === "1"' in js)
check('main.js 上一次清理相对时间与 boot 对照',
      'cleanup_prev_age' in js and 'cleanup_prev_boot' in js
      and '（与当前一致）' in js and '（与当前不一致）' in js)
check('index.html 清理摘要按钮', 'id="diag-cleanup-copy-summary"' in html
      and '复制清理摘要' in html)
check('main.js 摘要按钮绑定与摘要行字段',
      'cleanCopySum.onclick' in js and '清理摘要: at=' in js
      and 'prev_at=' in js and 'prev_count=' in js and 'prev_boot=' in js
      and '清理摘要已复制' in js)
check('main.js 无清理戳时隐藏摘要按钮', 'if (cleanCopySum) cleanCopySum.hidden = true;' in js)
check('main.js 明细显示上次清单', ' · 上次清单: ' in js and 'cleanup_prev_names' in js)
check('index.html 复制上次清理按钮', 'id="diag-cleanup-copy-prev"' in html
      and '复制上次清理' in html)
check('main.js 复制上次清理绑定与字段',
      'cleanCopyPrev.onclick' in js and '"上次清理: at="' in js
      and '" names="' in js and '上次清单已复制' in js
      and 'cleanCopyPrev.hidden = !hasPrev' in js)
check('main.js 无清理戳时隐藏上次清理按钮',
      'if (cleanCopyPrev) cleanCopyPrev.hidden = true;' in js)
check('main.js 明细上次清单截断且 prev_full 时追加完整项数',
      ' · 完整 ' in js and 'cleanup_prev_full.split(",").length' in js)
check('main.js 上次完整名单按钮与文案',
      'cleanup_prev_full' in js and '复制上次完整名单（共 ' in js
      and '上次完整名单已复制' in js and 'prevTrunc' in js)
check('main.js 摘要行含 prev_names 与 prev_truncated',
      '" prev_names="' in js and '" prev_truncated="' in js
      and 'cleanup_prev_names_truncated || "0"' in js)
check('main.js 上次清单截断显示 (+N 项)',
      'cleanup_prev_names_truncated === "1"' in js and '… (+' in js
      and 'cleanup_prev_hidden' in js)

check('webui.sh pid 分支 watchdog', 'pgrep -f "${SCRIPTS_PATH}/watchdog.sh"' in webui)
check('webui.sh pid 分支 supervisor', 'pgrep -f "${SCRIPTS_PATH}/supervisor.sh"' in webui)
check('webui.sh start watchdog 分支', 'watchdog" ] && [ -z "${pid}" ]' in webui)
check('webui.sh start supervisor 分支', 'supervisor" ] && [ -z "${pid}" ]' in webui)
check('webui.sh 支持 monitor 命令', 'monitor)' in webui)

if fails:
    print('[x] WebUI 监控页回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] WebUI 监控页回归通过: 卡片节点/描述/自动按钮/webui.sh 分支')
