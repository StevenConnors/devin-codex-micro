'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
const Module = require('node:module');
const {EventEmitter} = require('node:events');
const {setImmediate: flush} = require('node:timers/promises');

test('FAST ignores double presses and cancels a pending Done on layer, focus or selection change', async t => {
  const noop = () => {};
  const socket = Object.assign(new EventEmitter(), {readyState: 'open', setEncoding: noop, destroy: noop, write: noop});
  const calls = [], pending = [];
  const id = 'a'.repeat(32);
  let current = id;
  const done = 'devin.webapp.SessionToggleDone';
  let focus, now = 10000;
  t.mock.method(Date, 'now', () => now);
  const vscode = {
    StatusBarAlignment: {Left: 0},
    window: {state: {focused: true}, createOutputChannel: () => ({appendLine: noop}),
      createStatusBarItem: () => ({show: noop}), onDidChangeWindowState: fn => { focus = fn; }},
    workspace: {getConfiguration: () => ({get: (k, fallback) => fallback}), onDidChangeConfiguration: noop},
    commands: {registerCommand: noop, getCommands: async () => [done],
      executeCommand: async (...args) => { calls.push(args); return true; }}
  };
  const load = Module._load;
  t.after(() => { Module._load = load; });
  Module._load = function(name, ...args) {
    if (name === 'vscode') return vscode;
    if (name === 'node:net') return {createConnection: () => socket};
    if (name === 'node:child_process') return {execFile(file, argv, opts, cb) {
      if (argv[0] === '--current') return pending.push(() => cb(null, {stdout: current}));
      cb(null, {stdout: JSON.stringify(file.endsWith('/bots')
        ? {bots: false, session: '/sessions/' + id} : [{id, title: 'Chat'}])});
    }};
    return load.call(this, name, ...args);
  };
  const ctx = {subscriptions: []};
  require('../extension/extension').activate(ctx);
  t.after(() => ctx.subscriptions.at(-1).dispose());
  const fire = event => socket.emit('data', JSON.stringify(event) + '\n');
  let generation = 0;
  const layer = n => fire({type: 'state', device: 'USB', layer: n, generation: ++generation,
    devinActive: n === 2, source: 'cloud', slots: Array(6).fill(null)});
  const press = () => fire({type: 'key', key: 'ACT06', source: 'cloud'});
  layer(1);
  press();
  layer(2);
  for (const interrupt of [
    () => { layer(1); layer(2); },
    () => {
      for (const source of ['local', 'cloud']) fire({type: 'state', device: 'USB', layer: 2, generation,
        devinActive: true, source, slots: Array(6).fill(null)});
    },
    () => { focus({focused: false}); focus({focused: true}); },
    () => fire({type: 'recent', generation, key: 'AG00'}),
    () => { now += 1100; }
  ]) {
    now += 2000;
    press();
    await flush();
    interrupt();
    pending.shift()();
    await flush();
    assert.deepEqual(calls, []);
  }
  now += 2000;
  press();
  press();
  await flush();
  assert.equal(pending.length, 1);
  pending.shift()();
  await flush();
  press();
  await flush();
  assert.equal(pending.length, 0);
  assert.deepEqual(calls, [[done]]);
  now += 1501;
  current = 'none';
  press();
  await flush();
  assert.equal(pending.length, 1);
  pending.shift()();
  await flush();
  assert.deepEqual(calls, [[done], [done]]);
});
