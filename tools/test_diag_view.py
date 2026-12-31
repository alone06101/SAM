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
  8. 动态: desc.sh 在 module.prop 写入 🩺守护 状态段
  9. 动态: --view 落盘 tmp/diag.view，webui.sh diagcached 返回同份缓存
 10. 动态: collect.sh last 空目录提示「暂无报告」，生成报告后给出 name/size/path
 11. 动态: collect.sh recent 3 输出 name|size|mtime 行
 12. 动态: desc.sh 守护缺失时只在 running 态写 SERVICE-EVENT(测试用 SAM_DESC_NO_SPAWN=1 不拉起)，并打 service.abnormal 标记
 13. 动态: collect.sh head <报告名> 输出摘要(默认40行)、拒绝非法名与不存在报告
 14. 动态: collect head <报告名> 40 key 只回关键行；desc 缺失时刷新 tmp/diag.view
 15. 动态: desc 缺失时 service.abnormal 带 down=<缺失服务>，--view 输出 abnormal 键
 16. 动态: abnormal 为 desc-watchdog-missing 时 --view 结论加「[最近有守护缺失]」前缀；守护存活时 desc 清掉该标记
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
SANDBOX = pathlib.Path('/data/adb/modules/SAM')
fails = []

KEYS = ('state', 'services_down', 'services_down_names', 'services_disabled', 'watchdog_dead',
        'heartbeat_age', 'boot_state', 'start_fail', 'wifi_stops', 'peer_alive', 'v6_block',
        'v6_delta', 'watch_sec', 'mihomo_sub', 'conclusion', 'abnormal',
        'cleanup_at', 'cleanup_count', 'cleanup_names', 'cleanup_raw',
        'cleanup_full', 'cleanup_boot', 'cleanup_boot_now', 'cleanup_prev_at',
        'cleanup_prev_count', 'cleanup_prev_age', 'cleanup_prev_boot', 'cleanup_prev_same_boot', 'cleanup_prev_names', 'cleanup_prev_full',
        'cleanup_prev_names_truncated', 'cleanup_prev_hidden',
        'cleanup_same_boot', 'cleanup_names_truncated', 'cleanup_hidden',
        'cleanup_age', 'desc_fail_at', 'desc_fail_age', 'view_at')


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


def key_counts(text):
    counts = {}
    for line in text.splitlines():
        sep = line.find('=')
        if sep > 0:
            k = line[:sep].strip()
            counts[k] = counts.get(k, 0) + 1
    return counts


diag_src = (REPO / 'scripts' / 'diagnose.sh').read_text(encoding='utf-8')
watchdog_src = (REPO / 'scripts' / 'watchdog.sh').read_text(encoding='utf-8')
webui_src = (REPO / 'scripts' / 'webui.sh').read_text(encoding='utf-8')
html_src = (REPO / 'webroot' / 'index.html').read_text(encoding='utf-8')
js_src = (REPO / 'webroot' / 'js' / 'main.js').read_text(encoding='utf-8')
css_src = (REPO / 'webroot' / 'css' / 'styles.css').read_text(encoding='utf-8')

# --- 静态断言 ---
check('diagnose.sh 解析 --view', 'VIEW_MODE=1' in diag_src)
check('diagnose.sh 定义 diag_view', 'diag_view(){' in diag_src)
for key in KEYS:
    check(f'diagnose.sh 输出键 {key}', f'{key}=' in diag_src)
check('diagnose.sh view 分支在门禁之后', diag_src.find('VIEW_MODE}" -eq 1') > diag_src.find('"$(id -u)" != "0"'))
check('webui.sh 有 diagview 分支', 'diagview)' in webui_src)
check('webui.sh diagview 转发 --view', 'diagnose.sh" --view' in webui_src)
check('webui.sh 用法含 diagview', 'diagview(监控页诊断结论)' in webui_src)
check('webui.sh 有 diagcached 分支', 'diagcached)' in webui_src)
check('webui.sh diagcached 读 tmp/diag.view', '${TMP_PATH}/diag.view' in webui_src)
check('diagnose.sh 落盘 tmp/diag.view 缓存', '> "${TMP_PATH}/diag.view"' in diag_src)
check('监控页有 switch-state', 'id="switch-state"' in html_src)
check('监控页有 diag-conclusion', 'id="diag-conclusion"' in html_src)
check('监控页有 diag-v6', 'id="diag-v6"' in html_src)
check('监控页有刷新按钮', 'id="diag-view-action"' in html_src)
check('监控页有采样按钮', 'id="diag-watch-action"' in html_src)
check('main.js 定义 updateDiagView', 'function updateDiagView(' in js_src)
check('main.js 调用 webui.sh diagview', 'webui.sh diagview' in js_src)
check('main.js 初始化调用 updateDiagView', 'updateDiagView();' in js_src)
check('main.js 先读缓存再实时刷新', 'updateDiagView(null, true)' in js_src)
check('main.js 走 webui.sh diagcached', 'webui.sh diagcached' in js_src)
check('main.js 缓存显示年龄', '[缓存 ' in js_src)
check('main.js 初始化调用 updateSwitchState', 'updateSwitchState();' in js_src)
check('main.js 采样按钮传 15 秒', 'updateDiagView(15)' in js_src)
check('监控页有取证按钮', 'id="diag-collect-action"' in html_src)
check('监控页有复制按钮', 'id="diag-copy-action"' in html_src)
check('监控页有取证结果行', 'id="diag-collect-result"' in html_src)
check('main.js 定义 collectDiagnose', 'function collectDiagnose(' in js_src)
check('main.js 调 collect share', 'webui.sh collect share' in js_src)
check('main.js 定义 copyDiagConclusion', 'function copyDiagConclusion(' in js_src)
check('main.js 走 clipboard', 'navigator.clipboard' in js_src)
check('main.js 有 execCommand 回退', 'execCommand("copy")' in js_src)
desc_src = (REPO / 'scripts' / 'update' / 'desc.sh').read_text(encoding='utf-8')
check('desc.sh 有守护段', '🩺守护: ' in desc_src)
check('desc.sh 按 watchdog 进程判定', 'pgrep -f "${SCRIPTS_PATH}/watchdog.sh"' in desc_src)
check('desc.sh 守护三态', '[存活·缺服务]' in desc_src and '[存活]' in desc_src and '[缺失]' in desc_src)
check('监控页有上次报告行', 'id="diag-collect-last"' in html_src)
check('main.js 定义 updateCollectLast', 'function updateCollectLast(' in js_src)
check('main.js 调 collect last', 'webui.sh collect last' in js_src)
check('main.js 初始化调用 updateCollectLast', 'updateCollectLast();' in js_src)
collect_src = (REPO / 'scripts' / 'collect.sh').read_text(encoding='utf-8')
service_src = (REPO / 'scripts' / 'service.sh').read_text(encoding='utf-8')
setting_src = (REPO / 'scripts' / 'setting.sh').read_text(encoding='utf-8')
check('collect.sh 有 last_report', 'last_report(){' in collect_src)
check('collect.sh 有 last 分支', '    last)' in collect_src)
check('collect.sh last 输出 name/size/mtime',
      'echo "name=' in collect_src and 'echo "size=' in collect_src and 'echo "mtime=' in collect_src)
check('collect.sh 有 report_head', 'report_head(){' in collect_src)
check('collect.sh 有 head 分支', '    head)' in collect_src)
check('collect.sh head 只允许报告名', 'SAM-report-*.txt)' in collect_src)
check('collect.sh head 拒绝非法名', '非法报告名: ' in collect_src)
check('collect.sh head 支持 key 过滤', 'filter_mode' in collect_src and '= "key"' in collect_src)
check('collect.sh head key 过滤正则', 'grep -E "结论:|SERVICE-EVENT|ERROR' in collect_src)
check('监控页有关键行勾选', 'id="diag-head-key"' in html_src)
check('样式含 report-filter', '.report-filter {' in css_src)
check('main.js 勾选联动', 'function bindReportFilter(' in js_src)
check('main.js key 过滤参数', '40 key' in js_src)
check('desc.sh 缺失时刷新诊断缓存', 'desc_diag_out=$(sh "${SCRIPTS_PATH}/diagnose.sh" --view 2>/dev/null)' in desc_src)
check('desc.sh 从 --view 输出提取 conclusion', "sed -n 's/^conclusion=//p'" in desc_src)
check('diagnose.sh 记录缺失服务名', 'v_down_names="${v_down_names} ${v_service}"' in diag_src)
check('diagnose.sh --view 传缺失名与 SUB_URL',
      '"${v_down_names}" "$(cfg SUB_URL)"' in diag_src)
check('diagnose.sh 结论区分 mihomo 未填订阅', '未填写订阅地址(SUB_URL 为空)' in diag_src and 'd_nosub' in diag_src)
check('diagnose.sh 报告段单列缺失服务与订阅',
      'kv "缺失服务"' in diag_src and 'kv "mihomo 订阅"' in diag_src)
check('diagnose.sh 定义 down_names_now', 'down_names_now(){' in diag_src)
check('diagnose.sh 全量报告写缺失服务与订阅',
      'kv "缺失服务(已启用未运行)"' in diag_src and 'full_down_names' in diag_src)
check('collect.sh 报告头写缺失服务与订阅',
      'echo "缺失服务: ${collect_down:-无}"' in collect_src and 'echo "mihomo 订阅: ' in collect_src)
check('collect.sh 报告头写 setting.conf 行数与状态',
      'setting.conf 行数: ${collect_conf_lines:-0}' in collect_src
      and 'setting.conf 状态: 有过坏文件(setting.conf.broken)' in collect_src)
check('webui.sh switches 输出 install_warn',
      'install.warn' in webui_src and 'install_warn=${inst_warn}' in webui_src)
check('订阅提示块含内联重启按钮', 'id="sub-restart-action"' in html_src)
check('main.js 绑定内联重启并显示回填提示',
      'sub-restart-action' in js_src and '上次安装配置曾被回填' in js_src and 'map.install_warn' in js_src)
check('监控页有 install.warn 明细块', 'id="diag-install-warn"' in html_src)
check('main.js 回填提示可点开明细', 'install-warn' in js_src and 'diag-install-warn' in js_src
      and 'iwBox.classList.toggle("show")' in js_src)
check('main.js source=default 红色告警', 'source=default' in js_src
      and '已回退默认配置，请重填订阅' in js_src and 'danger-text' in js_src)
check('main.js 解析 install.warn 成中文行', 'function parseInstallWarn' in js_src
      and '回填时间: ' in js_src and '原 ' in js_src and '行 → ' in js_src and 'sub-tip-raw' in js_src)
check('main.js 默认回退明细带去填订阅指引', '默认配置' in js_src and 'sub-tip-guide' in js_src
      and 'diag-sub-tip' in js_src)
check('样式含副文本与指引块', '.sub-tip-raw {' in css_src and '.sub-tip-guide {' in css_src)
check('样式含 danger-text', '.danger-text {' in css_src)
check('collect.sh 报告头把 install.warn 中文化并保留原文',
      'install.warn: 回填时间 ${iw_at} / 原有 ${iw_origin} 行 → 回填 ${iw_lines} 行 / 来源: ' in collect_src
      and 'echo "install.warn 原文: ${iw_line}"' in collect_src
      and 'echo "install.warn: 无"' in collect_src
      and 'default) iw_source="默认配置"' in collect_src
      and 'backup) iw_source="备份"' in collect_src
      and 'setting.conf.broken 前 5 行' in collect_src)
check('main.js 明细块带复制 SUB_URL 模板按钮',
      'install-warn-copy' in js_src and '复制 SUB_URL 模板' in js_src
      and 'function copyPlainText' in js_src and 'SUB_URL=("")' in js_src
      and 'copyPlainText(tpl)' in js_src)
check('watchdog.sh cleanup_stale_tmp 清理 30 天残留与 7 天备份戳',
      'cleanup_stale_tmp(){' in watchdog_src
      and 'for cs_f in install.warn service.abnormal diag.view cleanup.stamp desc-fail.stamp backup.stamp backup.retry.stamp; do' in watchdog_src
      and 'cs_path="${TMP_PATH}/${cs_f}"' in watchdog_src
      and 'stat -c %Y "${cs_path}"' in watchdog_src
      and '2592000' in watchdog_src and '604800' in watchdog_src
      and 'cs_label="7 天"' in watchdog_src and 'cs_label="30 天"' in watchdog_src
      and 'grep -q "desc-watchdog-missing"' in watchdog_src
      and '守护: 清理过期 ${cs_f}(超过 ${cs_label})' in watchdog_src
      and '守护: 清理 ${cs_n} 个过期 tmp 文件' in watchdog_src
      and '    cleanup_stale_tmp' in watchdog_src)
check('webui.sh switches 输出 install_warn_at / install_warn_source 独立键',
      'echo "install_warn_at=${inst_warn_at}"' in webui_src
      and 'echo "install_warn_source=${inst_warn_source}"' in webui_src
      and 'NF>=3 {print $2" "$3}' in webui_src
      and r's/.*source=\([^ ]*\).*/\1/p' in webui_src)
check('webui.sh switches 输出 install_warn_origin/lines 与 sub_url_value',
      'echo "install_warn_origin=${inst_warn_origin}"' in webui_src
      and 'echo "install_warn_lines=${inst_warn_lines}"' in webui_src
      and 'echo "sub_url_value=$(echo "${sub_raw}" | cut -c1-"${SUB_URL_MASK_LEN}")…"' in webui_src
      and '[ "${sub_raw}" != "()" ]' in webui_src
      and r's/.*origin_lines=\([^ ]*\).*/\1/p' in webui_src
      and r's/.*lines=\([^ ]*\).*/\1/p' in webui_src)
check('main.js 完全键值化并兜底 parseInstallWarn',
      'map.install_warn_source' in js_src and 'map.install_warn_at' in js_src
      and 'map.install_warn_origin' in js_src and 'map.install_warn_lines' in js_src
      and 'iwSourceByKey' in js_src and 'iwInfo' in js_src)
check('main.js 明细块带回滚恢复命令按钮且命令不暴露订阅',
      'install-warn-fix-restore' in js_src and '复制恢复命令' in js_src
      and 'map.sub_url_value' in js_src
      and 'SAM-backup' in js_src and 'ls -1dt' in js_src
      and "grep -m1 '^SUB_URL='" in js_src
      and 'awk -v v=' in js_src and 'print v; next' in js_src)
check('main.js 明细块带复制修复命令按钮并排',
      'install-warn-fix' in js_src and '复制修复命令' in js_src
      and 'sed -i ' in js_src and '/service.sh restart' in js_src
      and 'sub-tip-actions' in js_src)
check('样式含 sub-tip-actions', '.sub-tip-actions {' in css_src)
check('watchdog.sh 写 cleanup_names', 'cs_names="${cs_names},${cs_f}"' in watchdog_src
      and 'cleanup_names=%s' in watchdog_src)
check('diagnose.sh --view 输出 cleanup_names/raw 与 desc_fail_at',
      'cleanup_names=${v_cleanup_names}' in diag_src and 'cleanup_raw=${v_cleanup_raw}' in diag_src
      and 'desc_fail_at=${v_desc_fail}' in diag_src and 'desc-fail.stamp' in diag_src
      and 'v_desc_fail="none"' in diag_src)
check('diagnose.sh --view 输出 cleanup_full/cleanup_age/desc_fail_age',
      'cleanup_full=${v_cleanup_full}' in diag_src and 'cleanup_age=${v_cleanup_age}' in diag_src
      and 'desc_fail_age=${v_desc_fail_age}' in diag_src
      and 'v_cleanup_age="none"' in diag_src and 'v_desc_fail_age="none"' in diag_src
      and 'cleanup_full=\\([^ ]*\\)' in diag_src
      and 'v_cleanup_full="${v_cleanup_names}"' in diag_src)
check('watchdog.sh 名单超 6 项截断并写 cleanup_full',
      'if [ ${cs_n} -gt 6 ]; then' in watchdog_src and '(+$((cs_n - 6)))' in watchdog_src
      and 'cleanup_full=%s' in watchdog_src)
check('watchdog.sh 写 cleanup_boot',
      'cleanup_boot=%s' in watchdog_src and 'cs_boot=$(cat "${TMP_PATH}/boot.count"' in watchdog_src
      and 'cs_boot="none"' in watchdog_src)
check('setting.sh 有 TMP_KEEP_LIST 常量含 install.warn',
      'TMP_KEEP_LIST="cleanup.stamp desc-fail.stamp install.warn"' in setting_src)
check('service.sh 用 TMP_KEEP_LIST 并带默认回落',
      'sr_keep="${TMP_KEEP_LIST:-}"' in service_src
      and 'sr_keep="cleanup.stamp desc-fail.stamp install.warn"' in service_src
      and 'for sr_f in ${sr_keep}; do' in service_src)
check('两报告头上次清理带相对时间（刚刚/分钟前/小时前/天前）',
      '个（距今 ${cl_rel_all}）' in diag_src and 'cl_rel_all="刚刚"' in diag_src
      and '分钟前' in diag_src and '小时前' in diag_src and '天前' in diag_src
      and '个（距今 ${cl_rel}）' in collect_src and 'cl_rel="刚刚"' in collect_src)
check('watchdog 写 cleanup_prev_boot 并在清前读旧戳',
      'cleanup_prev_boot=%s' in watchdog_src
      and 'cs_prev_boot=$(sed -n' in watchdog_src and 'cs_prev_boot="none"' in watchdog_src)
check('diagnose --view 输出 cleanup_prev_age/prev_boot/prev_same_boot',
      'cleanup_prev_age=${v_cleanup_prev_age}' in diag_src
      and 'cleanup_prev_boot=${v_cleanup_prev_boot}' in diag_src
      and 'cleanup_prev_same_boot=${v_cleanup_prev_same_boot}' in diag_src
      and 'v_cleanup_prev_age="none"' in diag_src and 'v_cleanup_prev_same_boot=0' in diag_src)
check('watchdog 写 cleanup_prev_at/cleanup_prev_count',
      'cleanup_prev_at=%s cleanup_prev_count=%s' in watchdog_src
      and 'cs_prev_at=$(sed -n' in watchdog_src and 'cs_prev_at="none"' in watchdog_src)
check('diagnose --view 输出 cleanup_prev_full',
      'cleanup_prev_full=${v_cleanup_prev_full}' in diag_src
      and 'v_cleanup_prev_full="none"' in diag_src)
check('watchdog 写 cleanup_prev_full 并在清前读旧 cleanup_full',
      'cleanup_prev_full=%s' in watchdog_src and 'cs_prev_full=$(sed -n' in watchdog_src)
check('diagnose --view 输出 cleanup_prev_names_truncated/prev_hidden',
      'cleanup_prev_names_truncated=${v_cleanup_prev_truncated}' in diag_src
      and 'cleanup_prev_hidden=${v_cleanup_prev_hidden}' in diag_src
      and 'v_cleanup_prev_truncated=0' in diag_src and 'v_cleanup_prev_hidden=0' in diag_src)
check('diagnose --view 输出 cleanup_prev_at/cleanup_prev_count',
      'cleanup_prev_at=${v_cleanup_prev_at}' in diag_src
      and 'cleanup_prev_count=${v_cleanup_prev_count}' in diag_src
      and 'v_cleanup_prev_at="none"' in diag_src and 'v_cleanup_prev_count="0"' in diag_src)
check('完整名单按钮默认 hidden 且按截断状态切换',
      'id="diag-cleanup-copy-full"' in html_src and 'hidden>复制完整名单' in html_src
      and 'cleanCopyFull.hidden = (map.cleanup_names_truncated !== "1")' in js_src
      and '.sub-tip-actions button[hidden] {' in css_src)
check('main.js 明细有上一次清理对照',
      'cleanup_prev_at' in js_src and 'cleanup_prev_count' in js_src and ' · 上次: ' in js_src)
check('两个报告头有清理开机行',
      'kv "清理开机"' in diag_src and '与当前一致' in diag_src
      and 'echo "清理开机: boot=${cl_boot}（与当前一致）"' in collect_src
      and 'echo "清理开机: 无"' in collect_src)
check('监控页有复制完整名单按钮',
      'id="diag-cleanup-copy-full"' in html_src and '复制完整名单' in html_src)
check('main.js 上次开机灰色后缀与 boot 对照',
      '上次开机' in js_src and 'old-boot-note' in js_src
      and 'cleanup_boot_now' in js_src and ' / 当前 ' in js_src
      and 'cleanup_full' in js_src and '完整名单已复制' in js_src)
check('样式含 old-boot-note', '.old-boot-note {' in css_src
      and 'color: var(--text-tertiary)' in css_src)
check('main.js 本次开机标记与短表省略提示',
      'cleanup_same_boot' in js_src and '本次开机' in js_src
      and 'cleanup_names_truncated' in js_src and 'cleanup_hidden' in js_src
      and '短表省略' in js_src)
check('diagnose.sh --view 输出开机标记与截断键',
      'cleanup_boot=${v_cleanup_boot}' in diag_src and 'cleanup_same_boot=${v_cleanup_same_boot}' in diag_src
      and 'cleanup_names_truncated=${v_cleanup_truncated}' in diag_src
      and 'cleanup_hidden=${v_cleanup_hidden}' in diag_src)
check('service.sh start 按 TMP_KEEP_LIST 保留并回挪',
      'sr_keep="${TMP_KEEP_LIST:-}"' in service_src
      and 'for sr_f in ${sr_keep}; do' in service_src
      and '.keep.${sr_f}' in service_src
      and 'rm -rf ${TMP_PATH}/*' in service_src)
check('两个报告头都有描述刷新失败行',
      'kv "描述刷新失败"' in diag_src and 'echo "描述刷新失败: ${df_at}"' in collect_src
      and 'echo "描述刷新失败: 无"' in collect_src and 'desc-fail.stamp' in collect_src)
check('监控页有清理明细子节点与复制按钮',
      'id="diag-cleanup-names"' in html_src and 'id="diag-cleanup-copy"' in html_src
      and '复制清理原文' in html_src)
check('main.js 相对时间与完整名单明细',
      'relText' in js_src and '距今 ' in js_src and ' 分钟前' in js_src and ' 天前' in js_src
      and 'cleanup_full' in js_src and 'diag-cleanup-names' in js_src
      and 'diag-cleanup-copy' in js_src and '项): ' in js_src)
check('diagnose.sh 全量报告头与 collect.sh 报告头有上次清理',
      'kv "上次清理"' in diag_src
      and 'echo "上次清理: ${cl_at} / ${cl_n:-0} 个（距今 ${cl_rel}）"' in collect_src
      and 'echo "上次清理: 无"' in collect_src)
check('监控页有上次清理明细与描述刷新失败行',
      'id="diag-cleanup-detail"' in html_src and 'id="diag-descfail"' in html_src)
check('main.js 上次清理可点展开明细并显示描述刷新失败',
      'diag-cleanup-detail' in js_src and 'diag-descfail' in js_src
      and 'desc_fail_at' in js_src and 'cleanup_names' in js_src and 'cleanup_raw' in js_src
      and 'split(",")' in js_src and '描述刷新失败' in js_src)
check('webui.sh 遮蔽长度变量化 SUB_URL_MASK_LEN', 'SUB_URL_MASK_LEN=20' in webui_src
      and 'cut -c1-"${SUB_URL_MASK_LEN}"' in webui_src)
check('main.js 订阅已配置带遮蔽 title', 'sub-url-mask' in js_src
      and 'subMaskTitle' in js_src and '&quot;' in js_src and 'title="' in js_src)
check('监控页有上次清理行 diag-cleanup', 'id="diag-cleanup"' in html_src)
check('main.js 显示上次清理数量与时间', 'diag-cleanup' in js_src and 'cleanup_at' in js_src
      and 'cleanup_count' in js_src and '个过期 tmp · ' in js_src and '上次清理: 无' in js_src)
check('diagnose.sh 读 cleanup.stamp 输出两键',
      'cleanup_at=${v_cleanup_at}' in diag_src and 'cleanup_count=${v_cleanup_count}' in diag_src
      and 'cleanup.stamp' in diag_src and 'v_cleanup_at="none"' in diag_src)
check('监控页订阅填法提示块', 'id="diag-sub-tip"' in html_src and 'SUB_URL=()' in html_src)
check('main.js 订阅空时点击展开提示',
      'diag-sub-tip' in js_src and 'classList.toggle("show")' in js_src and 'clickable' in js_src)
check('样式含 sub-tip 与 clickable', '.sub-tip {' in css_src and '.clickable {' in css_src)
check('webui.sh switches 输出 sub_url', 'sub_url=empty' in webui_src and 'sub_url=set' in webui_src)
check('main.js 诊断行显示订阅状态', '订阅: ' in js_src and 'mihomo 无法启动' in js_src and 'warn-text' in js_src)
check('样式含 warn-text', '.warn-text {' in css_src)
check('diagnose.sh 正常态结论优先', '当前正常，无需处理' in diag_src)
check('desc.sh 异常标记带缺失服务名', 'down_services=' in desc_src and 'down=${down_services}' in desc_src)
check('desc.sh 存活时清 desc 缺失标记',
      'rm -f "${TMP_PATH}/service.abnormal"' in desc_src and 'grep -q "desc-watchdog-missing"' in desc_src)
check('diagnose.sh abnormal 前缀结论',
      'desc-watchdog-missing*) v_conclusion="[最近有守护缺失] ${v_conclusion}"' in diag_src)
check('diagnose.sh 输出 abnormal 键', 'v_abnormal=$(head -n 1' in diag_src and 'abnormal=${v_abnormal}' in diag_src)
check('监控页上次报告可点', 'report-link' in html_src)
check('样式含 report-link', '.report-link {' in css_src)
check('main.js 上次报告存 data-report', 'box.setAttribute("data-report"' in js_src)
check('main.js 上次报告绑定点击', 'diagLastBox.getAttribute("data-report")' in js_src)
check('main.js 显示异常标记', ' · 异常: ' in js_src)
check('监控页有摘要 pre', 'id="diag-report-head"' in html_src)
check('样式含 report-item', '.report-item {' in css_src)
check('样式含 report-head', '.report-head {' in css_src)
check('main.js 定义 showReportHead', 'function showReportHead(' in js_src)
check('main.js 调 collect head', 'webui.sh collect head' in js_src)
check('main.js 历史行可点', 'data-report=' in js_src)
check('collect.sh 有 recent_reports', 'recent_reports(){' in collect_src)
check('collect.sh 有 recent 分支', '    recent)' in collect_src)
check('collect.sh recent 用竖线分隔', '|$(wc -c' in collect_src)
check('监控页有报告历史折叠', '<summary>报告历史</summary>' in html_src)
check('监控页有历史列表容器', 'id="diag-collect-history"' in html_src)
check('main.js 定义 updateCollectHistory', 'function updateCollectHistory(' in js_src)
check('main.js 调 collect recent 3', 'webui.sh collect recent 3' in js_src)
check('main.js 初始化调用 updateCollectHistory', 'updateCollectHistory();' in js_src)
check('desc.sh 守护缺失记事件带结论',
      'record_service_event "desc: watchdog missing down=${down_services} conclusion=${desc_conclusion}"' in desc_src)
check('desc.sh 取不到结论时回落短文案',
      'record_service_event "desc: watchdog missing down=${down_services}"' in desc_src)
check('desc.sh 只在 running 态自愈', 'case "$(cat "${TMP_PATH}/service.state" 2>/dev/null)" in' in desc_src)
check('desc.sh 支持 SAM_DESC_NO_SPAWN 守卫', 'SAM_DESC_NO_SPAWN' in desc_src)

# --- 动态断言 ---
try:
    prepare()
    res = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                         capture_output=True, text=True, timeout=120)
    check('--view 退出 0', res.returncode == 0, res.stderr[-300:])
    kv = parse(res.stdout)
    for key in KEYS:
        check(f'--view 输出 {key}', key in kv, res.stdout[-300:])
    kc = key_counts(res.stdout)
    check('--view 键数精确等于 KEYS', len(kv) == len(KEYS), f'{len(kv)} vs {len(KEYS)}')
    dups = [k for k, c in kc.items() if c > 1]
    check('--view 无重复键', not dups, str(dups))
    check('--view 全部 KEYS 都有值(键数=KEYS 数)', len(kc) == len(KEYS), str(sorted(set(kc) - set(KEYS))))
    check('--view 不打印全量报告', 'SAM 诊断报告' not in res.stdout)
    check('--view conclusion 非空', bool(kv.get('conclusion')), res.stdout[-300:])
    # install.warn source=default 的动态断言
    iw_file = SANDBOX / 'tmp' / 'install.warn'
    iw_file.write_text('conf-restored 2026-12-30 20:10:00 origin_lines=1 lines=129 source=default\n',
                       encoding='utf-8')
    sw = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'webui.sh'), 'switches'],
                        capture_output=True, text=True, timeout=120)
    check('switches 动态输出 install_warn source=default',
          'install_warn=' in sw.stdout and 'source=default' in sw.stdout, sw.stdout[-300:])
    check('switches 动态输出 install_warn_at 与 install_warn_source',
          'install_warn_at=2026-12-30 20:10:00' in sw.stdout
          and 'install_warn_source=default' in sw.stdout, sw.stdout[-300:])
    check('switches 动态输出 install_warn_origin 与 install_warn_lines',
          'install_warn_origin=1' in sw.stdout
          and 'install_warn_lines=129' in sw.stdout, sw.stdout[-300:])
    check('switches 空订阅时不输出 sub_url_value',
          'sub_url_value=' not in sw.stdout and 'sub_url=empty' in sw.stdout, sw.stdout[-80])
    # SUB_URL 非空时 sub_url_value 只回显遮蔽前缀，完整 token 不出现
    sc_file = SANDBOX / 'setting.conf'
    sc_orig = sc_file.read_text(encoding='utf-8')
    sc_file.write_text(sc_orig.replace('SUB_URL=()', 'SUB_URL=("https://example.com/sub?token=abcdef1234567890")'),
                       encoding='utf-8')
    sw3 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'webui.sh'), 'switches'],
                         capture_output=True, text=True, timeout=120)
    check('switches 动态输出遮蔽 sub_url_value',
          'sub_url_value=' in sw3.stdout and 'abcdef1234567890' not in sw3.stdout, sw3.stdout[-200:])
    check('switches 非空订阅 sub_url=set',
          'sub_url=set' in sw3.stdout, sw3.stdout[-200:])
    sc_file.write_text(sc_orig, encoding='utf-8')
    iw_file.unlink()
    sw2 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'webui.sh'), 'switches'],
                         capture_output=True, text=True, timeout=120)
    check('删除 install.warn 后 switches 不再输出', 'install_warn=' not in sw2.stdout, sw2.stdout[-300:])
    check('删除 install.warn 后 switches 也不再输出独立键',
          'install_warn_at=' not in sw2.stdout and 'install_warn_source=' not in sw2.stdout
          and 'install_warn_origin=' not in sw2.stdout and 'install_warn_lines=' not in sw2.stdout,
          sw2.stdout[-300:])
    # cleanup.stamp 动态: 有文件输出两键, 删除后回落 none/0
    cl_file = SANDBOX / 'tmp' / 'cleanup.stamp'
    cl_file.write_text('cleanup_at=1790000000 cleanup_count=3 cleanup_names=diag.view,backup.stamp\n', encoding='utf-8')
    res_cl = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                            capture_output=True, text=True, timeout=120)
    kv_cl = parse(res_cl.stdout)
    check('--view 读 cleanup.stamp 输出 cleanup_at=1790000000 cleanup_count=3',
          kv_cl.get('cleanup_at') == '1790000000' and kv_cl.get('cleanup_count') == '3',
          res_cl.stdout[-300:])
    check('--view 读 cleanup.stamp 输出 cleanup_prev_names 回落 none 且 truncated=0 hidden=0',
          kv_cl.get('cleanup_prev_names') == 'none'
          and kv_cl.get('cleanup_prev_names_truncated') == '0'
          and kv_cl.get('cleanup_prev_hidden') == '0', res_cl.stdout[-300:])
    check('--view 读 cleanup.stamp 输出 cleanup_names 与 cleanup_raw',
          kv_cl.get('cleanup_names') == 'diag.view,backup.stamp'
          and 'cleanup_names=diag.view,backup.stamp' in (kv_cl.get('cleanup_raw') or ''),
          res_cl.stdout[-300:])
    check('--view cleanup_full 缺省回落 cleanup_names',
          kv_cl.get('cleanup_full') == 'diag.view,backup.stamp', res_cl.stdout[-300:])
    check('--view cleanup_age 是数字秒', (kv_cl.get('cleanup_age') or '').isdigit()
          and int(kv_cl.get('cleanup_age') or 0) > 0, res_cl.stdout[-300:])
    cl_file.write_text('cleanup_at=1790000000 cleanup_count=7 cleanup_names=a,b,c,d,e,f(+1) '
                       'cleanup_full=a,b,c,d,e,f,g\n', encoding='utf-8')
    res_clf = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                             capture_output=True, text=True, timeout=120)
    kv_clf = parse(res_clf.stdout)
    check('--view cleanup_full 独立取值且 cleanup_names 保留 (+1)',
          kv_clf.get('cleanup_full') == 'a,b,c,d,e,f,g'
          and kv_clf.get('cleanup_names') == 'a,b,c,d,e,f(+1)', res_clf.stdout[-300:])
    check('--view cleanup_names_truncated=1 cleanup_hidden=1',
          kv_clf.get('cleanup_names_truncated') == '1' and kv_clf.get('cleanup_hidden') == '1',
          res_clf.stdout[-300:])
    boot_file = SANDBOX / 'tmp' / 'boot.count'
    boot_file.write_text('140\n', encoding='utf-8')
    cl_file.write_text('cleanup_at=1790000000 cleanup_count=8 cleanup_names=a,b,c,d,e,f(+2) '
                       'cleanup_full=a,b,c,d,e,f,g,h cleanup_boot=140 cleanup_prev_at=1790000000 '
                       'cleanup_prev_count=5 cleanup_prev_boot=140\n', encoding='utf-8')
    res_clb = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                             capture_output=True, text=True, timeout=120)
    kv_clb = parse(res_clb.stdout)
    check('--view 缺 cleanup_prev_* 回落 none/0',
          kv_cl.get('cleanup_prev_at') == 'none' and kv_cl.get('cleanup_prev_count') == '0',
          res_cl.stdout[-300:])
    check('--view cleanup_boot=140 且 cleanup_same_boot=1 (同一次开机)',
          kv_clb.get('cleanup_boot') == '140' and kv_clb.get('cleanup_same_boot') == '1'
          and kv_clb.get('cleanup_boot_now') == '140',
          res_clb.stdout[-300:])
    check('boot.count 140 时 cleanup_prev_boot=140 判一致且 prev_age 数字',
          kv_clb.get('cleanup_prev_boot') == '140' and kv_clb.get('cleanup_prev_same_boot') == '1'
          and (kv_clb.get('cleanup_prev_age') or '').isdigit(), res_clb.stdout[-300:])
    check('--view (+2) → cleanup_names_truncated=1 cleanup_hidden=2',
          kv_clb.get('cleanup_names_truncated') == '1' and kv_clb.get('cleanup_hidden') == '2',
          res_clb.stdout[-300:])
    cl_file.write_text('cleanup_at=1790000000 cleanup_count=3 cleanup_names=a,b,c cleanup_full=a,b,c '
                       'cleanup_boot=140 cleanup_prev_at=1789999000 cleanup_prev_count=5\n', encoding='utf-8')
    res_clp = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                             capture_output=True, text=True, timeout=120)
    kv_clp = parse(res_clp.stdout)
    check('--view 读 cleanup_prev_at/cleanup_prev_count',
          kv_clp.get('cleanup_prev_at') == '1789999000' and kv_clp.get('cleanup_prev_count') == '5',
          res_clp.stdout[-300:])
    check('缺 cleanup_prev_names 回落 none 且 truncated=0 hidden=0',
          kv_clp.get('cleanup_prev_names') == 'none'
          and kv_clp.get('cleanup_prev_names_truncated') == '0'
          and kv_clp.get('cleanup_prev_hidden') == '0', res_clp.stdout[-300:])
    cl_file.write_text('cleanup_at=1790000000 cleanup_count=3 cleanup_names=a,b,c cleanup_full=a,b,c '
                       'cleanup_boot=140 cleanup_prev_at=1789999000 cleanup_prev_count=7 '
                       'cleanup_prev_boot=140 '
                       'cleanup_prev_names=install.warn,service.abnormal,diag.view,'
                       'cleanup.stamp,desc-fail.stamp,backup.stamp(+1)\n', encoding='utf-8')
    res_clpn = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                              capture_output=True, text=True, timeout=120)
    kv_clpn = parse(res_clpn.stdout)
    check('prev_names (+1) → cleanup_prev_names_truncated=1 cleanup_prev_hidden=1',
          kv_clpn.get('cleanup_prev_names_truncated') == '1'
          and kv_clpn.get('cleanup_prev_hidden') == '1', res_clpn.stdout[-300:])
    check('prev_names 原值保留 (+1)',
          kv_clpn.get('cleanup_prev_names', '').endswith('backup.stamp(+1)'), res_clpn.stdout[-300:])
    check('缺 cleanup_prev_full 回落 none', kv_clpn.get('cleanup_prev_full') == 'none',
          res_clpn.stdout[-300:])
    check('--view cleanup_prev_age 是数字且缺 prev_boot 回落 none/0',
          (kv_clp.get('cleanup_prev_age') or '').isdigit()
          and kv_clp.get('cleanup_prev_boot') == 'none'
          and kv_clp.get('cleanup_prev_same_boot') == '0', res_clp.stdout[-300:])
    cl_file.write_text('cleanup_at=1790000000 cleanup_count=8 cleanup_names=a,b,c,d,e,f(+2) '
                       'cleanup_full=a,b,c,d,e,f,g,h cleanup_boot=140 cleanup_prev_at=1790000000 '
                       'cleanup_prev_count=5 cleanup_prev_boot=140\n', encoding='utf-8')
    boot_file.write_text('141\n', encoding='utf-8')
    res_clb2 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                              capture_output=True, text=True, timeout=120)
    kv_clb2 = parse(res_clb2.stdout)
    check('boot.count 变化后 cleanup_same_boot=0 且 boot_now=141',
          kv_clb2.get('cleanup_boot') == '140' and kv_clb2.get('cleanup_same_boot') == '0'
          and kv_clb2.get('cleanup_boot_now') == '141',
          res_clb2.stdout[-300:])
    check('boot.count 141 后 cleanup_prev_boot=140 判不一致',
          kv_clb2.get('cleanup_prev_boot') == '140' and kv_clb2.get('cleanup_prev_same_boot') == '0',
          res_clb2.stdout[-300:])
    cl_file.write_text('cleanup_at=1790000000 cleanup_count=3 cleanup_names=a,b,c cleanup_full=a,b,c '
                       'cleanup_boot=140 cleanup_prev_at=1789999000 cleanup_prev_count=7 '
                       'cleanup_prev_boot=140 '
                       'cleanup_prev_names=a,b,c(+4) '
                       'cleanup_prev_full=a,b,c,d,e,f,g\n', encoding='utf-8')
    res_clpf = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                              capture_output=True, text=True, timeout=120)
    kv_clpf = parse(res_clpf.stdout)
    check('--view cleanup_prev_full 输出完整名单',
          kv_clpf.get('cleanup_prev_full') == 'a,b,c,d,e,f,g', res_clpf.stdout[-300:])
    check('prev_names (+4) → prev_hidden=4 且 prev_full 独立',
          kv_clpf.get('cleanup_prev_hidden') == '4'
          and kv_clpf.get('cleanup_prev_names') == 'a,b,c(+4)', res_clpf.stdout[-300:])
    if boot_file.exists():
        boot_file.unlink()
    res_clb3 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                              capture_output=True, text=True, timeout=120)
    kv_clb3 = parse(res_clb3.stdout)
    check('缺 boot.count 时 cleanup_same_boot=0 且 boot_now=none',
          kv_clb3.get('cleanup_same_boot') == '0' and kv_clb3.get('cleanup_boot_now') == 'none',
          res_clb3.stdout[-300:])
    cl_file.write_text('cleanup_at=1790000000 cleanup_count=3 cleanup_names=diag.view,backup.stamp\n', encoding='utf-8')
    df_file = SANDBOX / 'tmp' / 'desc-fail.stamp'
    df_file.write_text('1790000123\n', encoding='utf-8')
    res_df = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                            capture_output=True, text=True, timeout=120)
    kv_df = parse(res_df.stdout)
    check('--view 读 desc-fail.stamp 输出 desc_fail_at=1790000123',
          kv_df.get('desc_fail_at') == '1790000123', res_df.stdout[-300:])
    check('--view desc_fail_age 是数字秒', (kv_df.get('desc_fail_age') or '').isdigit()
          and int(kv_df.get('desc_fail_age') or 0) > 0, res_df.stdout[-300:])
    df_file.write_text('not-a-number\n', encoding='utf-8')
    res_df2 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                             capture_output=True, text=True, timeout=120)
    kv_df2 = parse(res_df2.stdout)
    check('desc-fail.stamp 非数字回落 desc_fail_at=none',
          kv_df2.get('desc_fail_at') == 'none', res_df2.stdout[-300:])
    check('desc-fail.stamp 非数字回落 desc_fail_age=none',
          kv_df2.get('desc_fail_age') == 'none', res_df2.stdout[-300:])
    df_file.unlink()
    cl_file.unlink()
    res_cl2 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                             capture_output=True, text=True, timeout=120)
    kv_cl2 = parse(res_cl2.stdout)
    check('无 cleanup.stamp 回落 cleanup_at=none cleanup_count=0',
          kv_cl2.get('cleanup_at') == 'none' and kv_cl2.get('cleanup_count') == '0',
          res_cl2.stdout[-300:])
    check('无 cleanup.stamp 回落 cleanup_full=none cleanup_age=none',
          kv_cl2.get('cleanup_full') == 'none' and kv_cl2.get('cleanup_age') == 'none',
          res_cl2.stdout[-300:])
    check('无 cleanup.stamp 回落 cleanup_boot=none cleanup_same_boot=0 truncated=0 hidden=0',
          kv_cl2.get('cleanup_boot') == 'none' and kv_cl2.get('cleanup_same_boot') == '0'
          and kv_cl2.get('cleanup_names_truncated') == '0' and kv_cl2.get('cleanup_hidden') == '0',
          res_cl2.stdout[-300:])
    check('无 desc-fail.stamp 回落 desc_fail_age=none',
          kv_cl2.get('desc_fail_age') == 'none', res_cl2.stdout[-300:])
    check('--view services_down_names 有值', bool(kv.get('services_down_names')), res.stdout[-300:])
    check('--view mihomo_sub 是 set/empty', kv.get('mihomo_sub') in ('set', 'empty'), res.stdout[-300:])
    check('--view services_down 与缺失名一致',
          int(kv.get('services_down') or 0) == 0 or kv.get('services_down_names') != 'none',
          res.stdout[-300:])
    # diag_conclusion 纯函数直跑: mihomo 缺 + SUB_URL 空 必须点明补不上
    cfunc = subprocess.run(['sed', '-n', '/^diag_conclusion()/,/^}/p', 'scripts/diagnose.sh'],
                           cwd=str(REPO), capture_output=True, text=True, timeout=60).stdout
    check('可抽取 diag_conclusion 纯函数', 'd_nosub' in cfunc and 'd_down_names' in cfunc, cfunc[:200])
    cdrv = pathlib.Path('/tmp/sam_diag_conclusion_driver.sh')
    cdrv.write_text(cfunc + '\n'
        'diag_conclusion running 1 0 3 same 0 "" 0 1 " mihomo" "()" | head -n 1\n'
        'diag_conclusion running 1 0 3 same 0 "" 0 1 " mihomo" \'(\"https://x\")\' | head -n 1\n'
        'diag_conclusion running 2 0 3 same 0 "" 0 1 " smartdns mihomo" "()" | head -n 1\n'
        'diag_conclusion running 1 0 3 same 0 "" 0 1 "" "" | head -n 1\n'
        'diag_conclusion running 0 0 3 same 5 "" 0 1 "" "" | head -n 1\n',
        encoding='utf-8')
    cr = subprocess.run([shell(), str(cdrv)], capture_output=True, text=True, timeout=60)
    clines = cr.stdout.splitlines()
    check('结论: mihomo 缺且 SUB_URL 空点明未填订阅',
          len(clines) > 0 and '未填写订阅地址' in clines[0], cr.stdout[-300:])
    check('结论: SUB_URL 非空回落补齐文案',
          len(clines) > 1 and '守护循环会按配置补齐启动' in clines[1], cr.stdout[-300:])
    check('结论: 多服务缺失时点出 mihomo 补不上',
          len(clines) > 2 and '其中 mihomo 未填写订阅地址' in clines[2], cr.stdout[-300:])
    check('结论: 无缺失名时保持原句',
          len(clines) > 3 and '守护循环会按配置补齐启动' in clines[3], cr.stdout[-300:])
    check('结论: running 无缺失且守护活先给正常结论(不受历史 start_fail 影响)',
          len(clines) > 4 and '当前正常' in clines[4], cr.stdout[-300:])
    check('--view state 有值', bool(kv.get('state')), res.stdout[-300:])
    check('--view v6_block 是数字', (kv.get('v6_block') or '').isdigit(), res.stdout[-300:])
    check('--view watch_sec 默认 0', kv.get('watch_sec') == '0', res.stdout[-300:])
    check('--view 输出 view_at', (kv.get('view_at') or '').isdigit(), res.stdout[-300:])
    cache = SANDBOX / 'tmp' / 'diag.view'
    check('--view 落盘缓存 tmp/diag.view', cache.is_file(), str(cache))
    if cache.is_file():
        cache_text = cache.read_text(encoding='utf-8')
        check('缓存含 conclusion', 'conclusion=' in cache_text)
        check('缓存含 view_at', 'view_at=' in cache_text)
    cached = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'webui.sh'), 'diagcached'],
                            capture_output=True, text=True, timeout=120)
    check('diagcached 退出 0', cached.returncode == 0, cached.stderr[-300:])
    check('diagcached 返回缓存键集', 'conclusion=' in cached.stdout and 'view_at=' in cached.stdout,
          cached.stdout[-300:])
    check('diagcached 与 --view 结论一致',
          parse(cached.stdout).get('conclusion') == kv.get('conclusion'), cached.stdout[-300:])

    # abnormal 为 desc-watchdog-missing 时，结论行前缀要标出来
    ab_file = SANDBOX / 'tmp' / 'service.abnormal'
    ab_file.write_text('desc-watchdog-missing 2026-01-01 00:00:00 down=[mihomo]\n', encoding='utf-8')
    res_ab = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'diagnose.sh'), '--view'],
                            capture_output=True, text=True, timeout=120)
    kv_ab = parse(res_ab.stdout)
    check('异常时 abnormal 键带标记', 'desc-watchdog-missing' in (kv_ab.get('abnormal') or ''),
          res_ab.stdout[-300:])
    check('异常时结论行加前缀',
          (kv_ab.get('conclusion') or '').startswith('[最近有守护缺失] '), res_ab.stdout[-300:])
    ab_file.unlink()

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
    mihomo_up = bool(subprocess.run(['pidof', 'mihomo'], capture_output=True,
                                    text=True, timeout=30).stdout.strip())
    check('禁用服务时 services_disabled=1 (宿主 mihomo 未跑时)',
          kv3.get('services_disabled') == '1' or (mihomo_up and kv3.get('services_disabled') == '0'),
          res3.stdout[-300:] + f' mihomo_up={mihomo_up}')
    down = int(kv3.get('services_down') or -1)
    dis = int(kv3.get('services_disabled') or -1)
    base_down = int(kv.get('services_down') or -1)
    base_dis = int(kv.get('services_disabled') or -1)
    # 宿主上 smartdns/AdGuardHome/mihomo 可能本来就在跑(设备与本环境共享 /proc)，
    # 所以只比较"关闭后 down 不增"；mihomo 没在跑时必须 disabled=1
    check('默认 services_disabled=0', base_dis == 0, f'dis={base_dis}')
    check('禁用后 disabled=1 (宿主 mihomo 未跑时)',
          dis == 1 or (mihomo_up and dis == 0), f'dis={dis} mihomo_up={mihomo_up}')
    check('未启用服务不计入 down', down <= base_down, f'base_down={base_down} down={down}')

    # collect.sh last: 空目录回「暂无报告」；生成报告后返回 name/size/mtime
    debug_dir = pathlib.Path('/data/adb/SAM-debug')
    if debug_dir.exists():
        for child in debug_dir.iterdir():
            child.unlink() if child.is_file() else shutil.rmtree(child)
    empty_last = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh'), 'last'],
                                capture_output=True, text=True, timeout=120)
    check('collect last 空目录退出 0', empty_last.returncode == 0, empty_last.stderr[-300:])
    check('collect last 空目录提示', '暂无报告' in empty_last.stdout, empty_last.stdout[-200:])
    made = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh')],
                          capture_output=True, text=True, timeout=300)
    check('collect 生成报告退出 0', made.returncode == 0, made.stderr[-300:])
    reports = sorted((pathlib.Path('/data/adb/SAM-debug')).glob('SAM-report-*.txt'),
                     key=lambda f: f.stat().st_mtime)
    report_text = reports[-1].read_text(encoding='utf-8') if reports else ''
    check('collect 报告头含缺失服务行', '缺失服务: ' in report_text, report_text[:300])
    check('collect 报告头含 mihomo 订阅行', 'mihomo 订阅: ' in report_text, report_text[:300])
    check('collect 报告头含 setting.conf 行数行', 'setting.conf 行数: ' in report_text, report_text[:300])
    check('collect 报告头含 setting.conf 状态行', 'setting.conf 状态: ' in report_text, report_text[:300])
    check('collect 报告头含 install.warn 行', 'install.warn: ' in report_text, report_text[:300])
    check('collect 报告头含上次清理行', '上次清理: ' in report_text, report_text[:300])
    last = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh'), 'last'],
                          capture_output=True, text=True, timeout=120)
    kv_last = parse(last.stdout)
    check('collect last 退出 0', last.returncode == 0, last.stderr[-300:])
    check('collect last 输出 name', (kv_last.get('name') or '').startswith('SAM-report-'), last.stdout[-200:])
    check('collect last size 是数字', (kv_last.get('size') or '').isdigit(), last.stdout[-200:])
    check('collect last 输出 path', bool(kv_last.get('path')), last.stdout[-200:])

    recent = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh'), 'recent', '3'],
                            capture_output=True, text=True, timeout=120)
    check('collect recent 退出 0', recent.returncode == 0, recent.stderr[-200:])
    recent_lines = [l for l in recent.stdout.splitlines() if '|' in l]
    check('collect recent 至少一行', len(recent_lines) >= 1, recent.stdout[-200:])
    check('collect recent 行含 3 字段', all(l.count('|') == 2 for l in recent_lines),
          str(recent_lines)[-200:])
    check('collect recent name 是报告名', bool(recent_lines) and recent_lines[0].startswith('SAM-report-'),
          str(recent_lines)[-200:])

    if recent_lines:
        report_name = recent_lines[0].split('|')[0]
        head = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh'), 'head', report_name],
                              capture_output=True, text=True, timeout=120)
        check('collect head 退出 0', head.returncode == 0, head.stderr[-200:])
        head_lines = head.stdout.splitlines()
        check('collect head 输出行数 <= 40', 0 < len(head_lines) <= 40, f'lines={len(head_lines)}')
        check('collect head 内容非空', len(head.stdout.strip()) > 0)
        head5 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh'), 'head', report_name, '5'],
                               capture_output=True, text=True, timeout=120)
        check('collect head 5 输出 <= 5 行', len(head5.stdout.splitlines()) <= 5, head5.stdout[-200:])
    if recent_lines:
        report_name = recent_lines[0].split('|')[0]
        key_head = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh'),
                                   'head', report_name, '40', 'key'],
                                  capture_output=True, text=True, timeout=120)
        check('collect head key 退出 0', key_head.returncode == 0, key_head.stderr[-200:])
        key_lines = key_head.stdout.splitlines()
        check('collect head key 行数 <= 40', len(key_lines) <= 40, f'lines={len(key_lines)}')
        pattern = re.compile(r'结论:|SERVICE-EVENT|ERROR|service\.state|service\.abnormal|watchdog|conclusion')
        check('collect head key 全是关键行', all(pattern.search(l) for l in key_lines),
              str([l for l in key_lines if not pattern.search(l)])[-200:])
    bad = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh'), 'head', '../evil.txt'],
                         capture_output=True, text=True, timeout=120)
    check('collect head 拒绝非法名', bad.returncode != 0 and '非法报告名' in bad.stdout,
          f'rc={bad.returncode} {bad.stdout[-200:]}')
    missing = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'collect.sh'), 'head', 'SAM-report-nope.txt'],
                             capture_output=True, text=True, timeout=120)
    check('collect head 报告不存在', missing.returncode != 0 and '报告不存在' in missing.stdout,
          f'rc={missing.returncode} {missing.stdout[-200:]}')

    # 宿主(与设备共享进程命名空间)可能已有 watchdog 在跑，此时 desc 走存活分支，
    # 缺失事件断言只在没有宿主 watchdog 的环境(CI)里校验
    host_watchdog = subprocess.run(['pgrep', '-f', '/data/adb/modules/SAM/scripts/watchdog.sh'],
                                   capture_output=True, text=True)
    if host_watchdog.stdout.strip():
        desc_host = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'update' / 'desc.sh')],
                                   capture_output=True, text=True, timeout=120,
                                   env=dict(os.environ, SAM_DESC_NO_SPAWN='1'))
        check('宿主 desc.sh 退出 0', desc_host.returncode == 0, desc_host.stderr[-200:])
        prop_now = (SANDBOX / 'module.prop').read_text(encoding='utf-8')
        check('宿主有 watchdog 时 desc 走存活分支',
              ('[存活]' in prop_now) or ('[存活·缺服务]' in prop_now), prop_now[-200:])
        ab_clear = SANDBOX / 'tmp' / 'service.abnormal'
        ab_clear.write_text('desc-watchdog-missing 2026-01-01 00:00:00 down=[mihomo]\n', encoding='utf-8')
        subprocess.run([shell(), str(SANDBOX / 'scripts' / 'update' / 'desc.sh')],
                       capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, SAM_DESC_NO_SPAWN='1'))
        check('守护存活时清掉 desc 缺失标记', not ab_clear.exists(), 'service.abnormal 仍在')
    else:
        log_path = SANDBOX / 'tmp' / 'module.log'
        log_before = log_path.read_text(encoding='utf-8') if log_path.is_file() else ''
        desc2 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'update' / 'desc.sh')],
                               capture_output=True, text=True, timeout=120)
        check('desc.sh 无状态退出 0', desc2.returncode == 0, desc2.stderr[-200:])
        log_after = log_path.read_text(encoding='utf-8') if log_path.is_file() else ''
        check('非 running 不写 desc 缺失事件',
              'desc: watchdog missing' not in log_after[len(log_before):], log_after[-200:])

        # running 态 + SAM_DESC_NO_SPAWN=1: 只记事件不真拉起(避免 CI 起循环)
        (SANDBOX / 'tmp' / 'service.state').write_text('running\n', encoding='utf-8')
        env = dict(os.environ, SAM_DESC_NO_SPAWN='1')
        desc3 = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'update' / 'desc.sh')],
                               capture_output=True, text=True, timeout=120, env=env)
        check('desc.sh running 态退出 0', desc3.returncode == 0, desc3.stderr[-200:])
        abnormal_text = (SANDBOX / 'tmp' / 'service.abnormal').read_text(encoding='utf-8') \
            if (SANDBOX / 'tmp' / 'service.abnormal').is_file() else ''
        check('异常标记含 down=', 'down=' in abnormal_text, abnormal_text[-200:])
        log_after2 = log_path.read_text(encoding='utf-8') if log_path.is_file() else ''
        check('running 态写 desc 缺失事件',
              'desc: watchdog missing' in log_after2, log_after2[-200:])
        check('running 态事件行带 down= 与 conclusion=',
              'desc: watchdog missing down=' in log_after2 and 'conclusion=' in log_after2,
              log_after2[-300:])
        abnormal = SANDBOX / 'tmp' / 'service.abnormal'
        check('running 态打 service.abnormal 标记',
              abnormal.is_file() and 'desc-watchdog-missing' in abnormal.read_text(encoding='utf-8'),
              abnormal.read_text(encoding='utf-8') if abnormal.is_file() else 'missing')
        view_cache = SANDBOX / 'tmp' / 'diag.view'
        check('desc 缺失时刷新 diag.view 缓存',
              view_cache.is_file() and 'view_at=' in view_cache.read_text(encoding='utf-8'),
              str(view_cache))

    # desc.sh 在沙盒里执行后 module.prop 应带上守护状态段
    desc = subprocess.run([shell(), str(SANDBOX / 'scripts' / 'update' / 'desc.sh')],
                          capture_output=True, text=True, timeout=120)
    check('desc.sh 退出 0', desc.returncode == 0, desc.stderr[-300:])
    prop = (SANDBOX / 'module.prop').read_text(encoding='utf-8')
    check('desc.sh 写入 🩺守护 段', '🩺守护: ' in prop, prop[-200:])
    check('desc.sh 守护状态三态之一',
          ('[存活]' in prop) or ('[存活·缺服务]' in prop) or ('[缺失]' in prop), prop[-200:])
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
