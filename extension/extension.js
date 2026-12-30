'use strict';

const execFile = require('node:util').promisify(require('node:child_process').execFile);
const net = require('node:net');
const os = require('node:os');
const path = require('node:path');
const vscode = require('vscode');
const {dispatch} = require('./actions');

function activate(context) {
  const {window, commands, workspace, StatusBarAlignment} = vscode;
  const output = window.createOutputChannel('Devin Micro');
  const status = window.createStatusBarItem(StatusBarAlignment.Left, 5);
  status.command = 'devinMicro.slots';
  let socket, retry, disposed = false;
  let state, lastAction = '', lastTap, capabilities = '';
  const subscribe = () => {
    if (socket?.readyState !== 'open') return;
    const source = workspace.getConfiguration('devinMicro').get('source', 'cloud');
    socket.write(JSON.stringify({op: 'subscribe', focused: window.state.focused, source, sidebar: true, keyboard: true,
      pointer: !workspace.getConfiguration('devinMicro').get('preview', false)}) + '\n');
    if (source === 'cloud' && window.state.focused) void recent();
  };
  let pendingRows;
  async function recent(key, notify = false, generation = state?.generation) {
    const peer = socket;
    if (peer?.readyState !== 'open') return;
    let rows = null;
    try {
      pendingRows ??= execFile(path.join(__dirname, 'recent'), [], {timeout: 2000})
        .finally(() => { pendingRows = undefined; });
      const {stdout} = await pendingRows;
      const result = JSON.parse(stdout);
      rows = result.map(row => {
        const id = decodeURIComponent(row.id);
        if (!/^(?:[0-9a-f]{32}|acp\/devin-cli\/[a-zA-Z0-9_-]{1,128})$/.test(id)) throw Error('Unsupported session');
        return {id, state: row.state, selected: row.selected === true, title: Array.from(row.title).slice(0, 72).join('')};
      });
    } catch (err) {
      log(`Recent lookup failed (${err.code || 'invalid row'}).`);
    }
    if (socket !== peer || peer.readyState !== 'open' ||
        workspace.getConfiguration('devinMicro').get('source', 'cloud') !== 'cloud') return;
    if (generation !== undefined && generation !== state?.generation) return;
    peer.write(JSON.stringify({op: 'recent', rows, key, generation}) + '\n');
    if (!rows?.length) {
      if (notify) void window.showInformationMessage('Micro: Show the Recent list in the Agents sidebar.');
      return;
    }
    return rows;
  }
  const refreshRows = setInterval(() => {
    if (!disposed && !pendingRows && window.state.focused && state?.source === 'cloud' &&
        state?.devinActive && socket?.readyState === 'open') void recent();
  }, 5000);
  async function inspectCommands() {
    const names = (await commands.getCommands(true)).filter(id => id.startsWith('devin.webapp.')).sort().join(' ');
    if (names && capabilities !== names) {
      capabilities = names;
      log(`Webapp commands: ${names}`);
    }
  }
  const log = line => output.appendLine(line);
  function update(value) {
    const changed = value?.generation !== state?.generation;
    if (changed || !value?.devinActive) {
      lastTap = undefined;
      composerController?.abort();
      stopKeyboard();
    }
    state = value;
    if (changed && value?.devinActive && value.source === 'cloud' && window.state.focused) void recent();
    status.text = `$(keyboard) Micro  ${state ? `${state.slots.filter(Boolean).length}/6` : 'disconnected'}`;
    status.tooltip = state ? `Codex Micro: ${state.device} · layer ${state.layer ?? "unknown"} · ${state.devinActive ? "Devin" : "paused"} · ${state.source} · ${state.feed}` : 'Start the Devin Micro bridge';
    status.show();
  }
  let keyProcess;
  function stopKeyboard() {
    const child = keyProcess;
    keyProcess = undefined;
    child?.kill();
  }
  function keyboard(action, pointer) {
    if (disposed || (!pointer && !window.state.focused) || workspace.getConfiguration('devinMicro').get('preview', false)) return;
    if (!keyProcess) {
      const child = require('node:child_process').spawn(path.join(__dirname, 'keyboard'), [], {
        stdio: ['pipe', 'pipe', 'ignore']
      });
      keyProcess = child;
      const failed = () => {
        if (child !== keyProcess) return;
        stopKeyboard();
        log('Keyboard helper unavailable.');
      };
      child.on('error', failed);
      child.stdin.on('error', failed);
      child.on('close', () => { if (keyProcess === child) keyProcess = undefined; });
      require('node:readline').createInterface({input: child.stdout}).on('line', line => {
        log(`Keyboard: ${line}`);
        if (line.includes('Accessibility')) window.setStatusBarMessage(`Micro: ${line}`, 4000);
      });
    }
    if (pointer) {
      if (!keyProcess.stdin.writableNeedDrain)
        keyProcess.stdin.write(`${pointer.timestamp} move ${pointer.dx} ${pointer.dy}\n`);
    } else keyProcess.stdin.write(`${Date.now()} ${action}\n`);
  }
  let lastDecision = 0, lastVoiceSend = 0, composerController;
  async function composer(action) {
    if (composerController || !window.state.focused) return log('Ignored concurrent or unfocused composer action.');
    if (action === 'enter' && (!state?.devinActive || state.layer !== 2 || Date.now() - lastVoiceSend < 1000))
      return log('Ignored inactive or repeated Enter.');
    const decision = action === 'approve' || action === 'decline';
    if (decision) {
      if (Date.now() - lastDecision < 1000) return log('Ignored repeated decision.');
      lastDecision = Date.now();
    }
    composerController = new AbortController();
    const {signal} = composerController;
    const start = Date.now();
    try {
      const {stdout} = await execFile(path.join(__dirname, 'composer'), [action], {
        timeout: 2500, signal
      });
      if (signal.aborted) return;
      const result = stdout.trim();
      if (action === 'enter' && result === 'Enter') {
        if (Date.now() - start > 500) return log('Ignored stale Enter.');
        return result;
      }
      if (result === 'Stop and send' || result === 'Send voice message') lastVoiceSend = Date.now();
      log(`Pressed: ${result}`);
    } catch (error) {
      if (signal.aborted) return;
      const reason = error.stdout?.trim() || 'Could not reach the composer.';
      log(`Composer: ${reason}`);
      window.setStatusBarMessage(`Micro: ${reason}`, 4000);
      if (reason.includes('Accessibility')) void window.showWarningMessage(`Micro: ${reason}`);
    } finally {
      composerController = undefined;
    }
  }
  const cancelled = Symbol('cancelled');
  async function route(event) {
    try {
      const config = workspace.getConfiguration('devinMicro');
      if (event.type === 'slot') composerController?.abort();
      if (event.source === 'cloud' && event.type === 'slot' && event.id && event.tap) {
        log(`Recent key ${event.index + 1}`);
        const now = Date.now();
        if (lastTap?.id === event.id && now - lastTap.time <= 350) {
          lastTap = undefined;
          if (!config.get('preview', false) && !window.state.focused) {
            require('node:child_process').execFile('/usr/bin/open', ['-a', 'Devin'], err => {
              if (err) log('Could not bring Devin forward.');
            });
          }
          return;
        }
        lastTap = {id: event.id, time: now};
      }
      const peer = socket, generation = state?.generation;
      const guardedCommands = {
        getCommands: (...args) => commands.getCommands(...args),
        executeCommand: (...args) => {
          if (disposed || peer !== socket || peer?.readyState !== 'open' ||
              generation !== state?.generation || !state?.devinActive ||
              workspace.getConfiguration('devinMicro').get('preview', false) ||
              (event.type !== 'slot' && !window.state.focused)) throw cancelled;
          return commands.executeCommand(...args);
        }
      };
      await dispatch(guardedCommands, event, {
        bindings: config.get('bindings', {}), preview: config.get('preview', false),
        focused: window.state.focused, composer, keyboard, device: state?.device
      }, line => { lastAction = line; log(line); });
    } catch (err) {
      if (err === cancelled) return;
      lastAction = 'Dispatch failed';
      log(`${lastAction}: ${err.message}`);
      if (err.message.startsWith('No ')) {
        void window.showInformationMessage(`Micro: ${err.message}`, 'Settings').then(choice => {
          if (choice) return commands.executeCommand('workbench.action.openSettings', '@ext:local-micro.devin-micro');
        });
      } else window.setStatusBarMessage('Micro: command unavailable. See Devin Micro log.', 4000);
    }
  }
  async function pick() {
    if (!state) return window.showInformationMessage('Start the Devin Micro bridge to connect.');
    const {source, device} = state;
    const selectedId = state.slots[state.selected]?.id;
    const cloud = source === 'cloud';
    const slots = cloud ? await recent(undefined, true) : state.slots;
    if (!slots) return;
    const choice = await window.showQuickPick(slots.map((slot, index) => ({
      label: `${index + 1}   ${slot ? (slot.title || slot.state) : 'Empty'}`,
      description: cloud ? (slot.id === selectedId ? 'Last selected' : '') : slot?.id ?? '',
      index, id: slot?.id ?? null
    })), {title: `Devin Micro · ${device} · ${cloud ? 'Visible Recent chats' : 'Local'}`, placeHolder: 'Choose an agent key'});
    if (!choice || state?.source !== source || (!cloud && !choice.id)) return;
    const index = choice.index;
    if (slots[index]?.id !== choice.id || (!cloud && state.slots[index]?.id !== choice.id)) return;
    if (cloud && choice.id) socket.write(JSON.stringify({op: 'select', id: choice.id}) + '\n');
    await route({type: 'slot', source, index, id: choice.id});
  }
  function connect() {
    const peer = net.createConnection(path.join(os.homedir(), '.devin-micro', 'pad.sock'));
    socket = peer;
    let buffer = '';
    peer.setEncoding('utf8');
    peer.on('connect', () => {
      log(`Bridge connected (extension ${require('./package.json').version})`);
      subscribe();
      void inspectCommands();
    });
    peer.on('data', data => {
      buffer += data;
      let end;
      while ((end = buffer.indexOf('\n')) !== -1) {
        try {
          const event = JSON.parse(buffer.slice(0, end));
          if (event.type === 'state' && Array.isArray(event.slots) && event.slots.length === 6) {
            update(event);
          } else if (event.type === 'pointer') {
            if (state?.devinActive && state.layer === 2 && state.generation === event.generation &&
                Number.isSafeInteger(event.timestamp) && Date.now() - event.timestamp < 120 &&
                [event.dx, event.dy].every(n => Number.isFinite(n) && Math.abs(n) <= 45)) {
              keyboard('move', event);
            }
          } else if (state?.source === 'cloud' && event.type === 'recent') {
            composerController?.abort();
            if (state.devinActive && event.generation === state.generation) void recent(event.key, true, event.generation);
          } else if (state?.devinActive) {
            void route(event);
          }
        } catch { return peer.destroy(); }
        buffer = buffer.slice(end + 1);
      }
      if (buffer.length > 8192) peer.destroy();
    });
    peer.on('error', err => {
      if (!['ENOENT', 'ECONNREFUSED'].includes(err.code)) log(`Socket: ${err.code}`);
    });
    peer.on('close', () => {
      composerController?.abort();
      stopKeyboard();
      if (disposed) return;
      if (state) log('Bridge disconnected');
      update(null);
      retry = setTimeout(connect, 1500);
    });
  }
  context.subscriptions.push(
    status, output, commands.registerCommand('devinMicro.slots', pick),
    commands.registerCommand('devinMicro.log', () => output.show()),
    workspace.onDidChangeConfiguration(e => {
      if (e.affectsConfiguration('devinMicro.source') || e.affectsConfiguration('devinMicro.preview')) {
        composerController?.abort();
        stopKeyboard();
        subscribe();
      }
    }),
    window.onDidChangeWindowState(({focused}) => {
      if (!focused) { composerController?.abort(); stopKeyboard(); }
      if (focused && socket?.readyState === 'open') {
        socket.write('{"op":"focus"}\n');
        if (state?.source === 'cloud') void recent();
      }
    }),
    {dispose() { disposed = true; clearInterval(refreshRows); composerController?.abort(); stopKeyboard(); clearTimeout(retry); socket?.destroy(); }}
  );
  update(null);
  connect();
  return {diagnostics: () => ({device: state?.device, states: state?.slots.map(s => s?.state), lastAction})};
}

module.exports = {activate};
