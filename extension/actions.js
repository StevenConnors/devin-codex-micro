'use strict';

const {isBotPath, togglePath} = require('./bots.js');

const defaults = {
  ENC_CW: 'tab', ENC_CC: 'shiftTab', ENC_CLK: 'slots', ENC_HOLD: 'settings',
  ACT06: 'mode', ACT07: 'approve', ACT08: 'decline',
  ACT09: 'new', ACT10: 'voice', ACT12: 'enter',
  LEFT: 'previous', RIGHT: 'next', UP: 'search', DOWN: 'focus'
};

const cloudDefaults = {
  ...defaults, ACT06: 'done', ACT09: 'toggleBots',
  LEFT: 'back', RIGHT: 'forward', UP: 'plan', DOWN: 'sidebar'
};

const commands = {
  tab: [], shiftTab: [], enter: [], toggleBots: [],
  back: ['devin.desktopShell.goBack'], forward: ['devin.desktopShell.goForward'],
  sidebar: ['devin.desktopShell.toggleSidebar'], settings: ['workbench.action.openSettings'],
  plan: ['devin.webapp.TogglePlanMode', 'devin.webapp.ToggleAgentAskMode'],
  approve: [], decline: [],
  done: ['devin.webapp.SessionToggleDone'],
  fork: ['devin.webapp.DuplicateSession'], send: ['devin.webapp.SendMessage'],
  next: ['devin.cascade.switchToNextSession', 'devin.webapp.SessionNavDown'],
  previous: ['devin.cascade.switchToPreviousSession', 'devin.webapp.SessionNavUp'],
  new: ['devin.prioritized.chat.openNewConversation', 'workbench.action.chat.newChat'],
  search: ['devin.webapp.SearchSessions', 'devinMicro.slots'],
  focus: ['devin.webapp.SessionFocusChat', 'devin.prioritized.newAgentWindowSession', 'workbench.action.chat.focusInput'],
  submit: ['workbench.action.chat.submit'],
  cancel: ['devin.webapp.SessionStopDevin', 'workbench.action.chat.cancel'],
  voice: ['devin.webapp.RecordVoicePrompt', 'workbench.action.chat.toggleSpeechToText'],
  mode: ['devin.webapp.SwitchToNextMode', 'devin.webapp.ToggleAgentAskMode', 'workbench.action.chat.toggleAgentMode'],
  slots: ['devinMicro.slots']
};

async function dispatch(api, event, {bindings = {}, preview, focused, composer, keyboard, device,
  readView, currentRecent, selectedSession, stillActive}, log) {

  const run = async (id, ...args) => {
    log(`${preview ? 'Preview' : 'Dispatch'}: ${id}`);
    if (!preview) {
      const result = await api.executeCommand(id, ...args);
      log(`Returned: ${id}${typeof result === 'boolean' ? ` (${result})` : ''}`);
      return result;
    }
    return true;
  };
  const cloud = event.source === 'cloud';
  if (event.type === 'slot') {
    if (!Number.isInteger(event.index) || event.index < 0 || event.index >= 6) return;
    if (cloud && isBotPath(event.id)) {
      if (!preview && (!focused || (stillActive && !stillActive()))) return;
      return run('devin.desktopShell.navigate', event.id);
    }
    const available = new Set(await api.getCommands(true));
    if (cloud && typeof event.id === 'string' && event.id.startsWith('acp/devin-cli/')) {
      event = {...event, id: event.id.slice('acp/devin-cli/'.length)};
    } else if (cloud) {
      if (event.id === null) return focused && run('devin.desktopShell.navigate', '/?connector=devin-cloud');
      if (typeof event.id !== 'string' || !/^[0-9a-f]{32}$/.test(event.id)) return;
      if (available.has('devin.desktopShell.navigate') &&
          await run('devin.desktopShell.navigate', `/sessions/${event.id}`)) return;
      if (available.has('devin.prioritized.openAgentInSmartPane')) {
        return run('devin.prioritized.openAgentInSmartPane', {sessionId: `devin-${event.id}`, connectorId: 'devin-cloud'});
      }
      throw new Error('Cloud navigation unavailable.');
    }
    if (!event.id) return run('devinMicro.slots');
    if (typeof event.id !== 'string' || !/^[a-zA-Z0-9_-]{1,128}$/.test(event.id)) return;
    const local = `acp/devin-cli/${event.id}`;
    const navigate = 'devin.desktopShell.navigate';
    const pane = 'devin.prioritized.openAgentInSmartPane';
    if (available.has(navigate) && await run(navigate, `/sessions/${encodeURIComponent(local)}`)) return;
    if (available.has(pane)) return run(pane, {sessionId: `devin-${local}`, connectorId: 'devin-cli'});
    throw new Error('This Desktop build does not support local session navigation.');
  }
  if (event.type !== 'key' || !Object.hasOwn(defaults, event.key)) return;
  const action = bindings[event.key] ?? (cloud ? cloudDefaults : defaults)[event.key];
  if (!Object.hasOwn(commands, action)) return;
  if (!focused && !preview) return log(`Ignored ${action}: Desktop is not focused.`);
  if (action === 'done') {
    if (event.key !== 'ACT06' || !cloud || !['USB', 'Bluetooth Low Energy'].includes(device)) return;
    if (preview) return log('Preview: mark session done');
    const [id] = commands.done;
    if (!(await api.getCommands(true)).includes(id)) throw Error('No done command available in this Desktop build.');
    if (!stillActive()) return;
    const view = await readView();
    if (view.bots || !/^[0-9a-f]{32}$/.test(view.session) || !stillActive()) return;
    // The toggle acts on the open chat, never selectedSession; refuse a different or ambiguous current Recent chat.
    const current = await currentRecent();
    if ((current !== view.session && current !== 'none') || !stillActive()) return;
    return run(id);
  }
  if (action === 'toggleBots') {
    if (!cloud || !readView) return;
    if (preview) return log('Preview: toggleBots');
    const view = await readView();
    if (!view || (stillActive && !stillActive())) return;
    return run('devin.desktopShell.navigate', togglePath(view, selectedSession));
  }
  if (action === 'approve' || action === 'decline') {
    if (event.key !== (action === 'approve' ? 'ACT07' : 'ACT08')) return;
    if (preview) return log(`Preview: request ${action}`);
    if (!['USB', 'Bluetooth Low Energy'].includes(device) || !composer)
      throw new Error('No physical Micro available for requests.');
    log(`Dispatch: request ${action}`);
    return composer(action);
  }
  if (['tab', 'shiftTab', 'enter'].includes(action)) {
    if (action === 'enter') {
      log(`${preview ? 'Preview' : 'Dispatch'}: Stop and send while recording, otherwise Enter`);
      if (preview) return;
      if (!composer) throw new Error('No composer helper available for Enter.');
      // Only a positive idle result authorizes Return. Errors, a busy helper,
      // and even an unacknowledged AX press must never trigger a second action.
      if (await composer('enter') !== 'Enter') return;
    }
    log(`${preview ? 'Preview' : 'Dispatch'}: keyboard ${action}`);
    if (preview) return;
    if (!keyboard) throw new Error(`No ${action} helper available.`);
    return keyboard(action);
  }
  if (cloud && (action === 'voice' || action === 'send')) {
    log(`${preview ? 'Preview' : 'Dispatch'}: composer ${action}`);
    if (preview) return;
    if (!composer) throw new Error(`No ${action} helper available.`);
    return composer(action);
  }
  const available = new Set(await api.getCommands(true));
  if (action === 'settings') return run('workbench.action.openSettings', '@ext:local-micro.devin-micro');
  if (cloud && action === 'new') return run('devin.desktopShell.navigate', '/?connector=devin-cloud');
  if (action === 'new' && available.has('devin.desktopShell.navigate') &&
      await run('devin.desktopShell.navigate', '/?connector=devin-cli')) return;
  const id = commands[action].find(name => available.has(name) && (!cloud || !name.startsWith('workbench.action.chat.')));
  if (!id) throw new Error(`No ${action} command available in this Desktop build.`);
  if (id === 'devin.prioritized.chat.openNewConversation') return run(id, false);
  return run(id);
}

module.exports = {dispatch, defaults, cloudDefaults, commands};
