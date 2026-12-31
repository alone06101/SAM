'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const ROOT = path.resolve(__dirname, '..');
const FULL = fs.readFileSync(path.join(ROOT, 'webroot', 'js', 'main.js'), 'utf8')
    .replace(/^import .*\n/, '');
const SOURCE = FULL.split('(async () => {')[0];

// 从 IIFE 里按花括号配对抽出指定 async function，单独挂到 vm 顶层供调用
function extractFn(name) {
    const start = FULL.indexOf('async function ' + name + '(');
    if (start < 0) return '';
    let i = FULL.indexOf('{', start), depth = 0;
    for (; i < FULL.length; i++) {
        if (FULL[i] === '{') depth++;
        else if (FULL[i] === '}') { depth--; if (depth === 0) return FULL.slice(start, i + 1); }
    }
    return '';
}
const FN_DIAG = extractFn('updateDiagView');
const FN_COPY = extractFn('copyPlainText');

function makeElement() {
    return {
        innerHTML: '',
        textContent: '',
        style: {},
        dataset: {},
        classList: {
            _set: new Set(),
            add(c) { this._set.add(c); },
            remove(c) { this._set.delete(c); },
            contains(c) { return this._set.has(c); },
        },
        addEventListener() {},
        getAttribute() { return null; },
        appendChild() {},
        removeChild() {},
        select() {},
        focus() {},
    };
}

function makeHarness(monitorStdout, pidStdout, diagStdout) {
    const elements = new Map();
    const get = id => {
        if (!elements.has(id)) elements.set(id, makeElement());
        return elements.get(id);
    };
    const messages = [];
    const clipboard = [];
    const context = {
        console,
        navigator: { clipboard: { writeText: async text => { clipboard.push(String(text)); } } },
        showToast: message => messages.push(String(message)),
        window: {},
        setTimeout,
        clearTimeout,
        document: {
            getElementById: get,
            querySelector: () => makeElement(),
            querySelectorAll: () => [],
            createElement: () => makeElement(),
            createTextNode: t => ({ textContent: String(t) }),
        },
        exec: async command => {
            if (command.includes('webui.sh monitor')) {
                return { errno: 0, stdout: monitorStdout, stderr: '' };
            }
            if (command.includes('webui.sh pid')) {
                return { errno: 0, stdout: pidStdout, stderr: '' };
            }
            if (command.includes('webui.sh diagview') || command.includes('webui.sh diagcached')) {
                return { errno: 0, stdout: diagStdout || '', stderr: '' };
            }
            return { errno: 0, stdout: '', stderr: '' };
        },
        toast: message => messages.push(String(message)),
    };
    vm.runInNewContext(
        SOURCE + '\n' + FN_DIAG + '\n' + FN_COPY +
        '\nglobalThis.__api = { monitorDesc, updateMonitorStatus, updateDiagView, copyPlainText };\n',
        context,
        { filename: 'main.js' },
    );
    return { api: context.__api, get, messages, clipboard };
}

test('monitorDesc 覆盖 watchdog/supervisor/module/wifi/host', () => {
    const { api } = makeHarness('未运行', '');
    assert.match(api.monitorDesc('watchdog'), /每 5 秒自检/);
    assert.match(api.monitorDesc('supervisor'), /每 30 秒确认守护循环存活/);
    assert.match(api.monitorDesc('module'), /监听模块开关/);
    assert.match(api.monitorDesc('wifi'), /监听已连接WIFI/);
    assert.match(api.monitorDesc('host'), /监听 hosts 文件/);
});

test('watchdog 运行时状态/PID 描述/自动按钮', async () => {
    const { api, get } = makeHarness('已运行', '4242');
    await api.updateMonitorStatus('watchdog', 'watchdog-monitor-status',
        'watchdog-monitor-action', 'watchdog-monitor-pid');
    assert.equal(get('watchdog-monitor-status').innerHTML, '已运行');
    assert.match(get('watchdog-monitor-pid').innerHTML, /PID: 4242/);
    assert.match(get('watchdog-monitor-pid').innerHTML, /每 5 秒自检/);
    assert.equal(get('watchdog-monitor-action').textContent, '自动');
    assert.equal(get('watchdog-monitor-action').classList.contains('disable'), true);
});

test('supervisor 未运行时仍显示自动且不给出启用', async () => {
    const { api, get } = makeHarness('未运行', '');
    await api.updateMonitorStatus('supervisor', 'supervisor-monitor-status',
        'supervisor-monitor-action', 'supervisor-monitor-pid');
    assert.equal(get('supervisor-monitor-status').innerHTML, '未运行');
    assert.match(get('supervisor-monitor-pid').innerHTML, /PID: null/);
    assert.equal(get('supervisor-monitor-action').textContent, '自动');
    assert.equal(get('supervisor-monitor-action').classList.contains('disable'), true);
});

test('普通监控项(module) 运行时按钮显示禁用', async () => {
    const { api, get } = makeHarness('已运行', '777');
    await api.updateMonitorStatus('module', 'module-monitor-status',
        'module-monitor-action', 'module-monitor-pid');
    assert.equal(get('module-monitor-status').innerHTML, '已运行');
    assert.equal(get('module-monitor-action').textContent, '禁用');
    assert.equal(get('module-monitor-action').classList.contains('disable'), true);
});

function diagLine(kv) {
    return Object.entries(kv).map(([k, v]) => k + '=' + v).join('\n');
}

test('updateDiagView truncated=1 + prev_full → 完整名单按钮与 names= 取完整', async () => {
    const diag = diagLine({
        conclusion: '当前正常', abnormal: 'none',
        cleanup_at: '1798681934', cleanup_count: '1', cleanup_names: 'diag.view',
        cleanup_full: 'diag.view', cleanup_boot: '140', cleanup_boot_now: '140',
        cleanup_same_boot: '1', cleanup_names_truncated: '0', cleanup_hidden: '0',
        cleanup_prev_at: '1798648666', cleanup_prev_count: '8',
        cleanup_prev_age: '3300', cleanup_prev_boot: '140', cleanup_prev_same_boot: '1',
        cleanup_prev_names: 'a,b,c(+4)', cleanup_prev_names_truncated: '1',
        cleanup_prev_hidden: '4', cleanup_prev_full: 'a,b,c,d,e',
        cleanup_age: '10', view_at: '1798681940',
    });
    const { api, get, messages, clipboard } = makeHarness('', '', diag);
    await api.updateDiagView(0, false);
    const btn = get('diag-cleanup-copy-prev');
    assert.equal(btn.hidden, false);
    assert.equal(btn.textContent, '复制上次完整名单（共 8 项）');
    assert.match(get('diag-cleanup-names').textContent,
        /上次清单: a \/ b \/ c… \(\+4 项\) · 完整 5 项/);
    await btn.onclick({ stopPropagation() {} });
    assert.equal(clipboard[clipboard.length - 1],
        '上次清理: at=1798648666 count=8 boot=140 names=a,b,c,d,e');
    assert.equal(messages[messages.length - 1], '上次完整名单已复制');
});

test('updateDiagView truncated=0 → 按钮文案「复制上次清理」且 names= 用短表', async () => {
    const diag = diagLine({
        conclusion: '当前正常', abnormal: 'none',
        cleanup_at: '1798681934', cleanup_count: '1', cleanup_names: 'diag.view',
        cleanup_full: 'diag.view', cleanup_boot: '140', cleanup_boot_now: '140',
        cleanup_same_boot: '1', cleanup_names_truncated: '0', cleanup_hidden: '0',
        cleanup_prev_at: '1798648666', cleanup_prev_count: '1',
        cleanup_prev_age: '3300', cleanup_prev_boot: '140', cleanup_prev_same_boot: '1',
        cleanup_prev_names: 'backup.stamp', cleanup_prev_names_truncated: '0',
        cleanup_prev_hidden: '0', cleanup_prev_full: 'none',
        cleanup_age: '10', view_at: '1798681940',
    });
    const { api, get, messages, clipboard } = makeHarness('', '', diag);
    await api.updateDiagView(0, false);
    const btn = get('diag-cleanup-copy-prev');
    assert.equal(btn.hidden, false);
    assert.equal(btn.textContent, '复制上次清理');
    assert.doesNotMatch(get('diag-cleanup-names').textContent, /完整 \d+ 项/);
    await btn.onclick({ stopPropagation() {} });
    assert.equal(clipboard[clipboard.length - 1],
        '上次清理: at=1798648666 count=1 boot=140 names=backup.stamp');
    assert.equal(messages[messages.length - 1], '上次清单已复制');
});
