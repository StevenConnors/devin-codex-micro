'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
const Module = require('node:module');
const {EventEmitter} = require('node:events');
const {PassThrough} = require('node:stream');

test('only fresh layer 2 motion reaches the pointer helper, and preview suppresses it', async t => {
  const socket = new EventEmitter(), sent = [], motion = [];
  const noop = () => {};
  socket.readyState = 'open';
  socket.write = s => sent.push(JSON.parse(s));
  socket.destroy = socket.setEncoding = noop;
  let preview = false;
  const config = {get: (k, fallback) => k === 'preview' ? preview : fallback};
  const vscode = {
    StatusBarAlignment: {Left: 0},
    window: {state: {focused: true}, createOutputChannel: () => ({appendLine: noop}),
      createStatusBarItem: () => ({show: noop}), onDidChangeWindowState: noop},
    workspace: {getConfiguration: () => config, onDidChangeConfiguration: noop},
    commands: {registerCommand: noop, getCommands: async () => []}
  };
  const load = Module._load;
  t.after(() => { Module._load = load; });
  Module._load = function(id, ...args) {
    if (id === 'vscode') return vscode;
    if (id === 'node:net') return {createConnection: () => socket};
    if (id === 'node:child_process') return {
      execFile: (path, args, opts, cb) => cb(null, {stdout: JSON.stringify([
        {id: 'a'.repeat(32), state: 'review', title: 'Test'}
      ])}),
      spawn: () => Object.assign(new EventEmitter(), {
        stdin: Object.assign(new EventEmitter(), {write: s => motion.push(s)}),
        stdout: new PassThrough(), kill: noop
      })
    };
    return load.call(this, id, ...args);
  };
  const ctx = {subscriptions: []};
  require('../extension/extension').activate(ctx);
  t.after(() => ctx.subscriptions.at(-1).dispose());
  socket.emit('connect');
  const fire = o => socket.emit('data', JSON.stringify(o) + '\n');
  const state = layer => fire({type: 'state', generation: layer, layer,
    devinActive: layer === 2, source: 'cloud', slots: Array(6).fill(null)});
  const point = (generation, timestamp = Date.now()) => fire({type: 'pointer', generation, timestamp, dx: 4, dy: 0});
  state(1);
  point(1);
  state(2);
  point(1);
  point(2, Date.now() - 200);
  point(2);
  preview = true;
  point(2);
  state(1);
  point(2);
  state(2);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(motion.length, 1);
  assert.match(motion[0], / move 4 0/);
  assert(sent.some(x => x.rows?.[0]?.state === 'review'));

  preview = false;
  const routed = [];
  vscode.commands.getCommands = async () => ['devin.desktopShell.navigate'];
  vscode.commands.executeCommand = async (...args) => { routed.push(args); return true; };
  fire({type: 'slot', source: 'cloud', index: 0, id: 'a'.repeat(32)});
  state(1);
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(routed, [], 'switching layers cancels pending Desktop command lookups');
});
