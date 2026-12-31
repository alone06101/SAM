import { fullScreen, exec, toast } from './kernelsu.js'

const module_path = "/data/adb/modules/SAM"
const scripts_path = "/data/adb/modules/SAM/scripts"

// 获取服务状态
function getServiceStatus(id, status) {
    const control = document.getElementById(id);    
    control.innerHTML = status;
    if ( status == "已运行" || status == "已挂载" || status == "DNS重写" ) {  
        control.classList.remove('status-inactive');
        control.classList.add('status-active');
    } else {
        control.classList.remove('status-active');
        control.classList.add('status-inactive');
    }
}

// 更新服务状态
async function updateServiceStatus() {    
    // SmartDNS 状态
    var smartdns_status = await exec(`su -c "${scripts_path}/webui.sh status smartdns"`);
    getServiceStatus("smartdns-status",smartdns_status.stdout);
        
    // AdGuardHome 状态
    var agh_status = await exec(`su -c "${scripts_path}/webui.sh status AdGuardHome"`);
    getServiceStatus("agh-status",agh_status.stdout);
           
    // Mihomo 状态
    var mihomo_status = await exec(`su -c "${scripts_path}/webui.sh status mihomo"`);
    getServiceStatus("mihomo-status",mihomo_status.stdout);
       
    // Host 状态
    var host_mount_status = await exec(`su -c "${scripts_path}/webui.sh mount"`);
    getServiceStatus("host-mount-status",host_mount_status.stdout);
    
    const host_mount_action = document.getElementById("host-mount-action");    
    if ( host_mount_status.stdout == "DNS重写" ) {
        host_mount_action.classList.add('disable');
        host_mount_action.textContent = "DNS重写";
    } else if ( host_mount_status.stdout == "已挂载" ) {    
        host_mount_action.classList.add('disable');
        host_mount_action.textContent = "禁用";
    } else {
        host_mount_action.classList.remove('disable');
        host_mount_action.textContent = "启用";
    }
    
    updateMonitorStatus("wifi","wifi-monitor-status","wifi-monitor-action","wifi-monitor-pid");
    updateMonitorStatus("host","host-monitor-status","host-monitor-action","host-monitor-pid");
    updateMonitorStatus("module","module-monitor-status","module-monitor-action","module-monitor-pid");
    updateMonitorStatus("watchdog","watchdog-monitor-status","watchdog-monitor-action","watchdog-monitor-pid");
    updateMonitorStatus("supervisor","supervisor-monitor-status","supervisor-monitor-action","supervisor-monitor-pid");
    
   updateServiceStatus();
}

// 监控项说明
function monitorDesc(value) {
    if ( value == "module" ) return " | 监听模块开关，模块启用则运行程序，模块禁用则停止程序";
    if ( value == "wifi" ) return " | 监听已连接WIFI，监听到WIFI在黑名单内则停止服务，反之则启动";
    if ( value == "watchdog" ) return " | 每 5 秒自检：服务掉线拉起、规则重建、日志轮转、配置变化重载";
    if ( value == "supervisor" ) return " | 每 30 秒确认守护循环存活，守护丢失时重新拉起";
    return " | 监听 hosts 文件，修改文件实时生效";
}

// 更新监控状态
async function updateMonitorStatus(value, status, action, showPid) {
    var monitor = await exec(`su -c "${scripts_path}/webui.sh monitor ${value}"`);    
    const monitor_status = document.getElementById(status);
    const monitor_action = document.getElementById(action);
    if ( monitor.stdout == "已运行" ) {
        var pid = await exec(`su -c "${scripts_path}/webui.sh pid ${value}"`);
        document.getElementById(showPid).innerHTML = "PID: " + pid.stdout + monitorDesc(value);
        monitor_status.innerHTML = "已运行";
        monitor_status.classList.remove('status-inactive');
        monitor_status.classList.add('status-active')
        monitor_action.classList.add('disable');
        monitor_action.textContent = "禁用";
    } else {  
        document.getElementById(showPid).innerHTML = "PID: null" + monitorDesc(value);
        monitor_status.innerHTML = "未运行";
        monitor_status.classList.remove('status-active');
        monitor_status.classList.add('status-inactive');
        monitor_action.classList.remove('disable');
        monitor_action.textContent = "启用";
    }
    // 守护/监督由自动机制维护，按钮只显示状态
    if ( value == "watchdog" || value == "supervisor" ) {
        monitor_action.classList.add('disable');
        monitor_action.textContent = "自动";
    }
}


// 页面导航功能
function pageNavigation() {
    const navItems = document.querySelectorAll('.nav-item');
    const pages = document.querySelectorAll('.page');
    
    navItems.forEach(item => {
        item.addEventListener('click', function() {
            const targetPageId = this.getAttribute('data-page');
            
            // 更新导航状态
            navItems.forEach(nav => nav.classList.remove('active'));
            this.classList.add('active');
            
            // 更新页面显示
            pages.forEach(page => {
                page.classList.remove('active');
                if (page.id === targetPageId) {
                    page.classList.add('active');
                }
            });
        });
    });
}

// 服务控制功能
async function serviceControls(text, cmd) {
    toast(`正在${text}，请稍等......`);
    exec(`su -c "${scripts_path}/service.sh ${cmd}"`)
    updateServiceStatus();
    var outNumber = await exec(`su -c "${scripts_path}/webui.sh process"`);
    var serNumber = await exec(`su -c "${scripts_path}/webui.sh service"`);
    if ( outNumber.stdout < serNumber.stdout && ( cmd == "start" || cmd == "restart" )) {
        showToast(text+"失败");
    } else if ( outNumber.stdout == serNumber.stdout && ( cmd == "start" || cmd == "restart" )) {
        showToast(text+"成功");
    } else if ( outNumber.stdout > 0 && cmd == "stop" ) {
        showToast(text+"失败");
    } else if ( outNumber.stdout == 0 && cmd == "stop" ) {
        showToast(text+"成功");
    }
}

// 挂载控制
async function mountControls(){
    const hostMountStatus = document.getElementById("host-mount-status");
    var host_mount_status = await exec(`su -c "${scripts_path}/webui.sh mount"`);
    if ( host_mount_status.stdout == "DNS重写" ) {
        showToast("当前为 DNS 重写模式(HOST_METHOD=dns)，不挂载 hosts");
        return;
    }
    if ( host_mount_status.stdout == "已挂载" ) {
        // 切换到禁用
        hostMountStatus.classList.remove('status-active');
        hostMountStatus.classList.add('status-inactive');
        exec('su -c "umount /system/etc/hosts"');
        showToast(`Host 未挂载`);
    } else {
        // 切换到启用
        hostMountStatus.classList.remove('status-inactive');
        hostMountStatus.classList.add('status-active');
        exec(`su -c "mount ${module_path}/etc/hosts /system/etc/hosts"`);
        showToast(`Host 已挂载`);
    }
    updateServiceStatus();
}

// 监控控制
async function monitorControls(text) {
    var pid_status = await exec(`su -c "${scripts_path}/webui.sh monitor ${text}"`);
    if ( pid_status.stdout == "已运行" ) {
        exec(`su -c "${scripts_path}/webui.sh kill ${text}"`);
        showToast(text == "module" ? "模块未监控" : text == "wifi" ? "WIFI未监控" : "host未监控");
    } else {
        exec(`su -c "${scripts_path}/webui.sh start ${text}"`);
        showToast(text == "module" ? "模块已监控" : text == "wifi" ? "WIFI已监控" : "host已监控");
    }
    updateServiceStatus();
}

(async () => {
    // 全屏    
    fullScreen(true);
    
    // 消息提示功能
    const toast = document.getElementById('toast');
    window.showToast = function(message) {
        toast.textContent = message;
        toast.classList.add('show');
        setTimeout(() => toast.classList.remove('show'), 2000);
    };
    
    // 更新服务状态
    updateServiceStatus();
    
    // 更新监控状态
    updateMonitorStatus();
    
    // 页面导航
    pageNavigation();
    
    // 启动点击事件
    const startBtn = document.querySelector('.start-service');
    startBtn.addEventListener('click', () => {
        serviceControls("启动","start");
    });
    
    // 停止点击事件
    const stopBtn = document.querySelector('.stop-service');
    stopBtn.addEventListener('click', () => {
        serviceControls("停止","stop");
    });
    
    // 重启点击事件
    const restartBtn = document.querySelector('.restart-service');
    restartBtn.addEventListener('click', () => {      
        serviceControls("重启","restart");
    });
    
    // host 挂载按钮点击事件
    const hostMountAction = document.getElementById("host-mount-action");
    hostMountAction.addEventListener('click', () => {
        mountControls();
    });
    
    // 模块目录监控点击事件
    const module_monitor_action = document.getElementById("module-monitor-action");
    module_monitor_action.addEventListener('click', () => {
        monitorControls("module");
    });
     
    // hosts文件监控点击事件   
    const host_monitor_action = document.getElementById("host-monitor-action");
    host_monitor_action.addEventListener('click', () => {
        monitorControls("host");
    });
    
    // wifi监控点击事件   
    const wifi_monitor_action = document.getElementById("wifi-monitor-action");
    wifi_monitor_action.addEventListener('click', () => {
        monitorControls("wifi");
    });

    // 守护/监督按钮：只提示由自动机制维护
    ["watchdog-monitor-action","supervisor-monitor-action"].forEach((id) => {
        const btn = document.getElementById(id);
        if (btn) {
            btn.addEventListener('click', () => {
                showToast("守护由自动机制维护（supervisor / init），无需手动开关");
            });
        }
    });

    // 诊断区：刷新结论(不采样) / 采样 15s 看 IPv6 阻断增量
    const diagViewBtn = document.getElementById("diag-view-action");
    if (diagViewBtn) {
        diagViewBtn.addEventListener('click', () => {
            updateDiagView();
            updateSwitchState();
        });
    }
    const diagWatchBtn = document.getElementById("diag-watch-action");
    if (diagWatchBtn) {
        diagWatchBtn.addEventListener('click', () => {
            showToast("采样 15 秒，请稍等......");
            updateDiagView(15);
        });
    }
    const diagCollectBtn = document.getElementById("diag-collect-action");
    if (diagCollectBtn) {
        diagCollectBtn.addEventListener('click', () => {
            collectDiagnose();
        });
    }
    const diagLastBox = document.getElementById("diag-collect-last");
    if (diagLastBox) {
        diagLastBox.addEventListener('click', () => {
            const name = diagLastBox.getAttribute("data-report");
            if (name) showReportHead(name);
        });
    }
    const diagCopyBtn = document.getElementById("diag-copy-action");
    if (diagCopyBtn) {
        diagCopyBtn.addEventListener('click', () => {
            copyDiagConclusion();
        });
    }
    // 免重启维护(manual.sh): 恢复运行 / 激活 / 立即卸载(破坏性动作双击确认)
    function bindManualAction(id, cmd, label, confirmTwice) {
        const btn = document.getElementById(id);
        if (!btn) return;
        let armedAt = 0;
        btn.addEventListener('click', () => {
            if (confirmTwice) {
                const now = Date.now();
                if (now - armedAt > 5000) {
                    armedAt = now;
                    btn.textContent = "再点确认";
                    showToast("5 秒内再点一次执行" + label);
                    setTimeout(() => { btn.textContent = label; armedAt = 0; }, 5000);
                    return;
                }
                armedAt = 0;
                btn.textContent = label;
            }
            manualAction(cmd, label);
        });
    }
    // 订阅提示块里的内联「重启服务」: 改完 SUB_URL 保存后不用跳服务页
    const subRestartBtn = document.getElementById("sub-restart-action");
    if (subRestartBtn) {
        subRestartBtn.addEventListener('click', async () => {
            showToast("正在重启服务......");
            try {
                await exec(`su -c "${scripts_path}/service.sh restart"`);
                showToast("重启完成");
            } catch (e) {
                showToast("重启失败");
            }
            updateServiceStatus();
            updateDiagView();
            updateSwitchState();
        });
    }
    bindManualAction("manual-resume-action", "resume", "恢复运行", false);
    bindManualAction("manual-activate-action", "activate", "激活", false);
    bindManualAction("manual-uninstall-action", "uninstall", "立即卸载", true);
    updateDiagView(null, true);   // 先用 tmp/diag.view 缓存秒开
    updateDiagView();             // 再实时刷新一次
    updateCollectLast();          // 上次取证报告信息
    updateCollectHistory();       // 报告历史(最近 3 份)
    bindReportFilter();           // 「只看关键行」勾选联动
    
})().catch((err) => 'null')

// ===== 配置键镜像(与 setting.conf / scripts/setting.sh / scripts/webui.sh / customize.sh 一致) =====
// 五处键集合必须完全一致，新增配置键时同步改动，测试 tools/test_setting_keys.py 会校验
export const SETTING_KEYS = [
    "SMARTDNS_ENABLE", "AGH_ENABLE", "AGH_DNS_PORT", "BLOCK_IPV6_DNS",
    "MIHOMO_ENABLE", "MIHOMO_IPV6", "MIHOMO_DNS_PORT", "MIHOMO_DNS_MODE",
    "TUN_DEVICE", "IP_IPTABLES", "HOST_ENABLE", "HOST_METHOD",
    "CRONTAB_ENABLE", "MODULE_DNS_MODE", "BYPASS_ENABLE", "LAN_ACCESS",
    "NETWORK_REFRESH", "AD_BLOCK_ENABLE", "SMARTDNS_RESPONSE_MODE",
    "SMARTDNS_SPEED_CHECK", "SMARTDNS_TTL_MIN", "SMARTDNS_DUALSTACK",
    "BACKUP_CONF", "EXCLUDE_NODE", "SUB_URL", "ENABLE_WHITELIST",
    "WHITELIST_MODE", "BLACKLIST_WIFI"
];

// 运行开关概览(直通 / 局域网 / IPv6 DNS 阻断)，元素不存在时跳过
async function updateSwitchState() {
    const box = document.getElementById("switch-state");
    if (!box) return;
    const out = await exec(`su -c "${scripts_path}/webui.sh switches"`);
    const map = {};
    (out.stdout || "").split("\n").forEach(line => {
        const sep = line.indexOf("=");
        if (sep > 0) map[line.slice(0, sep).trim()] = line.slice(sep + 1).trim();
    });
    const subEmpty = map.sub_url === "empty";
    const subMaskTitle = (map.sub_url === "set" && map.sub_url_value)
        ? String(map.sub_url_value).replace(/"/g, "&quot;") : "";
    const subText = subEmpty
        ? '<span class="warn-text">空(mihomo 无法启动，点这里看填法)<\/span>'
        : (map.sub_url === "set"
            ? '<span class="sub-url-mask" title="' + subMaskTitle + '">已配置<\/span>'
            : "-");
    box.innerHTML = "直通: " + (map.bypass || "-") +
        " · 局域网: " + (map.lan || "-") +
        " · IPv6DNS: " + (map.block_ipv6_dns || "-") +
        " · 订阅: " + subText;
    if (map.install_warn) {
        const iwDefault = map.install_warn.indexOf("source=default") >= 0;
        const iwLabel = iwDefault
            ? "· 上次安装已回退默认配置，请重填订阅"
            : "· 上次安装配置曾被回填";
        box.innerHTML += ' <span id="install-warn" class="warn-text clickable' +
            (iwDefault ? " danger-text" : "") + '">' + iwLabel + '</span>';
    }
    const subTipBox = document.getElementById("diag-sub-tip");
    if (subTipBox) {
        box.classList.toggle("clickable", subEmpty);
        box.onclick = subEmpty ? () => subTipBox.classList.toggle("show") : null;
        if (!subEmpty) subTipBox.classList.remove("show");
    }
    // install.warn 明细: 点诊断行的回填提示展开原行数/回填行数/来源/时间
    const iwBox = document.getElementById("diag-install-warn");
    const iwSpan = document.getElementById("install-warn");
    if (iwBox && iwSpan) {
        iwBox.textContent = "";
        const iwParsed = parseInstallWarn(map.install_warn);
        // switches 独立键齐全时完全键值化，parseInstallWarn 只做老设备兜底
        const iwSourceByKey = map.install_warn_source === "default" ? "默认配置"
            : (map.install_warn_source === "backup" ? "备份" : "");
        const iwInfo = (iwParsed || map.install_warn_at || iwSourceByKey)
            ? { at: map.install_warn_at || (iwParsed ? iwParsed.at : "-"),
                origin: map.install_warn_origin || (iwParsed ? iwParsed.origin : "-"),
                lines: map.install_warn_lines || (iwParsed ? iwParsed.lines : "-"),
                source: iwSourceByKey || (iwParsed ? iwParsed.source : "-") }
            : null;
        const iwLine = document.createElement("div");
        iwLine.textContent = iwInfo
            ? ("回填时间: " + iwInfo.at + " · 原 " + iwInfo.origin + " 行 → " +
               iwInfo.lines + " 行 · 来源: " + iwInfo.source)
            : ("install.warn: " + map.install_warn);
        iwBox.appendChild(iwLine);
        const iwRaw = document.createElement("div");
        iwRaw.className = "sub-tip-raw";
        iwRaw.textContent = "原行: " + map.install_warn;
        iwBox.appendChild(iwRaw);
        if (iwInfo && iwInfo.source === "默认配置") {
            const subTipEl = document.getElementById("diag-sub-tip");
            const iwGuide = document.createElement("div");
            iwGuide.className = "sub-tip-guide";
            iwGuide.textContent = subTipEl ? subTipEl.textContent : "订阅为空时 mihomo 无法启动：编辑 setting.conf 的 SUB_URL 后重启服务";
            iwBox.appendChild(iwGuide);
        }
        // 明细动作: 复制模板 + 复制修复命令并排
        const iwActions = document.createElement("div");
        iwActions.className = "sub-tip-actions";
        // 复制 SUB_URL 模板: 一键把 "SUB_URL=("")" 放进剪贴板，用户粘贴进 setting.conf 再填地址
        const iwCopy = document.createElement("button");
        iwCopy.id = "install-warn-copy";
        iwCopy.className = "action-btn toggle-btn enable";
        iwCopy.textContent = "复制 SUB_URL 模板";
        iwCopy.onclick = async (ev) => {
            if (ev && ev.stopPropagation) ev.stopPropagation();
            const tpl = 'SUB_URL=("")';
            const copied = await copyPlainText(tpl);
            showToast(copied ? ("已复制: " + tpl) : ("复制失败，请手动写入 " + tpl));
        };
        iwActions.appendChild(iwCopy);
        // 复制修复命令: 一行 sed 替换 SUB_URL 后重启服务
        const iwFix = document.createElement("button");
        iwFix.id = "install-warn-fix";
        iwFix.className = "action-btn toggle-btn enable";
        iwFix.textContent = "复制修复命令";
        iwFix.onclick = async (ev) => {
            if (ev && ev.stopPropagation) ev.stopPropagation();
            const fixCmd = `sed -i 's/^SUB_URL=.*/SUB_URL=("你的订阅")/' ${module_path}/setting.conf && ${scripts_path}/service.sh restart`;
            const copied = await copyPlainText(fixCmd);
            showToast(copied ? "修复命令已复制：改掉订阅地址后到终端执行" : "复制失败，请手写修复命令");
        };
        iwActions.appendChild(iwFix);
        // 复制恢复命令: 用当前 SUB_URL 原值拼 awk 一行，误改后可回滚
        const restoreRaw = (map.sub_url_value || "").trim();
        if (restoreRaw && restoreRaw !== "()") {
            const iwFixRestore = document.createElement("button");
            iwFixRestore.id = "install-warn-fix-restore";
            iwFixRestore.className = "action-btn toggle-btn enable";
            iwFixRestore.textContent = "复制恢复命令";
            iwFixRestore.onclick = async (ev) => {
                if (ev && ev.stopPropagation) ev.stopPropagation();
                // 从最新一份配置备份里取原 SUB_URL 整行写回，命令里不出现订阅内容
                const restoreCmd = `b=$(ls -1dt /data/adb/SAM-backup/*/setting.conf 2>/dev/null | head -n 1); [ -f "$b" ] && awk -v v="$(grep -m1 '^SUB_URL=' "$b")" '/^SUB_URL=/{print v; next}{print}' ${module_path}/setting.conf > ${module_path}/setting.conf.tmp && mv ${module_path}/setting.conf.tmp ${module_path}/setting.conf && ${scripts_path}/service.sh restart`;
                const copied = await copyPlainText(restoreCmd);
                showToast(copied ? "恢复命令已复制：执行后回到原订阅" : "复制失败，请手写恢复命令");
            };
            iwActions.appendChild(iwFixRestore);
        }
        iwBox.appendChild(iwActions);
        iwSpan.onclick = (ev) => {
            if (ev && ev.stopPropagation) ev.stopPropagation();
            iwBox.classList.toggle("show");
        };
    } else if (iwBox) {
        iwBox.classList.remove("show");
    }
}

// 监控页诊断结论: fromCache=true 时只读 tmp/diag.view 缓存(webui.sh diagcached)，否则实时跑 --view
async function updateDiagView(watchSec, fromCache) {
    const cbox = document.getElementById("diag-conclusion");
    const v6box = document.getElementById("diag-v6");
    if (!cbox && !v6box) return;
    const suffix = watchSec ? (" " + watchSec) : "";
    const cmd = fromCache ? "webui.sh diagcached" : ("webui.sh diagview" + suffix);
    const out = await exec(`su -c "${scripts_path}/${cmd}"`);
    const map = {};
    (out.stdout || "").split("\n").forEach(line => {
        const sep = line.indexOf("=");
        if (sep > 0) map[line.slice(0, sep).trim()] = line.slice(sep + 1).trim();
    });
    const ageText = fromCache && map.view_at
        ? ("[缓存 " + Math.max(0, Math.floor(Date.now() / 1000) - parseInt(map.view_at, 10)) + "s] ")
        : "";
    if (cbox) cbox.textContent = ageText + (map.conclusion || "未读取到结论");
    const abnormalText = (map.abnormal && map.abnormal !== "none") ? (" · 异常: " + map.abnormal) : "";
    if (v6box) v6box.textContent = "IPv6 DNS 阻断: 累计 " + (map.v6_block || "0") +
        " · 增量 " + (map.v6_delta || "0") + " (" + (map.watch_sec || "0") + "s)" +
        " · 心跳 " + (map.heartbeat_age || "-") + "s" +
        " · 服务停止 " + (map.services_down || "?") +
        " · 未启用 " + (map.services_disabled || "0") + abnormalText;
    const cleanBox = document.getElementById("diag-cleanup");
    const cleanDetail = document.getElementById("diag-cleanup-detail");
    const cleanNames = document.getElementById("diag-cleanup-names");
    const cleanCopy = document.getElementById("diag-cleanup-copy");
    const cleanCopyFull = document.getElementById("diag-cleanup-copy-full");
    const cleanCopySum = document.getElementById("diag-cleanup-copy-summary");
    const cleanCopyPrev = document.getElementById("diag-cleanup-copy-prev");
    // 距今秒数 → 中文相对时间；无值返回空串
    const relText = (sec) => {
        const sNum = parseInt(sec, 10);
        if (!isFinite(sNum) || sNum < 0) return "";
        if (sNum < 60) return "刚刚";
        if (sNum < 3600) return Math.floor(sNum / 60) + " 分钟前";
        if (sNum < 86400) return Math.floor(sNum / 3600) + " 小时前";
        return Math.floor(sNum / 86400) + " 天前";
    };
    if (cleanBox) {
        const cAt = map.cleanup_at;
        if (cAt && cAt !== "none" && cAt !== "") {
            const cTime = new Date(parseInt(cAt, 10) * 1000);
            const pad2 = (n) => String(n).padStart(2, "0");
            const cLabel = pad2(cTime.getMonth() + 1) + "-" + pad2(cTime.getDate()) + " " +
                pad2(cTime.getHours()) + ":" + pad2(cTime.getMinutes());
            const cRel = relText(map.cleanup_age);
            // 本次开机 / 上次开机: 灰后缀用 span，避免整行变色
            const cBootText = (map.cleanup_same_boot === "1")
                ? " · 本次开机"
                : ((map.cleanup_boot && map.cleanup_boot !== "none") ? " · 上次开机" : "");
            // 短表省略时在行尾给出省略项数，展开明细能看到完整名单
            const cTruncText = (map.cleanup_names_truncated === "1")
                ? " · 省略 " + (map.cleanup_hidden || "0") + " 项" : "";
            cleanBox.textContent = "上次清理: " + (map.cleanup_count || "0") + " 个过期 tmp · " + cLabel +
                (cRel ? "（距今 " + cRel + "）" : "") + cTruncText;
            if (cBootText) {
                const cBootSpan = document.createElement("span");
                cBootSpan.className = "old-boot-note";
                cBootSpan.textContent = cBootText;
                cleanBox.appendChild(cBootSpan);
            }
            cleanBox.appendChild(document.createTextNode(" ▸"));
            cleanBox.classList.add("clickable");
            cleanBox.onclick = () => { if (cleanDetail) cleanDetail.classList.toggle("show"); };
            if (cleanNames) {
                const cFull = (map.cleanup_full && map.cleanup_full !== "none") ? map.cleanup_full : map.cleanup_names;
                const cNames = (cFull && cFull !== "none") ? cFull.split(",").join(" / ") : "-";
                const cHidden = (map.cleanup_names_truncated === "1")
                    ? "（短表省略 " + (map.cleanup_hidden || "0") + " 项）" : "";
                const bootNote = (map.cleanup_boot && map.cleanup_boot !== "none")
                    ? " · boot=" + map.cleanup_boot + " / 当前 " + (map.cleanup_boot_now || "-") : "";
                // 上一次清理对照(cleanup_prev_at/count)：有旧戳才追加
                let prevNote = "";
                if (map.cleanup_prev_at && map.cleanup_prev_at !== "none") {
                    const pT = new Date(parseInt(map.cleanup_prev_at, 10) * 1000);
                    const p2 = (n) => String(n).padStart(2, "0");
                    const pRel = relText(map.cleanup_prev_age);
                    const pBoot = (map.cleanup_prev_boot && map.cleanup_prev_boot !== "none")
                        ? " · boot=" + map.cleanup_prev_boot +
                          (map.cleanup_prev_same_boot === "1" ? "（与当前一致）" : "（与当前不一致）")
                        : "";
                    let pNames = (map.cleanup_prev_names && map.cleanup_prev_names !== "none")
                        ? map.cleanup_prev_names.split(",").join(" / ") : "-";
                    // 上次名单被截断时把尾部 (+N) 展开成可读的「… (+N 项)」
                    let pFullNote = "";
                    if (map.cleanup_prev_names_truncated === "1") {
                        const pHidden = map.cleanup_prev_hidden || "0";
                        pNames = pNames.replace("(+" + pHidden + ")", "… (+" + pHidden + " 项)");
                        // 旧戳存了完整名单时给出完整项数，明细可直接对照复制按钮
                        if (map.cleanup_prev_full && map.cleanup_prev_full !== "none") {
                            pFullNote = " · 完整 " + map.cleanup_prev_full.split(",").length + " 项";
                        }
                    }
                    prevNote = " · 上次: " + p2(pT.getMonth() + 1) + "-" + p2(pT.getDate()) + " " +
                        p2(pT.getHours()) + ":" + p2(pT.getMinutes()) +
                        (pRel ? "（距今 " + pRel + "）" : "") +
                        " / " + (map.cleanup_prev_count || "0") + " 个" + pBoot +
                        " · 上次清单: " + pNames + pFullNote;
                }
                cleanNames.textContent = "最近清理(" + (map.cleanup_count || "0") + " 项): " + cNames + cHidden +
                    prevNote + " · 原文: " + (map.cleanup_raw || "-") + bootNote;
            }
            if (cleanCopy) {
                cleanCopy.onclick = async (ev) => {
                    if (ev && ev.stopPropagation) ev.stopPropagation();
                    const copied = await copyPlainText(map.cleanup_raw || "");
                    showToast(copied ? "清理原文已复制" : "复制未成功，按原文手抄");
                };
            }
            if (cleanCopySum) {
                cleanCopySum.onclick = async (ev) => {
                    if (ev && ev.stopPropagation) ev.stopPropagation();
                    const dash = (v) => (v && v !== "none" && v !== "") ? v : "-";
                    const sumLine = "清理摘要: at=" + dash(map.cleanup_at) +
                        " count=" + (map.cleanup_count || "0") +
                        " boot=" + dash(map.cleanup_boot) +
                        " prev_at=" + dash(map.cleanup_prev_at) +
                        " prev_count=" + (map.cleanup_prev_count || "0") +
                        " prev_boot=" + dash(map.cleanup_prev_boot) +
                        " prev_names=" + dash(map.cleanup_prev_names) +
                        " prev_truncated=" + (map.cleanup_prev_names_truncated || "0");
                    const copied = await copyPlainText(sumLine);
                    showToast(copied ? "清理摘要已复制" : "复制未成功，按摘要手抄");
                };
            }
            if (cleanCopyPrev) {
                const hasPrev = (map.cleanup_prev_at && map.cleanup_prev_at !== "none");
                cleanCopyPrev.hidden = !hasPrev;
                // 上次名单被截断且旧戳存了完整名单时，按钮改复制完整名单
                const prevFull = (map.cleanup_prev_full && map.cleanup_prev_full !== "none")
                    ? map.cleanup_prev_full : "";
                const prevTrunc = (map.cleanup_prev_names_truncated === "1") && !!prevFull;
                cleanCopyPrev.textContent = prevTrunc
                    ? "复制上次完整名单（共 " + (map.cleanup_prev_count || "0") + " 项）"
                    : "复制上次清理";
                cleanCopyPrev.onclick = async (ev) => {
                    if (ev && ev.stopPropagation) ev.stopPropagation();
                    const dashP = (v) => (v && v !== "none" && v !== "") ? v : "-";
                    const namesOut = prevTrunc ? prevFull : dashP(map.cleanup_prev_names);
                    const prevLine = "上次清理: at=" + dashP(map.cleanup_prev_at) +
                        " count=" + (map.cleanup_prev_count || "0") +
                        " boot=" + dashP(map.cleanup_prev_boot) +
                        " names=" + namesOut;
                    const copied = await copyPlainText(prevLine);
                    showToast(copied ? (prevTrunc ? "上次完整名单已复制" : "上次清单已复制")
                                     : "复制未成功，按清单手抄");
                };
            }
            if (cleanCopyFull) {
                // 没截断时短表就是全量，完整名单按钮与「复制清理原文」重复，直接收起
                cleanCopyFull.hidden = (map.cleanup_names_truncated !== "1");
                cleanCopyFull.textContent = "复制完整名单（共 " + (map.cleanup_count || "0") + " 项）";
                cleanCopyFull.onclick = async (ev) => {
                    if (ev && ev.stopPropagation) ev.stopPropagation();
                    const fullList = (map.cleanup_full && map.cleanup_full !== "none")
                        ? map.cleanup_full : (map.cleanup_names || "");
                    const copied = await copyPlainText(fullList);
                    showToast(copied ? "完整名单已复制" : "复制未成功，按名单手抄");
                };
            }
        } else {
            cleanBox.textContent = "上次清理: 无";
            cleanBox.classList.remove("clickable");
            cleanBox.onclick = null;
            if (cleanDetail) cleanDetail.classList.remove("show");
            if (cleanNames) cleanNames.textContent = "-";
            if (cleanCopyFull) cleanCopyFull.hidden = true;
            if (cleanCopySum) cleanCopySum.hidden = true;
            if (cleanCopyPrev) cleanCopyPrev.hidden = true;
        }
    }
    const dfBox = document.getElementById("diag-descfail");
    if (dfBox) {
        const dAt = map.desc_fail_at;
        if (dAt && dAt !== "none" && dAt !== "") {
            const dTime = new Date(parseInt(dAt, 10) * 1000);
            const pad3 = (n) => String(n).padStart(2, "0");
            const dRel = relText(map.desc_fail_age);
            dfBox.textContent = "描述刷新失败: 最近 " + pad3(dTime.getMonth() + 1) + "-" + pad3(dTime.getDate()) + " " +
                pad3(dTime.getHours()) + ":" + pad3(dTime.getMinutes()) +
                (dRel ? "（距今 " + dRel + "）" : "") + " · 每 12 轮重试，失败日志 1 小时节流";
        } else {
            dfBox.textContent = "";
        }
    }
}

// 一键取证: 生成报告并导出到 /sdcard/Download(collect.sh share)
async function collectDiagnose() {
    const box = document.getElementById("diag-collect-result");
    if (box) box.textContent = "取证: 正在生成报告......";
    const out = await exec(`su -c "${scripts_path}/webui.sh collect share"`);
    const lines = (out.stdout || "").trim().split("\n").filter(Boolean);
    const exported = lines.find(line => line.indexOf("已导出到:") === 0);
    if (box) box.textContent = exported || ("取证: " + (lines.pop() || "已完成"));
    showToast(exported ? "取证报告已导出到下载目录" : "取证完成，见诊断卡");
    updateCollectLast();
    updateCollectHistory();
}

// 报告历史(最近 3 份): 读 collect.sh recent 3 的 name|size|mtime 行
async function updateCollectHistory() {
    const box = document.getElementById("diag-collect-history");
    if (!box) return;
    const out = await exec(`su -c "${scripts_path}/webui.sh collect recent 3"`);
    const text = (out.stdout || "").trim();
    if (!text || text.indexOf("暂无报告") === 0) {
        box.textContent = "暂无";
        return;
    }
    const lines = text.split("\n").filter(line => line.indexOf("|") > 0);
    box.innerHTML = lines.map(line => {
        const parts = line.split("|");
        return "<div class=\"report-item\" data-report=\"" + parts[0] + "\">· " + parts[0] +
            "<br>" + parts[1] + " 字节 · " + parts[2] + "</div>";
    }).join("");
    box.querySelectorAll(".report-item").forEach(item => {
        item.addEventListener("click", () => {
            showReportHead(item.getAttribute("data-report"));
        });
    });
}

// 报告摘要: 读 collect.sh head <报告名> 的前 40 行；勾选「只看关键行」时带 key 过滤
let lastReportName = "";
async function showReportHead(name) {
    const pre = document.getElementById("diag-report-head");
    if (!pre) return;
    if (!name) return;
    lastReportName = name;
    const keyBox = document.getElementById("diag-head-key");
    const keyOnly = keyBox && keyBox.checked;
    pre.textContent = "读取 " + name + (keyOnly ? "（关键行）" : "") + " ......";
    const out = await exec(`su -c "${scripts_path}/webui.sh collect head ${name}${keyOnly ? " 40 key" : ""}"`);
    pre.textContent = (out.stdout || "").trim() || "无匹配内容";
}

// 勾选「只看关键行」时，如果已经打开过某份报告就立刻按新过滤重读
function bindReportFilter() {
    const keyBox = document.getElementById("diag-head-key");
    if (!keyBox) return;
    keyBox.addEventListener("change", () => {
        if (lastReportName) showReportHead(lastReportName);
    });
}

// 上次取证报告: 读 collect.sh last 的 path/name/size/mtime
async function updateCollectLast() {
    const box = document.getElementById("diag-collect-last");
    if (!box) return;
    const out = await exec(`su -c "${scripts_path}/webui.sh collect last"`);
    const text = (out.stdout || "").trim();
    if (!text || text.indexOf("暂无报告") === 0) {
        box.textContent = "上次报告: 暂无";
        return;
    }
    const map = {};
    text.split("\n").forEach(line => {
        const sep = line.indexOf("=");
        if (sep > 0) map[line.slice(0, sep).trim()] = line.slice(sep + 1).trim();
    });
    box.textContent = "上次报告: " + (map.name || "-") +
        " · " + (map.size || "?") + " 字节" +
        " · " + (map.mtime || "-");
    box.setAttribute("data-report", map.name || "");
}

// 复制任意纯文本: clipboard 优先，WebView 不支持时退回 execCommand
async function copyPlainText(text) {
    let done = false;
    try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(text);
            done = true;
        }
    } catch (e) {}
    if (!done) {
        try {
            const area = document.createElement("textarea");
            area.value = text;
            area.style.position = "fixed";
            area.style.opacity = "0";
            document.body.appendChild(area);
            area.select();
            done = document.execCommand("copy");
            document.body.removeChild(area);
        } catch (e) {}
    }
    return done;
}

// 复制诊断结论: clipboard 优先，WebView 不支持时退回 execCommand
async function copyDiagConclusion() {
    const cbox = document.getElementById("diag-conclusion");
    const v6box = document.getElementById("diag-v6");
    const text = (cbox ? cbox.textContent : "") + "\n" + (v6box ? v6box.textContent : "");
    let done = false;
    try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
            await navigator.clipboard.writeText(text);
            done = true;
        }
    } catch (e) {}
    if (!done) {
        try {
            const area = document.createElement("textarea");
            area.value = text;
            area.style.position = "fixed";
            area.style.opacity = "0";
            document.body.appendChild(area);
            area.select();
            done = document.execCommand("copy");
            document.body.removeChild(area);
        } catch (e) {}
    }
    showToast(done ? "结论已复制" : "复制失败：请长按结论文本手动选择");
}

// 免重启维护快捷动作: 调 webui.sh manual <cmd>，回显最后一行输出
async function manualAction(cmd, label) {
    showToast("正在" + label + "......");
    try {
        const out = await exec(`su -c "${scripts_path}/webui.sh manual ${cmd}"`);
        const text = ((out && out.stdout) || "").trim();
        const last = text.split("\n").pop() || "";
        showToast(label + "完成" + (last ? ": " + last : ""));
    } catch (e) {
        showToast(label + "失败");
    }
    updateServiceStatus();
    updateDiagView();
}

// 解析 install.warn 首行: conf-restored <日期 时间> origin_lines=N lines=M source=backup|default
function parseInstallWarn(line) {
    const m = /^conf-restored\s+(\S+\s+\S+)\s+origin_lines=(\S+)\s+lines=(\S+)\s+source=(\S+)/.exec(line || "");
    if (!m) return null;
    return { at: m[1], origin: m[2], lines: m[3], source: m[4] === "default" ? "默认配置" : "备份" };
}
