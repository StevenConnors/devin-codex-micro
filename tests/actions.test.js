'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {dispatch, commands} = require('../extension/actions');
const shell = 'devin.desktopShell.navigate';
const pane = 'devin.prioritized.openAgentInSmartPane';
const key = key => ({type: 'key', key});

function harness(accepted = true, available = [shell, pane, ...Object.values(commands).flat()]) {
  const calls = [];
  const api = {
    getCommands: async () => available,
    executeCommand: async (...args) => { calls.push(args); return accepted; }
  };
  return {calls, send: (event, config = {}) =>
    dispatch(api, event, {focused: true, ...config}, () => {})};
}

test('six local sessions use exact IDs, with editor fallback only on shell rejection', async () => {
  for (const accepted of [true, false]) {
    for (let index = 0; index < 6; index++) {
      const {send, calls} = harness(accepted);
      const id = `session-${index}`;
      await send({type: 'slot', index, id});
      const expected = [[shell, `/sessions/acp%2Fdevin-cli%2F${id}`]];
      if (!accepted) expected.push([pane, {sessionId: `devin-acp/devin-cli/${id}`, connectorId: 'devin-cli'}]);
      assert.deepEqual(calls, expected);
    }
  }
});

test('six Cloud chats route without the local connector, even after IDE fallback', async () => {
  for (const accepted of [true, false]) {
    const {send, calls} = harness(accepted);
    for (let index = 0; index < 6; index++) {
      const id = String(index).repeat(32);
      const slot = {type: 'slot', index, source: 'cloud', id};
      await send({...slot, id: '../other'});
      await send(slot, {preview: true});
      await send(slot);
      const expected = [[shell, `/sessions/${id}`]];
      if (!accepted) expected.push([pane, {sessionId: `devin-${id}`, connectorId: 'devin-cloud'}]);
      assert.deepEqual(calls.splice(0), expected);
    }
  }
});

test('Cloud actions do not submit to generic IDE chat or cancel as decline', async () => {
  const {send, calls} = harness(true, [shell, 'workbench.action.chat.submit', 'devin.webapp.SessionStopDevin']);
  for (const k of ['ACT07', 'ACT08', 'ACT12']) {
    const control = {...key(k), source: 'cloud'};
    await send(control, {focused: false});
    await assert.rejects(send(control), /No /);
  }
  await send({type:'slot', source:'cloud', index:5, id:null});
  assert.deepEqual(calls, [[shell, '/?connector=devin-cloud']]);
});

test('only approved actions, no workspace commands or background submits', async () => {
  const {send, calls} = harness();
  await send(key('ACT07'), {focused: false});
  await send(key('ACT07'), {preview: true});
  await send(key('ACT07'), {bindings: {ACT07: 'off'}});
  await send(key('ACT07'), {bindings: {ACT07: 'arbitrary.command'}});
  await send(key('UNKNOWN'));
  await send({type: 'slot', index: 2, id: '../invalid'});
  await send({type: 'slot', index: 6, id: 'test'});
  assert.deepEqual(calls, []);
  await send(key('ACT07'), {bindings: {ACT07: 'slots'}});
  assert.deepEqual(calls, [['devinMicro.slots']]);
});

test('FAST toggles only the focused Cloud session with a matching or absent current Recent link', async () => {
  const {send, calls} = harness();
  const fast = {...key('ACT06'), source: 'cloud'};
  const session = 'a'.repeat(32);
  const options = {
    device: 'Bluetooth Low Energy', readView: async () => ({bots: false, session}),
    currentRecent: async () => session, stillActive: () => true,
    composer: assert.fail, keyboard: assert.fail
  };
  for (const override of [{focused: false}, {preview: true}, {bindings: {ACT06: 'off'}},
    {device: 'simulated'}, {device: 'offline'}]) {
    await send(fast, {...options, ...override, readView: assert.fail});
  }
  for (const view of [{bots: true, session}, {bots: false}, {session: 'acp/devin-cli/local'}]) {
    await send(fast, {...options, readView: async () => view});
  }
  for (const view of [{bots: true, session}, {bots: false}, {session: 'acp/devin-cli/local'}]) {
    await send(fast, {...options, readView: async () => view, currentRecent: async () => 'none'});
  }
  await send(fast, {...options, currentRecent: async () => 'b'.repeat(32)});
  await send(fast, {...options, currentRecent: async () => ''});
  await send(fast, {...options, currentRecent: async () => null});
  await send(fast, {...options, stillActive: () => false});
  await send({...fast, key: 'ENC_CW'}, {...options, bindings: {ENC_CW: 'done'}});
  assert.deepEqual(calls, []);
  await send(fast, options);
  assert.deepEqual(calls, [['devin.webapp.SessionToggleDone']]);
  await send(fast, {...options, currentRecent: async () => 'none'});
  assert.deepEqual(calls, [
    ['devin.webapp.SessionToggleDone'],
    ['devin.webapp.SessionToggleDone']
  ]);
  const missing = harness(true, ['devin.webapp.SessionStopDevin']);
  await assert.rejects(missing.send(fast, options), /No done/);
  assert.deepEqual(missing.calls, []);
});

test('default control map and signed-out search fallback', async () => {
  const {send, calls} = harness();
  for (const control of ['ACT06','ACT09','ACT10','LEFT','RIGHT','UP','DOWN','ENC_CLK']) {
    await send(key(control));
  }
  assert.deepEqual(calls, [
    ['devin.webapp.SwitchToNextMode'], [shell, '/?connector=devin-cli'],
    ['devin.webapp.RecordVoicePrompt'],
    ['devin.cascade.switchToPreviousSession'], ['devin.cascade.switchToNextSession'],
    ['devin.webapp.SearchSessions'], ['devin.webapp.SessionFocusChat'], ['devinMicro.slots']
  ]);
  const fallback = harness(false, ['devinMicro.slots']);
  await fallback.send(key('UP'));
  assert.deepEqual(fallback.calls, [['devinMicro.slots']]);
  await assert.rejects(fallback.send(key('ACT10')), /No voice/);
});


test('Cloud mic and optional send override route only explicit focused presses to the composer', async () => {
  const {send, calls} = harness();
  const actions = [];
  const composer = action => actions.push(action);
  for (const k of ['ACT10', 'ACT12']) {
    const event = {...key(k), source: 'cloud'};
    await send(event, {composer, preview: true});
    await send(event, {composer, focused: false});
    await send(event, {composer, bindings: {[k]: 'off'}});
    await send(event, {composer, bindings: {ACT12: 'send'}});
  }
  assert.deepEqual(actions, ['voice', 'send']);
  assert.deepEqual(calls, []);
});

test('a visible local row keeps its connector in Recent mode', async () => {
  const {send, calls} = harness();
  const slot = {type: 'slot', index: 1, source: 'cloud'};
  await send({...slot, id: 'acp/devin-cli/local-1'});
  await send({...slot, id: 'acp/devin-cli/../other'});
  assert.deepEqual(calls, [[shell, '/sessions/acp%2Fdevin-cli%2Flocal-1']]);
});


test('one keyboard action per focused notch or logo press; preview and off stay silent', async () => {
  for (const source of ['cloud', 'local']) {
    const {send, calls} = harness();
    const actions = [];
    const keyboard = action => actions.push(action);
    const composer = action => { actions.push(action + ' check'); return 'Enter'; };
    const helpers = {keyboard, composer};
    for (const k of ['ENC_CW','ENC_CW','ENC_CC','ACT12','ENC_CC']) {
      const event = {...key(k), source};
      await send(event, {...helpers, focused:false});
      await send(event, {...helpers, preview:true});
      await send(event, {...helpers, bindings:{[k]:'off'}});
      await send(event, helpers);
    }
    assert.deepEqual(actions, ['tab','tab','shiftTab','enter check','enter','shiftTab']);
    assert.deepEqual(calls, []);
  }
});

test('Enter never falls through to Return or a chat command after a recording, busy or failed check', async () => {
  for (const source of ['cloud', 'local']) {
    const {send, calls} = harness();
    const event = {...key('ACT12'), source};
    for (const result of ['Stop and send', 'Send voice message', 'Processing…', undefined, '', 'Send']) {
      const actions = [];
      await send(event, {
        composer: async action => { actions.push(action); return result; },
        keyboard: assert.fail
      });
      assert.deepEqual(actions, ['enter']);
    }
    await assert.rejects(send(event, {keyboard: assert.fail}), /No composer/);
    await assert.rejects(send(event, {
      composer: async () => { throw Error('AXPress timed out'); }, keyboard: assert.fail
    }), /AXPress timed out/);
    assert.deepEqual(calls, []);
  }
});

test('only explicit physical decision keys work; no fallback to chat or keyboard', async () => {
  const {send, calls} = harness();
  const decisions = [];
  const options = {composer: action => decisions.push(action), device: 'USB', keyboard: assert.fail};
  for (const source of ['cloud', 'local']) {
    for (const [control, action] of [['ACT07', 'approve'], ['ACT08', 'decline']]) {
      const event = {...key(control), source};
      await send(event, {...options, focused:false});
      await send(event, {...options, preview:true});
      await send(event, {...options, bindings:{[control]:'off'}});
      await send({...key('ENC_CW'), source}, {...options, bindings:{ENC_CW:action}});
      await assert.rejects(send(event, {...options, device:'simulated'}), /No physical/);
      await assert.rejects(send(event, {...options, device:'offline'}), /No physical/);
      assert.deepEqual(decisions, []);
      await send(event, options);
      assert.deepEqual(decisions.splice(0), [action]);
    }
  }
  assert.deepEqual(calls, []);
});


test('documented dial profile opens a fresh session only on a focused short click', async () => {
  for (const [source, connector] of [['cloud', 'devin-cloud'], ['local', 'devin-cli']]) {
    const {send, calls} = harness();
    const bindings = {ENC_CLK: 'new'};
    const click = {...key('ENC_CLK'), source};
    await send(click, {bindings, focused: false});
    await send(click, {bindings, preview: true});
    await send(click, {bindings});
    await send({...key('ENC_HOLD'), source}, {bindings});
    assert.deepEqual(calls, [
      [shell, `/?connector=${connector}`],
      ['workbench.action.openSettings', '@ext:local-micro.devin-micro']
    ]);
  }
});
