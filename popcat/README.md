# PopCat headless 集成

把 PopCat 官方 App 的私有内核（`libbox.so` + `imina/kotodama` 协议）以 **不启动 App、不用 VpnService** 的方式跑起来，
在 `127.0.0.1:23334` 开一个本地 mixed(socks5/http) 入口，再作为 mihomo 的 `popcat` provider 节点接进 SAM。

> 适用：PopCat 官方节点全部是私有协议 `imina`（+ `kotodama` 覆盖层），mihomo 无法解析，只能借它的 Go 内核跑。

## 组成

| 文件 | 作用 |
| --- | --- |
| `src/Loader.java` | app_process 加载 `libbox.so`，`Libbox.setProviderKey(hydra)` + `LocalProxyService(config, logHandler)` |
| `src/KsTest.java` | 用 App 的 uid 打开 AndroidKeyStore（别名字典 `com.popcat.secret.kek`）解 `popcat_secrets.xml` 的 AES-GCM 密文 |
| `dex/*.dex` | 上面两个类的预编译产物（`build.sh` 可重编） |
| `config.json` | sing-box 配置：去掉了 `tun` inbound，mixed-in 改 `127.0.0.1:23334`，provider 指向 App 自己的 `providers/popcat.json`，cache 落在 `popcat/core/cache.db` |
| `popcat.yaml` | mihomo proxy-provider 节点（`socks5 127.0.0.1:23334`） |
| `apply-mihomo.sh` | 幂等注入 mihomo `config.yaml`：加 `popcat` provider、把 `provider1` 请求头换成 `PopCat/1.1.0 (libbox)` + `X-Brand-Id: YZTCloud`、挂进 `A` 锚点、`pop-cat.com` 直连；并 `mihomo -t` 校验 + 9090 热重载 |
| `pc.sh` | 通过内核自带的 clash API（127.0.0.1:9091, secret=popcat）按地区切节点：`list [关键字]` / `香港03` / `now` |
| `99-popcat-headless.sh` | `/data/adb/service.d` 开机自启脚本（等联网后拉起内核） |
| `install-popcat.sh` / `uninstall-popcat.sh` | 一键安装 / 卸载 |

## 安装（设备上，root）

```sh
# 仓库任何位置都行，例如 push 到 /data/local/tmp/SAM
sh /data/local/tmp/SAM/popcat/install-popcat.sh
```

脚本会：从已安装的 `com.popcat.app` 抽 `libbox.so` 与含 `io.nekohasekai.libbox` 的 dex →
用 `app_process` 以 App 的 uid 解出 hydra key → 写 `popcat.yaml` 并注入 mihomo 配置 →
装开机自启 → 立即拉起内核（约 10 秒后 23334 就绪）。

## 验证

```sh
pidof com.popcat.app            # 应该为空：完全不需要 App 进程
busybox netstat -ltn | grep 23334
curl -s --socks5-hostname 127.0.0.1:23334 https://api.ipify.org   # PopCat 官方出口
curl -s https://api.ipify.org                                     # 走 SAM TUN 同出口
```

### 选地区节点

- mihomo 这一层只有 `[PopCat] headless内核` 一个入口，43 个 imina 地区节点都在 PopCat 内核内部。
- 内核自带 clash API（`config.json` 的 `experimental.clash_api.external_controller=127.0.0.1:9091`，`secret=popcat`），用 `pc.sh` 切：

也可以在 **zashboard 里选**：zashboard 支持多后端，设置里新增一个后端

```
地址: http://127.0.0.1:9091     密钥: popcat
```

切到该后端后，「代理」页就能直接看到并点选 43 个地区节点（点完即时生效）；要管理分流/规则再切回 `http://127.0.0.1:9090`。
（已实测 9091 的 /version /configs /proxies /rules /connections /memory /traffic 与 /proxies/<name>/delay 全部可用。）

命令行等价操作：

```sh
sh /data/adb/popcat-core/pc.sh list 香港   # 列出香港节点
sh /data/adb/popcat-core/pc.sh 香港03      # 切过去（支持关键字）
sh /data/adb/popcat-core/pc.sh now          # 看当前内核节点
```

mihomo 里把「节点选择」选到 **PopCat** 分组即可（apply-mihomo.sh 会自动建好这个 SELECT 分组并把「PopCat」插到「节点选择」的列表里；用 select 型是为了不让 fallback/urltest 自动跳回别的节点）。

注入的直连规则（防环路，必须保留）：`UID,0,DIRECT`（headless 内核以 root 跑）、`PROCESS-NAME,app_process,DIRECT`、`IP-CIDR,36.140.39.67/32,DIRECT,no-resolve`（imina 节点服务器）、`DOMAIN-SUFFIX,pop-cat.com,DIRECT`。

## 升级安全（重要）

设备侧的运行时文件全部放在 **模块目录之外** 的 `/data/adb/popcat-core/`（libbox.so、classes5.dex、loader.dex、kstest.dex、config.json、hydra.b64、cache.db、apply-mihomo.sh），
所以从上游 `5MayRain/SAM` 更新模块（会整包替换 `/data/adb/modules/SAM`）不会丢内核。

模块更新后会冲掉两样东西：`etc/mihomo/config.yaml` 里的注入、`etc/mihomo/proxy_provider/popcat.yaml`。
自愈由 `/data/adb/service.d/99-popcat-headless.sh` 负责：开机等 mihomo 起来后调用 `apply-mihomo.sh`，
重建 `popcat.yaml`、重注入 provider/官方身份头/分组/规则，再走 9090 API 热重载；`scripts/update/mihomo.sh` 末尾也留了同一个钩子（模块内那份被更新覆盖时靠 service.d 兜底）。

想彻底不被上游更新影响，可把 `update.json` / `update_smart.json` 的 `zipUrl` 改指自己的 fork release，或直接关掉更新检查。

## 注意

- **不要再点 PopCat App 的「连接」**：它会再建一个 VpnService TUN，和 SAM 的 Meta TUN 抢默认路由，会出现偶发断网。
- `core/hydra.b64` 是解封节点 provider 的钥匙（明文 base64，权限 600）。换 App 版本/换账号后重跑 `install-popcat.sh` 刷新。
- `core/cache.db` 必须存在且路径一致，否则内核启动十几秒后会自己退出。
- 内核日志：`/data/adb/modules/SAM/popcat/core/loader.log`。
- 编译 dex 需要 JDK + Android build-tools：`ANDROID_JAR=... D8=... sh popcat/build.sh`。
