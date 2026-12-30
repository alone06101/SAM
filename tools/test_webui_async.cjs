'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const ROOT = path.resolve(__dirname, '..');
const SOURCE = fs.readFileSync(path.join(ROOT, 'webroot', 'js', 'main.js'), 'utf8')
    .replace(/^import .*\n/, '')
    .split('(async () => {')[0];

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
    };
}

function makeHarness(monitorStdout, pidStdout) {
    const elements = new Map();
    const get = id => {
        if (!elements.has(id)) elements.set(id, makeElement());
        return elements.get(id);
    };
    const messages = [];
    const context = {
        console,
        window: {},
        setTimeout,
        clearTimeout,
        document: {
            getElementById: get,
            querySelector: () => makeElement(),
            querySelectorAll: () => [],
        },
        exec: async command => {
            if (command.includes('webui.sh monitor')) {
                return { errno: 0, stdout: monitorStdout, stderr: '' };
            }
            if (command.includes('webui.sh pid')) {
                return { errno: 0, stdout: pidStdout, stderr: '' };
            }
            return { errno: 0, stdout: '', stderr: '' };
        },
        toast: message => messages.push(String(message)),
    };
    vm.runInNewContext(
        SOURCE + '\nglobalThis.__api = { monitorDesc, updateMonitorStatus };\n',
        context,
        { filename: 'main.js' },
    );
    return { api: context.__api, get, messages };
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
