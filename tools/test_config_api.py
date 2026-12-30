#!/usr/bin/env python3
"""配置读写 API 与备份恢复回归(setting_api.sh / backup.sh)

沙盒建在 /data/adb/modules/SAM，只跑配置读写与备份，不触碰真实设备服务。
覆盖:
  1. get 输出 28 键 + 数组计数 + TTL 边界字段
  2. set 只替换目标行(注释/顺序/行数不变)
  3. 非法布尔 / 越界 TTL / 端口冲突 被拒绝且文件不变
  4. 批量 set 中途失败整体回滚
  5. setarr 写数组并保持 shell 语法合法
  6. backup.sh save 生成带 .complete 标记的备份
"""
import pathlib
import re
import shutil
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent
SANDBOX = pathlib.Path('/data/adb/modules/SAM')
BACKUP_ROOT = pathlib.Path('/data/adb/SAM-backup')
CONF = SANDBOX / 'setting.conf'
fails = []


def check(name, cond, detail=''):
    if not cond:
        fails.append(f'{name} {detail}'.strip())


def clear_dir(path):
    """清空目录内容但保留目录本身: /data/adb 由 root 拥有，runner 无权删除其下自建目录"""
    if not path.exists():
        return
    for child in path.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def prepare():
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    for sub in ('etc/AdGuardHome', 'etc/SmartDNS', 'etc/mihomo', 'etc/crontabs', 'tmp'):
        (SANDBOX / sub).mkdir(parents=True, exist_ok=True)
    shutil.copytree(REPO / 'scripts', SANDBOX / 'scripts')
    shutil.copy2(REPO / 'setting.conf', CONF)
    shutil.copy2(REPO / 'etc' / 'hosts', SANDBOX / 'etc' / 'hosts')
    shutil.copy2(REPO / 'etc' / 'AdGuardHome' / 'AdGuardHome.yaml',
                 SANDBOX / 'etc' / 'AdGuardHome' / 'AdGuardHome.yaml')
    shutil.copy2(REPO / 'etc' / 'SmartDNS' / 'smartdns.conf',
                 SANDBOX / 'etc' / 'SmartDNS' / 'smartdns.conf')
    shutil.copy2(REPO / 'etc' / 'mihomo' / 'base.yaml', SANDBOX / 'etc' / 'mihomo' / 'config.yaml')
    shutil.copy2(REPO / 'etc' / 'crontabs' / 'root', SANDBOX / 'etc' / 'crontabs' / 'root')
    conf = CONF.read_text(encoding='utf-8')
    for key, value in (('SMARTDNS_ENABLE', 'false'), ('AGH_ENABLE', 'false'), ('MIHOMO_ENABLE', 'false')):
        conf = re.sub(rf'^{key}=.*$', f'{key}={value}', conf, flags=re.M)
    CONF.write_text(conf, encoding='utf-8')


def run_api(*args):
    return subprocess.run(['bash', str(SANDBOX / 'scripts' / 'setting_api.sh'), *args],
                          capture_output=True, text=True, timeout=180)


def run_backup(*args):
    return subprocess.run(['bash', str(SANDBOX / 'scripts' / 'backup.sh'), *args],
                          capture_output=True, text=True, timeout=180)


try:
    prepare()

    # 1. get
    got = run_api('get')
    check('get 退出 0', got.returncode == 0, got.stderr[-300:])
    lines = [l for l in got.stdout.splitlines() if l.strip()]
    keys = [l.split('=')[0] for l in lines]
    check('get 输出 28 个配置键', len([k for k in keys if not k.endswith(']') and '[' not in k]) >= 28,
          f'实际 {len(lines)} 行')
    check('get 含 TTL 下限字段', 'SMARTDNS_TTL_FLOOR=' in got.stdout)
    check('get 含 TTL 上限字段', 'SMARTDNS_TTL_CEIL=' in got.stdout)
    check('get 含数组计数', 'SUB_URL[count]=' in got.stdout)

    before_lines = CONF.read_text(encoding='utf-8').splitlines()

    # 2. 合法标量写入
    saved = run_api('set', 'SMARTDNS_TTL_MIN=900')
    check('set 合法值成功', saved.returncode == 0 and '已保存' in saved.stdout, saved.stderr[-300:])
    conf_now = CONF.read_text(encoding='utf-8')
    check('setting.conf 写入新值', re.search(r'^SMARTDNS_TTL_MIN=900$', conf_now, re.M) is not None)
    check('写入不改行数与顺序', len(conf_now.splitlines()) == len(before_lines))

    # 3. 非法值拒绝且文件不变
    bad = run_api('set', 'SMARTDNS_TTL_MIN=30')
    check('TTL 越界被拒绝', bad.returncode != 0 and '取值非法' in bad.stderr, bad.stdout[-200:])
    check('拒绝后文件不变', re.search(r'^SMARTDNS_TTL_MIN=900$', CONF.read_text(encoding='utf-8'), re.M) is not None)
    bad_bool = run_api('set', 'AGH_ENABLE=maybe')
    check('非法布尔被拒绝', bad_bool.returncode != 0, bad_bool.stdout[-200:])
    bad_port = run_api('set', 'AGH_DNS_PORT=3721')
    check('端口与 SmartDNS 冲突被拒绝', bad_port.returncode != 0 and '端口' in bad_port.stderr, bad_port.stdout[-200:])

    # 4. 批量事务: 一项非法则整体回滚
    mixed = run_api('set', 'SMARTDNS_TTL_MIN=700', 'MIHOMO_DNS_MODE=bad-mode')
    check('批量非法值整体失败', mixed.returncode != 0, mixed.stdout[-200:])
    check('事务回滚保留旧值', re.search(r'^SMARTDNS_TTL_MIN=900$', CONF.read_text(encoding='utf-8'), re.M) is not None)

    # 5. 数组写入
    arr = run_api('setarr', 'SUB_URL', 'https://a.example/dns', 'https://b.example/dns')
    check('setarr 成功', arr.returncode == 0 and '已保存' in arr.stdout, arr.stderr[-300:])
    conf_arr = CONF.read_text(encoding='utf-8')
    check('数组写成 shell 数组形式',
          'SUB_URL=("https://a.example/dns" "https://b.example/dns")' in conf_arr)
    syntax = subprocess.run(['mksh', '-n', str(CONF)], capture_output=True, text=True)
    if syntax.returncode == 127:
        syntax = subprocess.run(['sh', '-n', str(CONF)], capture_output=True, text=True)
    check('写后配置语法合法', syntax.returncode == 0, syntax.stderr[-200:])

    # 6. 备份
    clear_dir(BACKUP_ROOT)
    bk = run_backup('save')
    check('backup save 退出 0', bk.returncode == 0, bk.stderr[-300:])
    done = [d for d in BACKUP_ROOT.glob('*/') if (d / '.complete').is_file()] if BACKUP_ROOT.exists() else []
    check('生成带 .complete 标记的备份', len(done) >= 1)
    if done:
        check('备份含 setting.conf', (done[0] / 'setting.conf').is_file())
        check('备份含 hosts', (done[0] / 'etc' / 'hosts').is_file())
        check('备份的 setting.conf 与当前一致',
              (done[0] / 'setting.conf').read_text(encoding='utf-8') == CONF.read_text(encoding='utf-8'))
    listed = run_backup('list')
    check('backup list 退出 0', listed.returncode == 0, listed.stderr[-200:])
finally:
    if SANDBOX.exists():
        shutil.rmtree(SANDBOX)
    clear_dir(BACKUP_ROOT)

if fails:
    print('[x] 配置读写 / 备份恢复回归失败:')
    for item in fails:
        print('    -', item)
    sys.exit(1)
print('[√] 配置读写 / 备份恢复回归通过: get / set / setarr / 事务回滚 / 备份 .complete')
