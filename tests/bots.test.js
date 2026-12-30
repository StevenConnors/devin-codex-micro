'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
const Module = require('node:module');
const {EventEmitter} = require('node:events');
const {dispatch} = require('../extension/actions');
const {desktopView, isBotPath, togglePath} = require('../extension/bots.js');

const navigate = 'devin.desktopShell.navigate';
const toggle = {type: 'key', source: 'cloud', key: 'ACT09'};
const session = 'a'.repeat(32);
const bots = [8, 1, 6, 5, 2, 9, 4].map(i => ({id: '/bots/' + String(i).repeat(32), title: 'Bot ' + i}));

test('map only the first six bot links in rail order, without a chat fallback', async () => {
  const calls = [];
  const api = {executeCommand: async (...args) => { calls.push(args); return false; }};
  const view = desktopView({bots: true, rows: bots});
  assert.deepEqual(view.rows.map(r => r.id), bots.slice(0, 6).map(r => r.id));
  for (const [index, {id}] of bots.entries()) {
    const event = {type: 'slot', source: 'cloud', index, id};
    await dispatch(api, event, {focused: true, preview: true}, () => {});
    await dispatch(api, event, {focused: false}, () => {});
    await dispatch(api, event, {focused: true}, () => {});
  }
  assert.deepEqual(calls, bots.slice(0, 6).map(({id}) => [navigate, id]));
  assert.ok(isBotPath('/bots/chats/chat-1'));
  const rail = desktopView({bots: true, rows: bots.slice(0, 4).map((row, i) =>
    ({...row, id: `/bots/chats/chat-${i}`, selected: i === 2}))});
  assert.deepEqual(rail.rows.map(row => row.selected), [false, false, true, false]);
  for (const id of ['/bots', '/bots/all', '/bots/new', '/bots/../settings', '/bots/1?send=yes', '/sessions/1']) {
    assert.throws(() => desktopView({bots: true, rows: [{id, title: 'Invalid'}]}));
  }
  const empty = desktopView({bots: true, rows: []});
  assert.deepEqual(empty.rows, []);
  assert.equal(togglePath(empty), '/');
  assert.equal(togglePath(empty, session), '/sessions/' + session);
});

test('ACT09 respects focus, preview, changed layer, overrides and the configured dial', async () => {
  const calls = [];
  const api = {getCommands: async () => [navigate], executeCommand: async (...args) => calls.push(args)};
  const send = (options, event = toggle) => dispatch(api, event, {
    focused: true, composer: assert.fail, keyboard: assert.fail, readView: assert.fail, ...options
  }, () => {});
  await send({focused: false});
  await send({preview: true});
  await send({bindings: {ACT09: 'off'}});
  await send({readView: async () => ({bots: false}), stillActive: () => false});
  assert.deepEqual(calls, []);
  await send({bindings: {ACT09: 'new'}});
  await send({bindings: {ENC_CLK: 'new'}}, {...toggle, key: 'ENC_CLK'});
  assert.deepEqual(calls, [[navigate, '/?connector=devin-cloud'], [navigate, '/?connector=devin-cloud']]);
});

test('the extension follows mouse changes on press and returns to the active local Recent session', async t => {
  const socket = new EventEmitter(), requests = [], calls = [];
  const noop = () => {};
  socket.readyState = 'open';
  socket.write = s => requests.push(JSON.parse(s));
  socket.destroy = socket.setEncoding = noop;
  const vscode = {
    StatusBarAlignment: {Left: 0},
    window: {state: {focused: true}, createOutputChannel: () => ({appendLine: noop}),
      createStatusBarItem: () => ({show: noop}), onDidChangeWindowState: noop},
    workspace: {getConfiguration: () => ({get: (k, fallback) => fallback}), onDidChangeConfiguration: noop},
    commands: {registerCommand: noop, getCommands: async () => [navigate],
      executeCommand: async (...args) => { calls.push(args); return true; }}
  };
  const localPath = '/sessions/acp%2Fdevin-cli%2Fmy-id';
  let view = {bots: false, session: localPath};
  let recentReads = 0;
  const load = Module._load;
  t.after(() => { Module._load = load; });
  Module._load = function(id, ...args) {
    if (id === 'vscode') return vscode;
    if (id === 'node:net') return {createConnection: () => socket};
    if (id === 'node:child_process') return {execFile: (file, args, opts, cb) => {
      const recent = file.endsWith('/recent');
      if (recent) recentReads++;
      cb(null, {stdout: JSON.stringify(recent ? [{id: session, title: 'Session'}] : view)});
    }};
    return load.call(this, id, ...args);
  };
  const ctx = {subscriptions: []};
  require('../extension/extension').activate(ctx);
  t.after(() => ctx.subscriptions.at(-1).dispose());
  const fire = event => {
    socket.emit('data', JSON.stringify(event) + '\n');
    return new Promise(resolve => setImmediate(resolve));
  };
  const press = {type: 'recent', key: 'AG00', generation: 1};
  await fire({type: 'state', generation: 1, layer: 2, devinActive: true, source: 'cloud', slots: Array(6).fill(null)});
  await fire(toggle);
  view = {bots: true, rows: bots};
  await fire(press);
  assert.equal(requests.at(-1).rows[0].id, bots[0].id);
  assert.equal(requests.at(-1).bots, true);
  await fire({type: 'slot', source: 'cloud', index: 0, id: bots[0].id, tap: true});
  await fire(toggle);
  assert.deepEqual(calls, [[navigate, '/bots'], [navigate, bots[0].id], [navigate, localPath]]);
  view = {bots: true, rows: []};
  await fire(press);
  assert.deepEqual(requests.at(-1).rows, []);
  assert.equal(recentReads, 1);
  view = {bots: false};
  await fire(press);
  assert.equal(requests.at(-1).rows[0].id, session);
  assert.equal(requests.at(-1).bots, false);
  assert.equal(recentReads, 2);
});
