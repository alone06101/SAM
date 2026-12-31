# 2026.09.07.36
## 全量头「上次名单」省略项数 / 明细完整项数 / cjs prevTrunc 分支用例
- `scripts/diagnose.sh` 全量报告头「上次名单」在含 (+N) 时追加「（短表省略 N 项）」，与 collect 口径一致
- `webroot/js/main.js` 明细上次清单截断且 `cleanup_prev_full` 有值时追加「 · 完整 N 项」（N = prev_full 项数）
- `tools/test_webui_async.cjs`：harness 增 diagStdout、navigator.clipboard、showToast、createElement 并暴露 updateDiagView / copyPlainText；新增 2 用例（truncated=1 + prev_full → 文案「复制上次完整名单（共 8 项）」、names= 取完整、toast「上次完整名单已复制」；truncated=0 → 「复制上次清理」、names= 短表），cjs pass 4→6
- 回归: `test_diagnose.py` 断言全量头「a,b(+2)（短表省略 2 项）」；`test_webui_monitor.py` 增「 · 完整 」与 prev_full 项数断言

# 2026.09.07.35
## 上次完整名单 prev_full 传递 / 复制上次完整名单按钮 / collect 上次名单省略项数
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：清前读旧戳 `cleanup_full`（缺/null 回落 none，变量 `cs_prev_full`），写戳行追加 `cleanup_prev_full=<名单|none>`
- `scripts/diagnose.sh` `diag_view()`：新增 `cleanup_prev_full`（缺/null 回落 none），`--view` 键 38→39
- `webroot/js/main.js`：上次名单截断且 `cleanup_prev_full` 有值时，`#diag-cleanup-copy-prev` 文案切「复制上次完整名单（共 N 项）」、复制内容 `names=` 取完整名单、toast「上次完整名单已复制」
- `scripts/collect.sh` 报告头「上次名单」在含 (+N) 时追加「（短表省略 N 项）」
- 回归: `test_diag_view.py` `KEYS` 38→39，增 prev_full 动态/回落与静态断言；`test_stale_tmp.py` 场景 I 增 prev_full 继承（a,b,c,d,e,f,g）；`test_diagnose.py` collect 上次名单断言带省略项数；`test_webui_monitor.py` 增完整名单按钮文案断言

# 2026.09.07.34
## 报告头「上次名单」行 / 摘要行带 prev_names 与 prev_truncated / --view 键数硬门禁
- `scripts/diagnose.sh` 全量报告头新增 `kv "上次名单"`（原值含 (+N)，无 prev 或缺键写「无」）；`scripts/collect.sh` 报告头同款 `上次名单: <原值|无>` 行
- `webroot/js/main.js` `#diag-cleanup-copy-summary` 摘要行追加 `prev_names=` 与 `prev_truncated=`（缺省 0）
- 回归: `tools/test_diag_view.py` 新增 `key_counts()`，断言 `--view` 键数精确等于 `KEYS`（38）且无重复键与多余键；`test_diagnose.py` 增报告头/collect「上次名单」原值断言；`test_webui_monitor.py` 增摘要行字段断言

# 2026.09.07.33
## 上次名单截断解析 / 复制上次清理按钮 / collect 上一次清理带距今
- `scripts/diagnose.sh` `diag_view()`：新增 `cleanup_prev_names_truncated`（上次名单含 (+N) 为 1）与 `cleanup_prev_hidden`（N），`--view` 键 36→38
- `webroot/index.html`：`.sub-tip-actions` 增 `#diag-cleanup-copy-prev`「复制上次清理」；`webroot/js/main.js` 上次名单截断时把尾部 `(+N)` 展开为「… (+N 项)」，按钮写 `copyPlainText("上次清理: at=… count=… boot=… names=…")`，无 prev_at 或无清理戳时隐藏
- `scripts/collect.sh` 报告头「上一次清理」补（距今 <刚刚|N 分钟前|N 小时前|N 天前>），口径与「上次清理」一致
- 回归: `test_diag_view.py` `KEYS` 36→38，增 prev 截断动态断言；`test_diagnose.py` collect 报告头断言改带距今；`test_stale_tmp.py` 增场景 I（prev_names 带 (+1) 原样继承）；`test_webui_monitor.py` 增按钮、字段、截断展示断言

# 2026.09.07.32
## 报告头「上一次清理」行 / 上次清理名单 prev_names / 复制清理摘要按钮
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：清前读旧戳 `cleanup_names`（缺/null 回落 none，变量 `cs_prev_names`），写戳行追加 `cleanup_prev_names=<名单|none>`
- `scripts/diagnose.sh` `diag_view()`：新增 `cleanup_prev_names`（缺/null 回落 none），`--view` 键 35→36；全量报告头新增 `kv "上一次清理"`（`<at> / <n> 个 · boot=<b>（与当前一致）` / `boot=<b>（与当前不一致，当前 <n>）` / `无`）
- `scripts/collect.sh` 报告头新增 `上一次清理: <at> / <n> 个 · boot=<b>（…）` 行，口径与 diagnose 一致
- `webroot/index.html`：`.sub-tip-actions` 增 `#diag-cleanup-copy-summary`「复制清理摘要」；`webroot/js/main.js` 明细在上一次清理存在时追加「 · 上次清单: a / b / c」，摘要按钮写 `copyPlainText("清理摘要: at=… count=… boot=… prev_at=… prev_count=… prev_boot=…")`，无清理戳时隐藏
- 回归: `test_diag_view.py` `KEYS` 35→36；`test_diagnose.py` 增报告头与 collect「上一次清理」一致/不一致断言；`test_stale_tmp.py` 场景 H 增 `cleanup_prev_names` none/backup.stamp 与静态断言；`test_webui_monitor.py` 增摘要按钮、摘要字段、上次清单断言

# 2026.09.07.31
## 上一次清理相对时间与开机对照 / 完整名单按钮带项数 / 行尾省略项数提示
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：清前再读旧戳 `cleanup_prev_boot`（缺/非数字写 none），写戳行追加该键
- `scripts/diagnose.sh` `diag_view()`：新增 `cleanup_prev_age`（秒，缺/非数字回落 none）、`cleanup_prev_boot`、`cleanup_prev_same_boot`（与当前 tmp/boot.count 相等为 1），`--view` 键 32→35
- `webroot/js/main.js`：明细拼成「上次: MM-DD HH:MM（距今 X 小时前）/ N 个 · boot=<b>（与当前一致|不一致）」；`#diag-cleanup-copy-full` 文案改「复制完整名单（共 N 项）」；`#diag-cleanup` 行尾在 `cleanup_names_truncated=1` 时追加「 · 省略 N 项」
- 回归: `test_diag_view.py` `KEYS` 32→35，增 cleanup_prev_age/prev_boot/prev_same_boot 静态与动态断言；`test_stale_tmp.py` 场景 H 增 prev_boot none/140；`test_webui_monitor.py` 增按钮文案、省略提示、上一次对照断言

# 2026.09.07.30
## cleanup_prev 上一次清理对照 / 报告头相对时间 / 完整名单按钮按截断隐藏
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：清前先读旧戳 `cleanup_prev_at`/`cleanup_prev_count`（本轮把 cleanup.stamp 一起清掉也能带上一次），写戳行追加 `cleanup_prev_at=<epoch|none> cleanup_prev_count=<n>`
- `scripts/diagnose.sh` `diag_view()`：新增 `cleanup_prev_at`、`cleanup_prev_count`（缺/非数字回落 none/0），`--view` 键 30→32；全量报告头「上次清理」改为 `${cl_at_all} / ${cl_n_all:-0} 个（距今 <刚刚|N 分钟前|N 小时前|N 天前>）`
- `scripts/collect.sh` 报告头「上次清理」同样带（距今 …），口径与监控卡 relText 一致
- `webroot/index.html`：`#diag-cleanup-copy-full` 默认 `hidden`；`styles.css` 增 `.sub-tip-actions button[hidden] { display: none; }`；`main.js` 按 `cleanup_names_truncated` 切换该按钮 hidden，明细追加「 · 上次: MM-DD HH:MM / N 个」
- 回归: `test_diag_view.py` `KEYS` 30→32，增 cleanup_prev_* 动态/回落与静态、报告头相对时间、hidden 切换断言；`test_stale_tmp.py` 增场景 H（首次 prev none/0，第二次 prev 等于上一次 at/count）

# 2026.09.07.29
## 监控卡「上次开机」灰后缀 / 复制完整名单按钮 / 明细 boot 对照 / 两报告头清理开机行
- `scripts/diagnose.sh` `diag_view()`：新增 `cleanup_boot_now`（当前 tmp/boot.count，缺则 none），`--view` 键 29→30
- `scripts/diagnose.sh` 全量报告头新增 `kv "清理开机"`（`boot=<b>（与当前一致）` / `boot=<b>（与当前不一致，当前 <n>）` / `无`）；`scripts/collect.sh` 报告头新增 `清理开机: boot=<b>（与当前一致）|boot=<b>（与当前不一致，当前 <n>）|无`
- `webroot/index.html`：`.sub-tip-actions` 增 `#diag-cleanup-copy-full`「复制完整名单」；`webroot/css/styles.css` 增 `.old-boot-note`（`color: var(--text-tertiary)`）
- `webroot/js/main.js`：`cleanup_same_boot=1` → 「· 本次开机」；= 0 且 `cleanup_boot` 有值 → span.old-boot-note「· 上次开机」；明细追加 ` · boot=<cleanup_boot> / 当前 <cleanup_boot_now>`；完整名单按钮写 `copyPlainText(cleanup_full || cleanup_names)`
- 回归: `test_diag_view.py` `KEYS` 29→30，增 cleanup_boot_now=140/141/none、清理开机行、复制完整名单按钮、old-boot-note 样式断言；`test_diagnose.py` 增报告头清理开机一致/不一致动态断言与 collect 报告头三行断言

# 2026.09.07.28
## 清理戳记录本次开机 / TMP_KEEP_LIST 名单化含 install.warn / 截断与省略项数可读 / 监控卡本次开机标记
- `scripts/setting.sh` 新增 `TMP_KEEP_LIST="cleanup.stamp desc-fail.stamp install.warn"`；`scripts/service.sh` start 按 `${TMP_KEEP_LIST:-}` 循环 mv `.keep.` → `rm -rf ${TMP_PATH}/*` → 循环 mv 回，变量为空回落内置默认三项（install.warn 自此跨重启可见）
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：写戳行新增 `cleanup_boot=<tmp/boot.count 值>`（读不到写 none）
- `scripts/diagnose.sh` `diag_view()`：新增 `cleanup_boot`、`cleanup_same_boot`（与当前 tmp/boot.count 相等为 1）、`cleanup_names_truncated`、`cleanup_hidden`（解析 a,b,c(+N) 取 N），`--view` 键 25→29
- `webroot/js/main.js`：上次清理行在 `cleanup_same_boot=1` 时追加「本次开机」；明细在 `cleanup_names_truncated=1` 时追加「（短表省略 N 项）」
- 回归: `test_diag_view.py` `KEYS` 25→29，增开机标记（同 boot=1、boot.count 变化=0、缺 boot.count=0）、(+2)→cleanup_hidden=2、无戳回落断言；`test_stale_tmp.py` 增场景 G（cleanup_boot=140、2 项不截断）；`test_tmp_persist.py` 重写为名单化三场景（默认三项 / 自定义短名单 / 空变量回落）

# 2026.09.07.27
## tmp 两戳跨重启保留 / 名单截断+cleanup_full / 监控卡相对时间+复制清理原文 / 报告头描述刷新失败行
- `scripts/service.sh` start 分支：先 `mv` `cleanup.stamp`/`desc-fail.stamp` 成 `.keep.<名>`（`*` 不匹配隐藏文件），`rm -rf ${TMP_PATH}/*` 后再 `mv` 回来 → 上次清理与描述刷新失败记录跨重启存活
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：清理名单超 6 项时 `cleanup_names` 截断为 `前6项(+N)`，完整名单另写 `cleanup_full=`（戳行变 `cleanup_at= cleanup_count= cleanup_names= cleanup_full=`）
- `scripts/diagnose.sh` `diag_view()`：新增 `cleanup_full`（无该键回落 `cleanup_names`）、`cleanup_age`、`desc_fail_age`（秒数；无戳/非数字回落 none，时钟回跳钳 0），`--view` 键 22→25；全量报告头新增 `kv "描述刷新失败"`（无则「无」）；`scripts/collect.sh` 报告头新增 `描述刷新失败: <at>` 或 `描述刷新失败: 无`
- `webroot/index.html`：`#diag-cleanup-detail` 内嵌 `#diag-cleanup-names` 文本节点 + `#diag-cleanup-copy`「复制清理原文」按钮；`main.js` 监控卡「上次清理」加「（距今 X）」（刚刚/分钟前/小时前/天前），明细改 `最近清理(N 项)` 用 `cleanup_full`，`#diag-descfail` 加「（距今 X）」
- CI `.github/workflows/check.yml`：19 套 → 20 套，新增 `20/20 tmp 保留回归`
- 回归: `test_diag_view.py` `KEYS` 22→25，增 cleanup_full 回落/独立取值、cleanup_age 与 desc_fail_age 数字/none、service.sh 保留段、WebUI 新节点与相对时间断言；`test_stale_tmp.py` 增场景 F（7 项过期 → names 截 6 项带 `(+1)`、cleanup_full 全 7 项、cleanup_count=7）；新增 `tools/test_tmp_persist.py`（抽 service.sh 保留段沙盒实跑：两戳保留、install.warn/diag.view 被清、无 `.keep.*` 残留、service.state=running）

# 2026.09.07.26
## 清理清单加 cleanup.stamp/desc-fail.stamp / 报告头上次清理 / 监控卡可点展开明细+描述刷新失败告警
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：清理清单扩到 7 个文件（新增 `cleanup.stamp`、`desc-fail.stamp`，30 天阈值）；累计清理文件名 `cs_names`（逗号分隔），`tmp/cleanup.stamp` 改 `cleanup_at=<epoch> cleanup_count=<n> cleanup_names=<a,b,c>`
- `scripts/diagnose.sh` `diag_view()`：新增读 `cleanup_names`、`cleanup_raw`（cleanup.stamp 首行原文）与 `desc-fail.stamp` → `desc_fail_at`（缺省 none，非纯数字回落 none），输出三键
- `scripts/diagnose.sh` 全量报告头 `kv "上次清理" "<at> / <n> 个"`（无则「无」）；`scripts/collect.sh` 报告头 `上次清理: <at> / <n> 个` 或 `上次清理: 无`
- `webroot/index.html`：新增 `#diag-cleanup-detail`（sub-tip）与 `#diag-descfail`（danger-text）；`main.js` 监控卡「上次清理」变可点（`▸`，点击展开明细「最近清理: a / b / c · 原文: …」），`desc_fail_at` 非 none 时红色显示「描述刷新失败: 最近 MM-DD HH:MM（每 12 轮重试，失败日志 1 小时节流）」
- 回归: `test_diag_view.py` `KEYS` 19→22（cleanup_names/cleanup_raw/desc_fail_at），增 7 文件+cleanup_names、--view 三键、报告头上次清理、diag-cleanup-detail/descfail 静态断言，动态增 cleanup_names/raw 与 desc_fail.stamp（数字→键值、非数字→none）与 collect 报告头上次清理断言；`test_stale_tmp.py` 增 7 文件+cleanup_names、A 场景五名字断言、E 场景过期 cleanup.stamp 被删重写

# 2026.09.07.25
## 描述刷新失败兜底 / 遮蔽长度变量化+订阅 title / cleanup.stamp 与上次清理显示
- `scripts/watchdog.sh`：12 轮 desc.sh 刷新后取 `desc_rc=$?`，非 0 时按 `tmp/desc-fail.stamp` 做 1 小时（3600 秒）节流并 `log "e" "守护: 刷新模块描述失败"`，成功清掉该戳
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：有清理时写 `tmp/cleanup.stamp` 一行 `cleanup_at=<epoch> cleanup_count=<n>`
- `scripts/webui.sh`：顶部 `SUB_URL_MASK_LEN=20`，`sub_url_value` 改用 `cut -c1-"${SUB_URL_MASK_LEN}"`
- `scripts/diagnose.sh` `diag_view()`：读 `tmp/cleanup.stamp` 输出 `cleanup_at`（缺省 none）与 `cleanup_count`（缺省 0）
- `webroot/index.html`：诊断卡 `#diag-v6` 后加 `#diag-cleanup`「上次清理: -」；`main.js` `updateDiagView()` 显示「上次清理: N 个过期 tmp · MM-DD HH:MM」或「上次清理: 无」
- `webroot/js/main.js`：诊断行「订阅: 已配置」改 `<span class="sub-url-mask" title="<遮蔽值>">已配置</span>`（遮蔽值里的双引号转 `&quot;`）
- 回归: `test_diag_view.py` `KEYS` 17→19 并增 cleanup / 遮蔽变量 / 订阅 title / diag-cleanup 静态断言与 cleanup.stamp 动态断言；`test_watchdog_logic.py` 增 desc 失败兜底断言；`test_stale_tmp.py` 增 cleanup.stamp 静态与动态断言

# 2026.09.07.24
## 每 12 轮刷描述段 / 订阅遮蔽 + 备份取原值恢复 / 独立 test_stale_tmp 回归
- `scripts/watchdog.sh`：循环体加 `if [ $((loop_count % 12)) -eq 0 ]`（约 60 秒）执行 `SAM_DESC_NO_SPAWN=1 ${desc_sh} "${SCRIPTS_PATH}/update/desc.sh"`（`desc_sh` 优先 `/system/bin/sh`，否则 `sh`），同步覆盖 module.prop 后描述段不用等 service restart
- `scripts/watchdog.sh` `cleanup_stale_tmp()`：追加 `backup.stamp` / `backup.retry.stamp`（阈值 `604800` = 7 天，`cs_label="7 天"`；其余仍 `2592000` = 30 天），日志改为 `守护: 清理过期 ${cs_f}(超过 ${cs_label})`
- `scripts/webui.sh`：`sub_url_value` 改为遮蔽回显 `$(echo "${sub_raw}" | cut -c1-20)…`，且 `SUB_URL=()` 空订阅时不输出该键
- `webroot/js/main.js`：删掉 `shSingleQuote()`；恢复命令改为 `b=$(ls -1dt /data/adb/SAM-backup/*/setting.conf 2>/dev/null | head -n 1); … awk -v v="$(grep -m1 '^SUB_URL=' "$b")" …`，命令本身不出现订阅内容
- 新增 `tools/test_stale_tmp.py`（静态 + 沙盒动态：5 类过期文件删除+逐文件日志+汇总、新文件保留、7 天/30 天阈值分界、无 desc 标记 service.abnormal 保留）；`.github/workflows/check.yml` 增至 19 套并重编号
- 回归: `test_diag_view.py` 更新 cleanup_stale_tmp/遮蔽/恢复命令断言并加动态遮蔽断言；`test_watchdog_logic.py` 增每 12 轮 desc.sh 与 cleanup_stale_tmp 调用断言

# 2026.09.07.23
## 键值完全化 / 回滚恢复命令按钮 / cleanup_stale_tmp 统一清理
- `scripts/webui.sh` `get_switch_state()`：再增 `install_warn_origin`、`install_warn_lines` 两个键，另输出 `sub_url_value=<SUB_URL 原值>`（非空时）
- `webroot/js/main.js`：`iwInfo` 改由 `install_warn_at/origin/lines/source` 四个独立键直接拼出，键缺失才退 `parseInstallWarn` 兜底；新增 `shSingleQuote()` 与 `#install-warn-fix-restore`「复制恢复命令」按钮（`awk -v v=SUB_URL=<原值> '/^SUB_URL=/{print v; next}{print}'` 写入 `.tmp` 再 `mv` 回 `setting.conf` 并 `service.sh restart`），仅 `sub_url_value` 非空且不等于 `()` 时显示
- `scripts/watchdog.sh`：把两段 30 天清理抽成 `cleanup_stale_tmp()` 函数（`for cs_f in install.warn service.abnormal diag.view`，service.abnormal 仍需 `desc-watchdog-missing` 标记），逐文件写「守护: 清理过期 <名>(超过 30 天)」，本轮有清理时额外写汇总「守护: 清理 N 个过期 tmp 文件」，循环体只留 `cleanup_stale_tmp`
- 回归: `test_diag_view.py` 增 cleanup_stale_tmp 函数/三文件名/汇总日志断言、switches 新键断言、main.js 键值化与恢复命令按钮断言，动态增 `install_warn_origin=1`、`install_warn_lines=129`、`sub_url_value=` 与删除后 origin/lines 键不再输出

# 2026.09.07.22
## switches 独立键 install_warn_source/at / 复制修复命令按钮 / 30 天清理 service.abnormal
- `scripts/webui.sh` `get_switch_state()`：install.warn 存在时额外输出 `install_warn_at=<日期 时间>`（awk `NF>=3`）与 `install_warn_source=<backup|default>` 两个独立键
- `webroot/js/main.js`：明细块优先读 `map.install_warn_at` / `map.install_warn_source`（映射成 备份|默认配置），老版整行格式仍走 `parseInstallWarn` 兜底；`iwInfo` 同时驱动中文行与 `source==默认配置` 的指引块
- 明细块按钮抽进 `.sub-tip-actions` 容器并排：原「复制 SUB_URL 模板」`#install-warn-copy`，新增「复制修复命令」`#install-warn-fix`，复制 `sed -i 's/^SUB_URL=.*/SUB_URL=("你的订阅")/' <module>/setting.conf && <module>/scripts/service.sh restart`
- `webroot/css/styles.css` 增 `.sub-tip-actions { display:flex; flex-wrap:wrap; gap:8px; margin-top:8px }`
- `scripts/watchdog.sh`：在 install.warn 清理块后再加 30 天清理块，仅对含 `desc-watchdog-missing` 的 `tmp/service.abnormal` 生效（`stat -c %Y` 差值 ≥ 2592000 → `rm -f` + `log "i" "守护: 清理过期 service.abnormal(超过 30 天)"`）
- 回归: `test_diag_view.py` 增 switches 独立键 / main.js 键值优先+修复命令按钮 / `.sub-tip-actions` / watchdog service.abnormal 断言，动态断言补 `install_warn_at=2026-12-30 20:10:00`、`install_warn_source=default` 与删除后独立键不再输出

# 2026.09.07.21
## 报告头 install.warn 中文化 / 复制 SUB_URL 模板按钮 / 30 天清理过期 install.warn
- `scripts/collect.sh` 报告信息头的 `install.warn` 行改为中文摘要「回填时间 <日期 时间> / 原有 N 行 → 回填 M 行 / 来源: 备份|默认配置」，原 `conf-restored ...` 行另起一行 `install.warn 原文:` 保留；无文件仍写 `install.warn: 无`
- WebUI 监控页 `install.warn` 明细块（`#diag-install-warn`）追加「复制 SUB_URL 模板」按钮 `#install-warn-copy`，点击调 `copyPlainText('SUB_URL=("")')` 复制到剪贴板并 toast 回显
- `webroot/js/main.js` 抽出通用 `copyPlainText(text)`（clipboard 优先，WebView 不支持时退回 `execCommand("copy")`）
- `scripts/watchdog.sh` 每 2 轮轮转日志后检查 `tmp/install.warn` 的 mtime（`stat -c %Y`），超过 30 天（2592000 秒）即删除并 `log "i" "守护: 清理过期 install.warn(超过 30 天)"`
- 回归: `test_diag_view.py` 增 collect 中文行/原文/来源断言、复制按钮断言、watchdog 30 天清理断言

# 2026.09.07.20
## 回填明细中文化 / 默认回退带去填订阅指引 / switches 动态回归
- `webroot/js/main.js`: 新增 `parseInstallWarn()` 解析 `conf-restored <日期 时间> origin_lines=N lines=M source=backup|default`；明细块改中文行「回填时间: … · 原 N 行 → M 行 · 来源: 备份|默认配置」，原文降为 `.sub-tip-raw` 小字
- `source=default` 时明细块追加 `.sub-tip-guide` 去填订阅指引（复用 `#diag-sub-tip` 文本，左侧橙色竖条）
- `webroot/css/styles.css` 增 `.sub-tip-raw` / `.sub-tip-guide`
- 回归: `test_diag_view.py` 增 `parseInstallWarn` / 中文行 / 指引块 / 样式断言，并加动态断言：沙盒写 `source=default` 的 `tmp/install.warn` → `webui.sh switches` 输出含 `install_warn=` 与 `source=default`，删除后不再输出

# 2026.09.07.19
## 回填明细可点 / 默认回退告警 / 报告头带 install.warn
- WebUI 诊断行的回填提示改为可点 `#install-warn`，点击展开 `#diag-install-warn` 显示 `install.warn` 原文（`conf-restored <时间> origin_lines=<原> lines=<后> source=backup|default`）
- `install.warn` 含 `source=default` 时提示改红色告警「· 上次安装已回退默认配置，请重填订阅」（`.danger-text`），否则仍为「· 上次安装配置曾被回填」
- `scripts/collect.sh` 报告信息头补 `install.warn: <首行>` 与 `setting.conf.broken 前 5 行:`（有坏文件时缩进列出）
- 回归: `test_diag_view.py` 增明细块/可点/告警/样式/collect 报告头断言与动态 `install.warn:` 断言

# 2026.09.07.18
## 内联重启 / 报告头行数 / 安装回填提示
- WebUI 订阅提示块 `#diag-sub-tip` 内加内联「重启服务」按钮 `#sub-restart-action`（`service.sh restart` 后刷新服务状态/诊断结论/开关行，不用跳服务页）
- `scripts/collect.sh` 报告信息头再补 `setting.conf 行数:` 与 `setting.conf 状态: 正常 | 有过坏文件(setting.conf.broken)`
- `customize.sh` 自检回填时写 `tmp/install.warn`（`conf-restored <时间> origin_lines=<原行数> lines=<回填后> source=backup|default`）；`scripts/webui.sh switches` 输出 `install_warn=`；`main.js` 诊断行追加 `· 上次安装配置曾被回填`（`.warn-text`）
- 回归: `test_diag_view.py` 增报告头行数/状态断言与内联按钮/install_warn 断言；`test_manual.py` 增 `tmp/install.warn` 静态+动态断言

# 2026.09.07.17
## 报告头补齐 / 默认兜底 / 订阅指引
- `scripts/diagnose.sh`: 新增 `down_names_now()`（算已启用且未运行的服务名，`pidof` + 完整路径兜底）；无参全量报告头增 `缺失服务(已启用未运行)` 与 `mihomo 订阅` 两行
- `scripts/collect.sh`: 报告信息头段增 `缺失服务:` 与 `mihomo 订阅:` 两行（`SAM-report-*.txt` 抬头的 20 行内即可见）
- `customize.sh`: 安装时先留一份 `setting.conf.default`；自检发现损坏先把坏文件存成 `setting.conf.broken` 再回填；无有效备份时回退包内默认配置并 `ui_print` 写明
- WebUI 监控页诊断行: 订阅空时显示「订阅: 空(mihomo 无法启动，点这里看填法)」，点击展开 `#diag-sub-tip` 指引（改 `setting.conf` 的 `SUB_URL` 后点服务页「重启服务」）；新增 `.sub-tip` / `.clickable` 样式
- 回归: `test_diag_view.py` 增报告头/提示块静态断言 + collect 报告头动态断言；`test_manual.py` 增 `.default` / `.broken` 留证断言

# 2026.09.07.16
## 安装收尾自检 / WebUI 订阅提示 / 诊断单列缺失服务
- `customize.sh` 安装收尾新增 `setting.conf` 行数自检：`setting_line_count()` 统计行数，小于 20 行时按 `ls -1dt /data/adb/SAM-backup/*/` 倒序找最新一份 `>=20` 行的备份回填，并 `ui_print` 打印「已从备份回填: <路径> (N 行)」或「无有效备份可回填」；末尾统一打印 `📄 setting.conf: N 行`
- `scripts/webui.sh` `get_switch_state` 增 `sub_url=empty|set`（读 `setting.conf` 的 `^SUB_URL=`，`()`/空 视为 empty）；`webroot/js/main.js` `updateSwitchState` 在诊断行追加「订阅: 空(mihomo 无法启动)」（`.warn-text` 橙色高亮）/「已配置」
- `scripts/diagnose.sh`: `--view` 增两键 `services_down_names`（缺失服务名，无则 `none`）与 `mihomo_sub`（`empty|set`）；诊断报告段新增 `缺失服务` 与 `mihomo 订阅`（空时写「未填写(SUB_URL 为空) → mihomo 无法启动」）两行
- `webroot/css/styles.css` 增 `.warn-text`；回归: `test_diag_view.py` 键集扩到 17 键 + 订阅提示断言，`test_manual.py` 加 `setting.conf` 1 行 + 有效备份回填的动态自检回归

# 2026.09.07.15
## 正常态结论 + 宿主进程兼容
- `scripts/diagnose.sh` `diag_conclusion`: 新增正常态优先分支 —— state=running 且已启用服务无缺失且守护存活时直接给「服务与守护(watchdog)都在运行，已启用服务无缺失：当前正常，无需处理。」，不再掉进兜底句或被历史 `start_fail` 计数拽去「倾向启动失败」（mihomo 补起来之后结论仍像在报错的问题）
- `tools/test_diag_view.py`: 加正常态纯函数断言（down=0 且带 start_fail=5 仍给正常结论）；服务禁用断言兼容宿主 mihomo 真在跑（设备与本环境共享 `/proc`）

# 2026.09.07.14
## 修复: 安装时 setting.conf 被压成一行 / 缺失服务结论点明原因
- `customize.sh` `modify_setting`: 旧实现未锚定 `^键=`，`HOST_METHOD` 同时命中注释行 `# true 时默认走 HOST_METHOD=dns` 与赋值行，`line_number` 变成两行号，`sed "${line_number}c ..."` 被拆成多条命令，129 行 `setting.conf` 安装后被压成最后一步那行（只剩 `SMARTDNS_DUALSTACK=true`），订阅/端口/开关全部丢；现改为 `grep -m1 "^键="` 取值、`grep -n "^键=" | head -n 1 | cut -d: -f1` 取单个行号、行号缺失直接 return、awk 整行替换（缺 awk 回退转义 sed）
- `scripts/diagnose.sh`: `diag_conclusion` 增第 10 参（缺失服务名）与第 11 参（`SUB_URL` 原值）。running + 守护存活 + 缺失时：若缺 mihomo 且 `SUB_URL` 为空/`()`，第一行结论直接写「mihomo 已启用却未填写订阅地址(SUB_URL 为空)：守护每轮重试都起不来，补不上」；多服务缺失写「其中 mihomo 未填写订阅地址」，其余情形结论带上缺失服务名；`--view` 与 `auto-stop` 结论同步
- 回归: `tools/test_manual.py` 加 customize `modify_setting` 全键链动态回归（行数不变 + `HOST_METHOD`/`SUB_URL` 保留）；`tools/test_diag_view.py` 加 `diag_conclusion` 四档纯函数断言

# 2026.09.07.13
## 守护缺失事件与维护快捷入口
- `scripts/update/desc.sh`: 守护缺失事件行带诊断结论 —— 先落 `service.abnormal` 再跑 `diagnose.sh --view` 取 `conclusion=`，写入 `[SERVICE-EVENT] desc: watchdog missing down=<缺失服务> conclusion=<带前缀结论>`；取不到结论时退回 `desc: watchdog missing down=<缺失服务>`
- WebUI 服务页新增「维护」卡: `manual-resume-action`(恢复运行) / `manual-activate-action`(激活) / `manual-uninstall-action`(立即卸载，5 秒内双击确认)，分别调 `webui.sh manual resume|activate|uninstall`，完成后刷新服务状态与诊断结论
- `uninstall.sh` 换上游版: 新增 `sh uninstall.sh now` 立即卸载入口(走 `manual.sh uninstall`)；卸载前 `backup.sh save`，BACKUP_CONF=true 时备份失败中止；`ad.sh recovery` 失败保留 `SAM-ad-hold.list` 并中止；叠挂摘除上限 8 层；同步清理 `SAM-activate.sh` / `SAM-activate.log` / `SAM.previous` / `SAM.rejected.*` / `SAM.old.*`；移除旧 `/sdcard/Mihomo配置.yaml` 备份与后台 `&` 卸载
- 回归: `tools/test_manual.py` 增 uninstall 对齐 / WebUI 维护卡 / desc 事件结论断言，`tools/test_diag_view.py` 断言事件行含 `down=` 与 `conclusion=`

# 2026.09.07.12
## 上游 install/recovery 流程移植
- `scripts/manual.sh`（上游同源）: `activate` / `autoactivate` / `repair` / `resume` / `start` / `stop` / `restart` / `uninstall` / `status` / `install <zip>`，免重启激活与卸载、zip 成员路径穿越校验、卸载前备份
- `scripts/run.sh`: root 直通、非 root 时参数逐行落盘走 `--args-file` 提权(避免 su -c 二次解释订阅链接里的 &)，按 su/ksu/apd 顺序
- `scripts/agh_reset.sh` + `etc/AdGuardHome/AdGuardHome.template.yaml`: 备份后按模板重置 AGH 配置并按 setting.conf 重写，校验失败自动回滚
- `action.sh` 换成上游版: `sh action.sh resume|activate|repair|uninstall|start|stop|restart|status` 非交互入口 + 音量键 5 项菜单（启动停止 / 恢复运行 / 激活 / 更新 / 立即卸载）
- `customize.sh`: 安装时把 manual.sh 复制到 `/data/adb/SAM-activate.sh` 作模块外恢复入口，安装完成后延迟 `autoactivate` 自动免重启激活，日志落 `/data/adb/SAM-activate.log`
- `webui.sh` 新增 `manual <子命令>` 与 `aghreset` 转发分支
- `pack_module.py` 必需清单登记 manual.sh / run.sh / agh_reset.sh
## 监控页诊断
- `service.abnormal` 为 `desc-watchdog-missing*` 时，`--view` 结论行自动加 `[最近有守护缺失]` 前缀
- `desc.sh` 守护恢复存活时清掉自己写的缺失标记（不动其它来源标记）
- 新增 `tools/test_manual.py`（含沙盒实跑 manual 无参/status/install 缺参/run.sh 直通）；CI 增至 18 套

# 2026.09.07.11
## 新增能力
- 监控页「上次报告」可点: 点击直接调 `collect head` 看那份报告的摘要，样式加下划线点线提示可点
- `desc.sh` 异常标记带缺失服务名: `service.abnormal` 写成 `desc-watchdog-missing <时间> down=[mihomo]`(无缺服务写 none)
- `diagnose.sh --view` 多输出 `abnormal=` 键(读 service.abnormal 首行，缺失写 none)，监控页诊断行显示「· 异常: ...」
- `diag_view` 进程兜底匹配收紧: 服务改匹配 `${MODULE_PATH}/bin/<服务>`、守护改匹配 `${MODULE_PATH}/scripts/watchdog.sh`、wifi.monitor/supervisor 同样走路径，不再用 `pgrep -f mihomo` 这种宽匹配误判
- `tools/test_diag_view.py` 扩展: abnormal 键、上次报告 data-report 与点击绑定、异常标记 down= 断言

# 2026.09.07.10
## 新增能力
- `collect.sh head <报告名> [行数] [key]` 第三参数: `key` 时只回关键行(结论/SERVICE-EVENT/ERROR/service.state/service.abnormal/watchdog/conclusion)，手机端一眼定位
- 监控页摘要框加「只看关键行」勾选: 勾上后重读当前报告带 `40 key`，取消同理；已打开过报告时切换立即重渲染
- `desc.sh` 守护缺失时同步刷新 `tmp/diag.view` 诊断缓存(调 `diagnose.sh --view`)，WebUI 进页面就能看到这次缺失的结论
- `tools/test_diag_view.py` 扩展: 断言 key 过滤正则与勾选联动、head key 行全部命中关键行、desc 缺失后缓存刷新

# 2026.09.07.9
## 新增能力
- `collect.sh head <报告名> [行数]` 子命令: 输出报告前 N 行(默认 40、上限 400)；只接受 `SAM-report-*.txt` 且字符集 `[A-Za-z0-9._-]`，其余回「非法报告名」，不存在回「报告不存在」
- 监控页报告历史可点开看摘要: 历史行变为 `.report-item` 可点，点了调 `collect head` 把前 40 行写进 `#diag-report-head` 摘要框(等宽 11px、可滚动)
- `desc.sh` 守护缺失且 running 时给 `service.abnormal` 打标记 `desc-watchdog-missing <时间>`，`diagnose.sh` / `collect.sh` 的 service.abnormal 段可直接看到这次缺失
- `tools/test_diag_view.py` 扩展: 断言 head 子命令(40 行/5 行/非法名/不存在)、摘要框与点击绑定、`service.abnormal` 标记

# 2026.09.07.8
## 新增能力
- `collect.sh recent [N]` 子命令: 输出最近 N 份报告(默认 3，上限 10)，每份一行 `name|size|mtime`，无报告回「暂无报告」
- 监控页诊断卡新增可折叠「报告历史」: `<details>` 里列最近 3 份报告的名字 / 字节数 / 时间，初始化与每次「取证」后刷新
- `desc.sh` 守护缺失自愈: 描述刷新时若 watchdog 不在且 `tmp/service.state` 为 running，写一条 `[SERVICE-EVENT] desc: watchdog missing`，再触发拉起——有 supervisor 就拉 watchdog，没有就拉 supervisor；停止态不拉起；`SAM_DESC_NO_SPAWN=1` 时只记事件不拉起
- `tools/test_diag_view.py` 扩展: 断言 recent 子命令与折叠列表、desc 缺失事件(CI 无宿主 watchdog 路径)与 SAM_DESC_NO_SPAWN 守卫；宿主已有 watchdog 时改断言存活分支

# 2026.09.07.7
## 新增能力
- `collect.sh last` 子命令: 输出最新一份报告的 `path=` / `name=` / `size=` / `mtime=`(key=value)，无报告时回「暂无报告」
- 监控页诊断卡新增「上次报告」行: 进页面与每次「取证」完成后自动刷新，显示文件名 / 字节数 / 生成时间
- `desc.sh` 守护段三态: `[存活]` / `[存活·缺服务]`(有服务停止且 watchdog 在跑) / `[缺失]`
- `tools/test_diag_view.py` 扩展: 断言 collect last 空目录提示与生成报告后的 name/size/path，desc 三态，监控页上次报告行与 updateCollectLast()

# 2026.09.07.6
## 新增能力
- 诊断结论缓存: `diagnose.sh --view` 输出后把同一份 key=value 落盘到 `tmp/diag.view`，并多输出一行 `view_at=<epoch>`
- `webui.sh diagcached` 只读缓存分支: 缓存存在则原样返回，缺失时回 `state=unknown` + `conclusion=暂无缓存结论`
- 监控页诊断卡秒开: 进页面先 `webui.sh diagcached` 显示上次结论（前缀 `[缓存 Ns]`），随后后台再跑一次实时 `diagview` 覆盖
- `tools/test_diag_view.py` 扩展: 断言缓存落盘 `tmp/diag.view`、`view_at`、`diagcached` 返回与 `--view` 结论一致、main.js 先缓存后实时

# 2026.09.07.5
## 新增能力
- 监控页诊断卡补「取证」按钮: 一键跑 `collect.sh share`，生成报告并把副本导到 `/sdcard/Download`，导出路径直接显示在卡片上
- 监控页诊断卡补「复制」按钮: 复制「结论 + IPv6 阻断/心跳/服务停止/未启用」整段文本，优先 `navigator.clipboard`，WebView 不支持时退回 `execCommand("copy")`
- 模块描述新增 `🩺守护: [存活]/[缺失]` 段，按 `pgrep -f SCRIPTS_PATH/watchdog.sh` 判定，KernelSU 模块页一眼看出守护是否在跑
- `tools/test_diag_view.py` 扩展: 断言取证/复制按钮与函数、`collect share` 调用、`navigator.clipboard`、`execCommand` 回退，并在沙盒实跑 `desc.sh` 验证 `🩺守护` 段落盘

# 2026.09.07.4
## 新增能力
- 诊断结论上监控页: `diagnose.sh --view [秒]` 轻量模式只输出 `key=value` 结论集(状态/服务停止数/守护存活/心跳年龄/boot_count 对比/启动失败次数/WiFi 黑名单停止次数/同类进程存活/IPv6 阻断计数与增量/结论首行)，不打印全量报告
- `webui.sh diagview [秒]` 转发分支: 供 WebUI 监控页直接消费
- 监控页新增「诊断」卡片: 运行开关概览(`switch-state`)、结论行、IPv6 DNS 阻断累计/增量/心跳/服务停止数，带「刷新」与「采样」两个按钮(采样按 15 秒跑 `--view 15`)
- 监控页初始化自动拉取一次诊断结论与开关概览，不再需要手动触发
- `diag_view` 把开关为 false 的服务算作 `services_disabled`，不再混进 `services_down`；结论新增「守护存活但已启用服务缺失」分支
- 新增 `tools/test_diag_view.py`: 静态断言 + 沙盒实跑 `--view`/`--view 3`/禁用服务统计；CI 增至 17 套

# 2026.09.07.3
## 新增能力
- 只读诊断 `diagnose.sh`: 模块目录/软链/关键命令/DNS 链路/服务状态/规则/日志一次采集，全程只读不改配置不动 iptables
- `--auto-stop` 自动停止分析: 输出 service.state、boot_count、watchdog 心跳、各服务 PID/oom_score_adj/cgroup 与结论倾向
- `--watch <秒>` 采样模式: 观察 IPv6 阻断计数增量
- 一键取证 `collect.sh`: 同一时刻收集 module.log 三代、tmp 取证文件与 diagnose 全量输出，写入 `/data/adb/SAM-debug/SAM-report-<时间>.txt`，保留最近 10 份，支持 `share` 导出与 `list` 查看
- `webui.sh diagnose <参数>` / `webui.sh collect <参数>` 转发分支
- 诊断里的恢复提示指向 `service.sh start`（不再引用未移植的 manual.sh）
- 新增 `tools/test_diagnose.py`: 沙盒实跑全量诊断 / `--auto-stop` / 报告生成 / 报告列表；CI 增至 16 套

# 2026.09.07.2
## 新增能力
- 配置读写 API `setting_api.sh`: `get` / `set KEY=VALUE...` / `setarr KEY 值...` / `apply` / `cron get|set` / `logview` / `clearlog`，事务写入(任一键非法整体回滚)、写前清洗 BOM/CRLF、写后 mksh 语法自检、只替换目标行保留注释与顺序
- WebUI 转发分支 `webui.sh config <子命令>` 与 `webui.sh backup <子命令>`
- 配置备份 `backup.sh`: `/data/adb/SAM-backup/<时间戳>/` 备份 setting.conf/三服务配置/黑白名单/hosts/定时任务/广告保留清单，带 `.complete` 标记，最多保留 5 份，restore 前先拍当前快照
- 每日自动备份: `BACKUP_CONF=true` 时守护循环每天跑一次 `backup.sh save`，失败 1 小时重试
## 优化
- WiFi 黑名单落地: `service.sh start` 先查当前 SSID，命中黑名单写 `stopped-by-wifi` 并跳过启动；WiFi 状态未知时保持原状态不盲启
- 网络刷新落地: `refresh_network`(开关一次飞行模式) + `NETWORK_REFRESH` 开关，自动刷新 10 分钟节流，`force` 立即刷新
- 服务互斥锁: `service.sh start/stop/restart/reload` 与 watchdog 守护循环共用 `service` 目录锁，reload 前主动释放避免自锁
- 新增 `tools/test_config_api.py`(真实沙盒: get/set/setarr/非法值拒绝/批量回滚/备份 `.complete`)；CI 增至 15 套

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