#!/usr/bin/env python3
"""watchdog 守护逻辑回归(静态判定面): 退避/停止态/轮转/指纹 reload/boot.count"""
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
wd = (REPO / 'scripts' / 'watchdog.sh').read_text(encoding='utf-8')
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}')


check('BACKOFF_ROUNDS=6', 'BACKOFF_ROUNDS=6' in wd)
check('LOG_MAX_SIZE=102400', 'LOG_MAX_SIZE=102400' in wd)
check('退避比较带默认值', wd.count('BACKOFF_ROUNDS:-6') >= 3, str(wd.count('BACKOFF_ROUNDS:-6')))
check('三服务退避变量', all(k in wd for k in ('sd_backoff', 'agh_backoff', 'mihomo_backoff')))

check('desc 刷新失败按小时记日志并清戳',
      '守护: 刷新模块描述失败' in wd and 'desc-fail.stamp' in wd and '3600' in wd
      and 'desc_rc=$?' in wd and 'rm -f "${TMP_PATH}/desc-fail.stamp"' in wd)
check('每 12 轮刷新 module.prop 描述段',
      'loop_count % 12' in wd and 'update/desc.sh' in wd
      and 'SAM_DESC_NO_SPAWN=1 ${desc_sh}' in wd
      and 'desc_sh=/system/bin/sh' in wd)
check('cleanup_stale_tmp 每轮调用', '    cleanup_stale_tmp' in wd and 'cleanup_stale_tmp(){' in wd)
check('watchdog 单实例锁', 'sam_lock_acquire "watchdog_instance" 2 || exit 0' in wd)
check('退出信号释放锁', 'sam_lock_release "watchdog_instance"' in wd)
check('心跳文件', 'watchdog.heartbeat' in wd)
check('boot.count 记录', 'boot.count' in wd and 'boot.count.previous' in wd)
check('boot_count 读取设置', "settings get global boot_count" in wd)
check('boot.count 缺失补写', '[ -f "${TMP_PATH}/boot.count" ] || record_boot_count' in wd)

check('stopped 态不拉起', 'stopped*)' in wd and 'sleep 5' in wd and 'continue' in wd)
check('配置指纹比对 cksum', 'cksum "${SETTING_FILE}"' in wd)
check('指纹变化触发 reload', 'service.sh" reload' in wd)
check('指纹包含 HOST_METHOD', '"${HOST_METHOD}"' in wd)
check('DNS 规则自愈', 'ensure_dns_rules' in wd)
check('TUN 规则自愈', 'ensure_tun_rules' in wd)
check('日志轮转每 2 轮', 'loop_count % 2' in wd and 'rotate_all_logs' in wd)
check('rotate_log 用 mv', 'mv -f "${LOG_FILE}.rot"' in wd)
check('rotate_append_log 原地截断', 'cat "${rotate_target}.rot" > "${rotate_target}"' in wd)
check('日志尾部保留 200 行', wd.count('tail -n 200') >= 2)
check('退避 6 轮后重置', '&& sd_backoff=0' in wd and '&& agh_backoff=0' in wd and '&& mihomo_backoff=0' in wd)
check('缺少 pgrep/pidof 时退出', '缺少 pgrep/pidof' in wd)

if fails:
    print('[x] watchdog 逻辑门禁失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] watchdog 逻辑门禁通过: 退避6轮/停止态/轮转/指纹reload/boot.count/规则自愈')
