#!/usr/bin/env python3
"""上游 install/recovery 流程移植回归(manual.sh / run.sh / agh_reset.sh / action.sh / customize.sh)

覆盖:
  1. 静态: manual.sh 具备 activate/repair/resume/uninstall/install/status 与 zip 成员校验收
  2. 静态: run.sh 的 --args-file 提权通道、agh_reset.sh 的 reset_conf + 模板存在
  3. 静态: action.sh 非交互入口、customize.sh 留 SAM-activate.sh 并延迟 autoactivate
  4. 静态: webui.sh 转发 manual/aghreset，pack required 登记三份新脚本
  5. 动态: 沙盒 manual.sh 无参数/未知子命令/status/install 缺参/install 不存在 zip
  6. 动态: 沙盒 run.sh 已是 root 直通、缺参报用法、--args-file 不存在报错
  8. 动态: customize.sh modify_setting 对 28 键全链替换后保持整份行数并保留 HOST_METHOD/SUB_URL
  7. 静态: uninstall.sh 上游对齐(now 入口/备份/ad 恢复/残留清理)、WebUI 维护卡 manual 按钮、desc 事件行带结论
"""
import os
import pathlib
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
SANDBOX = pathlib.Path('/data/adb/modules/SAM')
fails = []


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


manual_src = (REPO / 'scripts' / 'manual.sh').read_text(encoding='utf-8')
run_src = (REPO / 'scripts' / 'run.sh').read_text(encoding='utf-8')
agh_reset_src = (REPO / 'scripts' / 'agh_reset.sh').read_text(encoding='utf-8')
action_src = (REPO / 'action.sh').read_text(encoding='utf-8')
customize_src = (REPO / 'customize.sh').read_text(encoding='utf-8')
webui_src = (REPO / 'scripts' / 'webui.sh').read_text(encoding='utf-8')
pack_src = (REPO / 'tools' / 'pack_module.py').read_text(encoding='utf-8')

# --- 静态断言 ---
for fn in ('activate_module(){', 'repair_module(){', 'resume_module(){', 'autoactivate_module(){',
           'uninstall_module(){', 'install_zip(){', 'show_status(){', 'zip_members_safe(){'):
    check(f'manual.sh 定义 {fn[: -3]}', fn in manual_src)
for cmd in ('activate)', 'autoactivate)', 'repair)', 'resume|boot|restore)', 'start)',
            'stop)', 'restart)', 'uninstall|remove)', 'status)', 'install)'):
    check(f'manual.sh 有子命令 {cmd}', cmd in manual_src)
check('manual.sh 拒绝 zip 路径穿越', '压缩包包含绝对路径或 .. 成员，拒绝安装' in manual_src)
check('manual.sh 卸载前备份', 'backup.sh" save' in manual_src)
check('run.sh 有 --args-file 通道', '"--args-file"' in run_src and 'exec "$@"' in run_src)
check('run.sh 逐行参数避免二次解释', 'while IFS= read -r arg_line; do' in run_src)
check('agh_reset.sh 定义 reset_conf', 'reset_conf(){' in agh_reset_src)
check('agh_reset.sh 先备份', 'backup.sh" save' in agh_reset_src)
check('AGH 模板存在', (REPO / 'etc' / 'AdGuardHome' / 'AdGuardHome.template.yaml').is_file())
check('action.sh 非交互入口', 'if [ -n "$1" ]; then' in action_src and 'manual.sh' in action_src)
check('action.sh 走 run.sh 提权', 'scripts/run.sh' in action_src)
check('action.sh 菜单含恢复运行/激活/卸载', '恢复运行(软重启后)' in action_src and '激活模块' in action_src)
check('customize.sh 留模块外恢复入口', 'SAM-activate.sh' in customize_src)
check('customize.sh 延迟自动激活', 'autoactivate' in customize_src and 'sys.boot_completed' in customize_src)
check('webui.sh 转发 manual', '    manual)' in webui_src and 'manual.sh" "$@"' in webui_src)
check('webui.sh 转发 aghreset', '    aghreset)' in webui_src and 'agh_reset.sh" "$@"' in webui_src)
# --- uninstall.sh 上游对齐 + WebUI manual 快捷动作 + desc 事件结论 ---
uninstall_src = (REPO / 'uninstall.sh').read_text(encoding='utf-8')
html_src = (REPO / 'webroot' / 'index.html').read_text(encoding='utf-8')
mainjs_src = (REPO / 'webroot' / 'js' / 'main.js').read_text(encoding='utf-8')
desc_src = (REPO / 'scripts' / 'update' / 'desc.sh').read_text(encoding='utf-8')

check('uninstall.sh 有 now 立即卸载入口', '[ "$1" = "now" ]' in uninstall_src)
check('uninstall.sh now 走 manual.sh uninstall', 'manual.sh" uninstall' in uninstall_src)
check('uninstall.sh 备份失败中止卸载', '配置备份失败，已中止卸载' in uninstall_src)
check('uninstall.sh ad 恢复失败中止卸载', '广告文件未全部恢复，已中止卸载' in uninstall_src)
check('uninstall.sh 清广告备份清单', 'SAM-ad-hold.list' in uninstall_src)
check('uninstall.sh 叠挂摘到 8 层', 'umount_try' in uninstall_src and '-le 8' in uninstall_src)
check('uninstall.sh 清模块外恢复入口',
      'SAM-activate.sh' in uninstall_src and 'SAM-activate.log' in uninstall_src)
check('uninstall.sh 清历史版本与残留',
      'SAM.previous' in uninstall_src and 'SAM.rejected' in uninstall_src and 'SAM.old' in uninstall_src)
check('uninstall.sh 不再写 /sdcard 备份', 'Mihomo配置.yaml' not in uninstall_src and '不依赖 /sdcard' in uninstall_src)
check('uninstall.sh 不后台化卸载', '} &' not in uninstall_src)
check('WebUI 维护卡含三个 manual 按钮',
      all(k in html_src for k in ('manual-resume-action', 'manual-activate-action',
                                  'manual-uninstall-action', 'manual-state')))
check('WebUI 维护卡标注 manual 子命令', 'scripts/manual.sh resume | activate | uninstall' in html_src)
check('main.js 绑定三个 manual 按钮',
      all(k in mainjs_src for k in ('bindManualAction("manual-resume-action", "resume"',
                                    'bindManualAction("manual-activate-action", "activate"',
                                    'bindManualAction("manual-uninstall-action", "uninstall"')))
check('main.js 卸载按钮双击确认', '再点确认' in mainjs_src)
check('main.js manualAction 调 webui.sh manual', 'webui.sh manual ${cmd}' in mainjs_src)
check('desc.sh 事件行带 down 与诊断结论',
      'desc: watchdog missing down=${down_services} conclusion=${desc_conclusion}' in desc_src)
check('desc.sh 先落 abnormal 再取结论', desc_src.index('service.abnormal') < desc_src.index('desc_conclusion='))

for f in ('scripts/manual.sh', 'scripts/run.sh', 'scripts/agh_reset.sh'):
    check(f'pack required 登记 {f}', f'"{f}"' in pack_src)

# --- 动态断言 ---
try:
    prepare()
    manual = str(SANDBOX / 'scripts' / 'manual.sh')

    none = subprocess.run([shell(), manual], capture_output=True, text=True, timeout=60)
    check('manual.sh 无参数退出 0', none.returncode == 0, none.stderr[-200:])
    check('manual.sh 无参数打印用法', 'activate' in none.stdout and 'install' in none.stdout)

    bad = subprocess.run([shell(), manual, 'badcmd'], capture_output=True, text=True, timeout=60)
    check('manual.sh 未知子命令退出 1', bad.returncode == 1, f'rc={bad.returncode}')

    status = subprocess.run([shell(), manual, 'status'], capture_output=True, text=True, timeout=120)
    check('manual.sh status 退出 0', status.returncode == 0, status.stderr[-200:])
    check('manual.sh status 输出模块状态', '模块状态' in status.stdout, status.stdout[-200:])
    check('manual.sh status 输出运行中/未运行', '运行中' in status.stdout or '未运行' in status.stdout)

    no_arg = subprocess.run([shell(), manual, 'install'], capture_output=True, text=True, timeout=60)
    check('manual.sh install 缺参退出非 0', no_arg.returncode != 0, f'rc={no_arg.returncode}')
    check('manual.sh install 缺参提示用法', 'install <模块zip路径>' in no_arg.stdout + no_arg.stderr)

    no_file = subprocess.run([shell(), manual, 'install', '/tmp/not-exist-sam.zip'],
                             capture_output=True, text=True, timeout=60)
    check('manual.sh install 不存在文件退出非 0', no_file.returncode != 0, f'rc={no_file.returncode}')
    check('manual.sh install 不存在文件提示', '文件不存在' in no_file.stdout + no_file.stderr)

    run_sh = str(SANDBOX / 'scripts' / 'run.sh')
    direct = subprocess.run([shell(), run_sh, 'echo', 'sam-run-ok'], capture_output=True, text=True, timeout=60)
    check('run.sh root 直通', direct.returncode == 0 and 'sam-run-ok' in direct.stdout,
          f'rc={direct.returncode} {direct.stdout[-200:]}')
    run_none = subprocess.run([shell(), run_sh], capture_output=True, text=True, timeout=60)
    check('run.sh 缺参退出非 0', run_none.returncode != 0, f'rc={run_none.returncode}')
    run_bad = subprocess.run([shell(), run_sh, '--args-file', '/tmp/no-such-sam-args'],
                             capture_output=True, text=True, timeout=60)
    check('run.sh args-file 不存在报错', run_bad.returncode != 0 and '参数文件不存在' in run_bad.stdout + run_bad.stderr)
    # customize.sh modify_setting 回归: 旧实现未锚定 `^键=`, HOST_METHOD 命中注释+赋值两行,
    # line_number 变成两行号, sed 表达式裂开, 129 行 setting.conf 被压成一行
    func = subprocess.run(['sed', '-n', '/^modify_setting()/,/^}/p', 'customize.sh'],
                          cwd=str(REPO), capture_output=True, text=True, timeout=60).stdout
    check('customize.sh 可抽取 modify_setting', 'grep -m1 "^${3}="' in func, func[:200])
    check('customize.sh modify_setting 行号缺失即返回',
          "''|*[!0-9]*) return 0" in func, func[-200:])
    check('customize.sh modify_setting 用 awk 整行替换', "NR==ln {print val; next}" in func)
    check('customize.sh 收尾自检 setting.conf 行数',
          'setting_line_count' in customize_src and '"${conf_lines}" -lt 20' in customize_src)
    check('customize.sh 自检从备份回填', '已从备份回填' in customize_src and '/data/adb/SAM-backup/' in customize_src)
    check('customize.sh 自检打印行数', 'setting.conf: ${conf_lines} 行' in customize_src)
    check('customize.sh 保留包内默认配置副本',
          'setting.conf.default' in customize_src and 'cp -f "${MODPATH}/setting.conf" "${MODPATH}/setting.conf.default"' in customize_src)
    check('customize.sh 坏配置留证 .broken', 'setting.conf.broken' in customize_src)
    check('customize.sh 无备份时回退默认配置', '已回退为包内默认配置' in customize_src)
    check('customize.sh 回填写 tmp/install.warn',
          'tmp/install.warn' in customize_src and 'conf-restored' in customize_src
          and 'source=backup' in customize_src and 'source=default' in customize_src)
    check('customize.sh 自检在安装完成之前',
          customize_src.index('setting_line_count') < customize_src.index('安装完成'))
    conf_lines = (REPO / 'setting.conf').read_text(encoding='utf-8').splitlines()
    keys = [l.split('=', 1)[0] for l in conf_lines
            if l and not l.startswith('#') and '=' in l and l.split('=', 1)[0].isupper()]
    driver = func + '\nout_content=$(cat setting.conf)\nold_content=$(cat setting.conf)\n' + \
        ''.join(f'modify_setting "${{old_content}}" "${{out_content}}" "{k}"\n' for k in keys) + \
        'echo "${out_content}" | wc -l\necho "${out_content}" | grep -E \'^(HOST_METHOD|SUB_URL|MIHOMO_DNS_PORT)=\'\n'
    drv = pathlib.Path('/tmp/sam_modify_driver.sh')
    drv.write_text(driver, encoding='utf-8')
    mr = subprocess.run([shell(), str(drv)], cwd=str(REPO), capture_output=True,
                        text=True, timeout=60)
    want_lines = [str(len(conf_lines))]
    check('customize.sh modify_setting 保持整份配置行数',
          mr.stdout.splitlines()[:1] == want_lines, f'got={mr.stdout.splitlines()[:1]} want={want_lines} {mr.stderr[-200:]}')
    check('customize.sh modify_setting 保留 HOST_METHOD 与 SUB_URL',
          'HOST_METHOD=dns' in mr.stdout and 'SUB_URL=()' in mr.stdout, mr.stdout[-300:])

    # customize.sh 收尾自检动态: 1 行 setting.conf + 一个有效备份 → 回填成整份配置
    sc_start = customize_src.index('setting_line_count(){')
    sc_end = customize_src.index('setting.conf: ${conf_lines} 行"') + len('setting.conf: ${conf_lines} 行"')
    selfcheck = customize_src[sc_start:sc_end]
    tmpmod = pathlib.Path('/tmp/sam_selfcheck_mod')
    if tmpmod.exists():
        shutil.rmtree(tmpmod)
    tmpmod.mkdir(parents=True)
    (tmpmod / 'setting.conf').write_text('SMARTDNS_DUALSTACK=true\n', encoding='utf-8')
    bak = pathlib.Path('/data/adb/SAM-backup/29991231-000000.1')
    bak.mkdir(parents=True, exist_ok=True)
    shutil.copy2(REPO / 'setting.conf', bak / 'setting.conf')
    drv2 = pathlib.Path('/tmp/sam_selfcheck_driver.sh')
    drv2.write_text('MODPATH="' + str(tmpmod) + '"\nui_print(){ echo "$@"; }\n' + selfcheck + '\n',
                    encoding='utf-8')
    sc = subprocess.run([shell(), str(drv2)], capture_output=True, text=True, timeout=60)
    got_lines = len((tmpmod / 'setting.conf').read_text(encoding='utf-8').splitlines())
    check('自检: 行数异常时从备份回填', '已从备份回填' in sc.stdout, sc.stdout[-200:] + sc.stderr[-200:])
    check('自检: 回填后行数恢复', got_lines == len(conf_lines), f'got={got_lines} want={len(conf_lines)}')
    check('自检: 打印 setting.conf 行数', f'setting.conf: {len(conf_lines)} 行' in sc.stdout, sc.stdout[-200:])
    check('自检: 坏配置留证 setting.conf.broken',
          (tmpmod / 'setting.conf.broken').is_file()
          and (tmpmod / 'setting.conf.broken').read_text(encoding='utf-8').strip() == 'SMARTDNS_DUALSTACK=true',
          str(tmpmod / 'setting.conf.broken'))
    iwarn = tmpmod / 'tmp' / 'install.warn'
    check('自检: 回填写 tmp/install.warn', iwarn.is_file() and 'source=backup' in iwarn.read_text(encoding='utf-8'),
          iwarn.read_text(encoding='utf-8') if iwarn.is_file() else 'missing')
    shutil.rmtree(bak, ignore_errors=True)
    shutil.rmtree(tmpmod, ignore_errors=True)

finally:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)

if fails:
    print('[x] install/recovery 流程回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] install/recovery 流程回归通过: manual activate/repair/resume/install/status + run.sh 提权 + agh_reset + action.sh + customize 自动激活')
