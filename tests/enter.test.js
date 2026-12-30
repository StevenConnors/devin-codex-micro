'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
const Module = require('node:module');
const {EventEmitter} = require('node:events');
const {PassThrough} = require('node:stream');
const {setImmediate: flush} = require('node:timers/promises');

test('Enter checks cannot outlive their layer, focus, preview setting or session', async t => {
  const noop = () => {};
  const socket = Object.assign(new EventEmitter(), {setEncoding: noop, destroy: noop});
  const pending = [], keys = [];
  let focusChanged, configChanged, preview = false;
  const vscode = {
    StatusBarAlignment: {Left: 0},
    window: {
      state: {focused: true}, createOutputChannel: () => ({appendLine: noop}),
      createStatusBarItem: () => ({show: noop}), setStatusBarMessage: noop,
      onDidChangeWindowState: fn => { focusChanged = fn; }
    },
    workspace: {
      getConfiguration: () => ({get: (k, fallback) => k === 'preview' ? preview : fallback}),
      onDidChangeConfiguration: fn => { configChanged = fn; }
    },
    commands: {registerCommand: noop, getCommands: async () => [], executeCommand: noop}
  };
  const load = Module._load;
  t.after(() => { Module._load = load; });
  Module._load = function(id, ...args) {
    if (id === 'vscode') return vscode;
    if (id === 'node:net') return {createConnection: () => socket};
    if (id === 'node:child_process') return {
      execFile: (path, args, {signal}, cb) => pending.push({path, args, signal, cb}),
      spawn: () => Object.assign(new EventEmitter(), {
        stdin: Object.assign(new EventEmitter(), {write: line => keys.push(line)}),
        stdout: new PassThrough(), kill: noop
      })
    };
    return load.call(this, id, ...args);
  };
  const ctx = {subscriptions: []};
  require('../extension/extension').activate(ctx);
  t.after(() => ctx.subscriptions.at(-1).dispose());
  const fire = event => socket.emit('data', JSON.stringify(event) + '\n');
  const state = (generation, layer = 2) => fire({type: 'state', generation, layer,
    devinActive: layer === 2, source: 'local', slots: Array(6).fill(null)});
  const enter = () => fire({type: 'key', key: 'ACT12'});
  const finish = async (stdout, aborted = false, error = null) => {
    assert.equal(pending.length, 1);
    const check = pending.shift();
    assert.match(check.path, /\/composer$/);
    assert.deepEqual(check.args, ['enter']);
    assert.equal(check.signal.aborted, aborted);
    check.cb(error, {stdout});
    await flush();
  };

  state(1, 1);
  enter();
  assert.equal(pending.length, 0);
  state(2);
  enter();
  enter();
  state(3, 1);
  state(4);
  await finish('Enter', true);
  enter();
  focusChanged({focused: false});
  focusChanged({focused: true});
  await finish('Enter', true);
  enter();
  preview = true;
  configChanged({affectsConfiguration: k => k === 'devinMicro.preview'});
  preview = false;
  await finish('Enter', true);
  enter();
  fire({type: 'slot', index: 0, id: null});
  await finish('Enter', true);
  enter();
  await finish('', false, Error('AXPress failed'));
  assert.deepEqual(keys, []);
  enter();
  await finish('Enter\n');
  assert.equal(keys.length, 1);
  assert.match(keys.pop(), /^\d+ enter\n$/);
  enter();
  enter();
  await finish('Stop and send\n');
  enter();
  assert.equal(pending.length, 0);
  assert.deepEqual(keys, []);
});
