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

mihomo 里把「故障转移」选到 `[PopCat] headless内核`，再把「节点选择」指到「故障转移」即可（`节点选择` 的静态列表里没有 popcat 节点）。

## 注意

- **不要再点 PopCat App 的「连接」**：它会再建一个 VpnService TUN，和 SAM 的 Meta TUN 抢默认路由，会出现偶发断网。
- `core/hydra.b64` 是解封节点 provider 的钥匙（明文 base64，权限 600）。换 App 版本/换账号后重跑 `install-popcat.sh` 刷新。
- `core/cache.db` 必须存在且路径一致，否则内核启动十几秒后会自己退出。
- 内核日志：`/data/adb/modules/SAM/popcat/core/loader.log`。
- 编译 dex 需要 JDK + Android build-tools：`ANDROID_JAR=... D8=... sh popcat/build.sh`。
