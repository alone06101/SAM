# 2026.09.07.1
## 上游能力移植
- 直通模式 `BYPASS_ENABLE`: 开启后撤销 DNS 劫持、暂停 Mihomo，服务进程与 WebUI 保持运行，系统改用网络下发 DNS
- 局域网访问 `LAN_ACCESS`: 开启后 AdGuardHome 面板/DNS 与 SmartDNS DNS 对外监听，Mihomo 控制端始终只监听 127.0.0.1
- IPv6 DNS 单独清理 `dns.sh disablev6`: 关闭 `BLOCK_IPV6_DNS` 时只清 IPv6 侧规则，不再连带删掉 IPv4 重定向
- 配置键补齐到 28 个: 新增 `NETWORK_REFRESH` `AD_BLOCK_ENABLE` `SMARTDNS_RESPONSE_MODE` `SMARTDNS_SPEED_CHECK` `SMARTDNS_TTL_MIN` `SMARTDNS_DUALSTACK`，并在 `service/sd.sh` 落地到 smartdns.conf
- IP 屏蔽规则自愈 `ensure_ip_rules`: 守护循环每 10 秒校验 OUTPUT 的 DROP 规则，缺失自愈、关闭时清理
- `service.sh reload` 完整语义: 重新 `load_setting` 校验配置、停止状态直接跳过、停止失败放弃重载、不写 stopped 不清日志
- SmartDNS 启动前补齐 `bin/smartdns` 与 `lib/ld-musl-aarch64.so.1` 软链，端口就绪轮询替代固定 sleep
- dns 规则自愈改用 `dns.sh check` 端口一致性判定，端口不匹配自动重建
## 门禁
- 新增 `tools/test_setting_keys.py`: setting.conf / setting.sh / webui.sh / customize.sh / main.js 五处 28 键一致
- `check_version_sync.py` 增加 `update.json` / `update_smart.json` 的 changelog 链接校验与本地 changelog 版本节校验
- CI 增至 14 套回归；打包器 required 清单增 `scripts/setting.sh`

# 2026.09.07
- Mihomo 配置添加 `虚拟组网` 的代理组，筛选名称带有 `ZeroTier | EasyTier` 的节点
- 增加 ZeroTier 和 EasyTier 相关代码配置

## 虚拟组网
- 启动服务时自动处理 ZeroTier 和 EasyTier 的配置
- ZeroTier 添加绑定其网卡接口的节点，使其内网地址，通过该节点连接。获取其 udp 端口。使其通过 `虚拟组网` 连接
- EasyTier 添加绑定其网卡接口的节点，使其内网地址，通过该节点连接。获取其服务器地址和端口，使其通过 `虚拟组网` 连接
- 自建服务端: 如果是国外的服务器，需要在服务器创建节点，Mihomo 添加创建的节点，节点名要有该服务的名称，然后通过`虚拟组网`代理组，选择该节点连接服务，这样才不会丢包严重