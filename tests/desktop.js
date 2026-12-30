'use strict';
// Run only in an isolated, signed-out Desktop test profile on an otherwise unused VM.
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const path = require('node:path');
const vscode = require('vscode');
const bridge = path.resolve(__dirname, '../bridge/micro.py');
const cli = (args, input) => execFileSync('python3', [bridge, ...args], {
  input: JSON.stringify(input ?? null), encoding: 'utf8', timeout: 5000
});
const waitFor = async (check, name) => {
  for (let i = 0; i < 120; i++) {
    if (check()) return;
    await new Promise(resolve => setTimeout(resolve, 100));
  }
  throw Error(`Timed out: ${name}`);
};

exports.run = async () => {
  const current = () => JSON.parse(cli(['status']));
  assert.equal(current().device, 'simulated');
  assert.ok(current().slots.every(x => !x));
  const extension = vscode.extensions.getExtension('local-micro.devin-micro');
  assert.ok(extension);
  const {diagnostics} = await extension.activate();
  await waitFor(() => diagnostics().device === 'simulated', 'connect');
  assert.equal(current().editors, 1);
  const ids = Array.from({length: 6}, (_, i) => `micro-vm-test-${i}`);
  const hook = (name, id) => cli(['hook'], {session_id: id, hook_event_name: name});
  try {
    for (const id of ids) hook('SessionStart', id);
    await waitFor(() => diagnostics().states?.filter(s => s === 'idle').length === 6, 'six slots');
    for (const [name, state, rgb] of [
      ['UserPromptSubmit', 'working', 0x304FFE], ['PermissionRequest', 'waiting', 0xFF6D00],
      ['Stop', 'stopped', 0x00FF4C]
    ]) {
      hook(name, ids[2]);
      await waitFor(() => diagnostics().states?.[2] === state, state);
      assert.equal(current().leds.p[2].c, rgb);
    }
    cli(['press', 'AG02', '--ble']);
    await waitFor(() => diagnostics().lastAction === 'Returned: devin.desktopShell.navigate (true)', 'navigate');
    console.log('MICRO: six slots, state transitions, LED frames, BLE key → Desktop', diagnostics());
    if (vscode.window.state.focused) {
      for (const [key, expected] of [['RIGHT', 'devin.cascade.switchToNextSession'],
        ['LEFT', 'devin.cascade.switchToPreviousSession'],
        ['ACT09', 'devin.desktopShell.navigate (true)']]) {
        cli(['press', key]);
        await waitFor(() => diagnostics().lastAction === `Returned: ${expected}`, key);
        console.log('MICRO:', key, diagnostics().lastAction);
      }
    } else {
      console.log('MICRO: window not focused; skipping focus-dependent actions');
    }
  } finally {
    for (const id of ids) hook('SessionEnd', id);
  }
  await waitFor(() => diagnostics().states?.every(s => !s), 'release slots');
  console.log('MICRO: PASS');
};
