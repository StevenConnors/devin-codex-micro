"""Local-only Codex Micro bridge. No network services, keystroke injection or firmware changes."""
import argparse
import contextlib
import fcntl
import json
import math
import os
from pathlib import Path
import re
import selectors
import shlex
import signal
import socket
import sys
import time

from vendor import codex_micro as hid
from cloud import Feed, sidebar_slots
from layers import LayerGate, Pointer, DEVIN_LAYER

ROOT = Path.home() / ".devin-micro"
SOCKET = str(ROOT / "pad.sock")
EVENTS = {
    "SessionStart": "idle", "UserPromptSubmit": "working", "PreToolUse": "working",
    "PermissionRequest": "waiting", "PostToolUse": "working", "Stop": "stopped",
    "SessionEnd": None,
}
# Agent emitters in https://learn.chatgpt.com/docs/features/codex-micro
COLORS = {
    "assigned": 0xFFFFFF, "idle": 0xFFFFFF, "unread": 0xFFFFFF, "stopped": 0xFFFFFF,
    "working": 0x304FFE,
    "waiting": 0xFF6D00,
    "review": 0x00FF4C,
    "error": 0xFF0033, "tool-error": 0xFF0033,
    "bot": 0xA855F7,
}
CONTROLS = ("ACT06", "ACT07", "ACT08", "ACT09", "ACT10", "ACT11", "ACT12",
            "ENC_CLK", "ENC_CW", "ENC_CC")
DIRECTIONS = ("RIGHT", "DOWN", "LEFT", "UP")
AGENTS = tuple("AG%02d" % i for i in range(6))


def wire(data):
    return (json.dumps(data, separators=(",", ":")) + "\n").encode()


def led_message(slots, selected=None):
    entries = []
    for i, slot in enumerate(slots):
        state = slot["state"] if slot else None
        color = COLORS.get(state, 0)
        pulse = color != 0 and i == selected
        entries.append(dict(id=i, c=color, b=0.75 if color else 0,
                            e=4 if pulse else 1, s=0.45, sk=0, sa=0))
    return hid.notification("v.oai.thstatus", entries)


class Board:
    def __init__(self):
        self.slots = [None] * 6
        self.turns = {}
        self.selected = None
        self.reset_inputs()

    def reset_inputs(self):
        self.armed = True
        self.last_wide = -1

    def hook(self, data):
        sid, event = data.get("session_id"), data.get("hook_event_name")
        if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", sid):
            return False
        if not isinstance(event, str) or event not in EVENTS:
            return False
        index = next((i for i, s in enumerate(self.slots) if s and s["id"] == sid), None)
        if event == "SessionEnd":
            if index is None:
                return False
            self.slots[index] = None
            self.turns.pop(sid, None)
            if self.selected == index:
                self.selected = None
            return True
        if index is None:
            if None not in self.slots:
                return False
            index = self.slots.index(None)
        prompt = data.get("prompt_id")
        if isinstance(prompt, str) and 0 < len(prompt) <= 128:
            if event == "UserPromptSubmit" or sid not in self.turns:
                self.turns[sid] = prompt
            elif self.turns[sid] != prompt:
                return False
        state = EVENTS[event]
        if event == "PostToolUse" and data.get("failed") is True:
            state = "tool-error"
        slot = dict(id=sid, state=state)
        if self.slots[index] == slot:
            return False
        self.slots[index] = slot
        return True

    def control(self, message):
        method = message.get("method", message.get("m"))
        p = message.get("params", message.get("p"))
        if not isinstance(p, dict):
            return
        if method == hid.EVENT_JOYSTICK:
            angle, distance = p.get("a"), p.get("d")
            if not all(type(v) in (float, int) and 0 <= v <= 1 for v in (angle, distance)):
                return
            if distance < 0.25:
                self.armed = True
            elif self.armed and distance >= 0.70:
                self.armed = False
                return DIRECTIONS[math.floor(angle * 4 + 0.5) % 4]
        elif method == hid.EVENT_KEY:
            key = p.get("k")
            if key in ("ENC_CW", "ENC_CC"):
                return key
            if p.get("act") != 1 or key not in AGENTS + CONTROLS:
                return
            if key in ("ACT10", "ACT11"):
                now = time.monotonic()
                if now - self.last_wide < 0.15:
                    return
                self.last_wide = now
                return "ACT10"
            return key

    def action(self, key):
        if key in AGENTS:
            target = AGENTS.index(key)
        elif key in ("ENC_CW", "ENC_CC"):
            occupied = [i for i, s in enumerate(self.slots) if s]
            if not occupied:
                return {"type": "key", "key": key}
            forward = key == "ENC_CW"
            start = occupied.index(self.selected) if self.selected in occupied else (-1 if forward else 0)
            target = occupied[(start + (1 if forward else -1)) % len(occupied)]
        else:
            return {"type": "key", "key": key}
        slot = self.slots[target]
        if slot:
            self.selected = target
        return {"type": "slot", "index": target, "id": slot["id"] if slot else None}


def simulated(key, ble):
    if key in DIRECTIONS:
        payloads = [hid.notification(hid.EVENT_JOYSTICK, {"a": a, "d": d})
                    for a, d in ((DIRECTIONS.index(key) / 4, 1), (0, 0))]
    else:
        payloads = [hid.notification(hid.EVENT_KEY, {"k": key, "act": act})
                    for act in (1, 0)] if key not in ("ENC_CW", "ENC_CC") else [
                        hid.notification(hid.EVENT_KEY, {"k": key, "act": 0})]
    decoder = hid.FrameDecoder()
    for payload in payloads:
        for frame in hid.frame_message(json.dumps(payload), hid.TRANSPORT_BLE if ble else hid.TRANSPORT_USB):
            yield from decoder.feed(frame)


class SimulatedPad(hid.Device):
    def __init__(self, transport):
        super().__init__(None, transport)
        self.host = hid.FrameDecoder()
        self.leds = None

    def send_report(self, report):
        for msg in self.host.feed(report):
            if msg["m"] == "device.status":
                reply = {"id": msg["id"], "result": {"version": "simulated"}}
                for frame in hid.frame_message(json.dumps(reply), self.transport):
                    for event in self._decoder.feed(frame):
                        self._on_event(event)
            elif msg["m"] == "v.oai.thstatus":
                self.leds = msg

    def stream(self, on_event, seconds, on_tick, tick_interval):
        self._on_event = on_event
        on_tick()
        self._on_event = None

    def close(self):
        self._closed = True


class Server:
    def __init__(self, simulation):
        self.simulation = simulation
        self.gate = LayerGate()
        self.pointer = Pointer()
        self.pointer_clients = set()
        self.generation = 0
        self.board = Board()
        self.remote = Board()
        self.feed = Feed()
        self.cloud_clients = set()
        self.sidebar_clients = set()
        self.keyboard_clients = set()
        self.sidebar = Board()
        self.bots = Board()
        self.sidebar_view = self.sidebar
        self.sidebar_status = "loading"
        self.dial_down = None
        self.sel = selectors.DefaultSelector()
        self.editors = []
        self.versions = {}
        self.buffers = {}
        self.device = None
        self.status = "simulated" if simulation else "offline"
        if simulation:
            self.device = SimulatedPad(hid.TRANSPORT_USB)
            if not self.device.self_test():
                raise hid.DeviceError("Simulator failed device.status")
            self.device.send(led_message(self.board.slots))
        self.dirty = False
        self.running = True

    @property
    def active(self):
        return self.for_editor(self.editors[-1] if self.editors else None)

    def for_editor(self, editor):
        if editor in self.sidebar_clients:
            return self.sidebar_view
        return self.remote if editor in self.cloud_clients else self.board

    @property
    def devin_active(self):
        return self.simulation or self.gate.layer == DEVIN_LAYER

    def layer_changed(self):
        self.generation += 1
        self.pointer.reset()
        self.dial_down = None
        self.board.reset_inputs()
        self.dirty = self.devin_active
        self.broadcast()

    def receive_hardware(self, payload):
        previous = self.gate.layer
        if self.gate.accept(payload):
            if self.gate.layer != previous:
                self.layer_changed()
            return
        if not self.devin_active or not self.editors:
            return
        method = payload.get('method', payload.get('m'))
        if method == hid.EVENT_JOYSTICK and self.editors[-1] in self.pointer_clients:
            self.pointer.sample(payload.get('params', payload.get('p')))
        elif method == hid.EVENT_KEY:
            self.gate.queue((self.editors[-1], payload))

    def service_hardware(self):
        if self.gate.confirmed and time.monotonic() >= self.gate.deadline:
            self.gate.reset()
            self.layer_changed()
        if self.gate.confirmed:
            self.pointer.confirm(self.gate.sent)
            for editor, event in self.gate.drain():
                if not self.editors or self.editors[-1] is not editor:
                    continue
                if event.get('type') == 'slot':
                    slot = self.sidebar_view.slots[event['index']]
                    if self.active is self.sidebar_view and slot and slot['id'] == event['id']:
                        self.send(editor, event)
                else:
                    self.receive_pad(event)
            if self.dirty and self.devin_active:
                self.device.send(self.lights())
                self.dirty = False
        previous = self.gate.layer
        now = time.monotonic()
        delta = self.pointer.step(now)
        if (delta and self.devin_active and self.editors and
                self.editors[-1] in self.pointer_clients):
            self.send(self.editors[-1], dict(type='pointer', dx=delta[0], dy=delta[1],
                                             generation=self.generation, timestamp=int(time.time() * 1000)))
        moving = self.pointer.speed and now >= self.pointer.valid_until - 0.10
        self.gate.poll(self.device, urgent=self.devin_active and (self.dirty or moving))
        if previous != self.gate.layer:
            self.layer_changed()

    def lights(self):
        return led_message(self.active.slots, self.active.selected)

    def refresh_lights(self):
        if self.simulation:
            self.device.send(self.lights())
        else:
            self.dirty = True

    def refresh(self):
        self.refresh_lights()
        self.broadcast()

    def poll_cloud(self):
        if not (self.cloud_clients - self.sidebar_clients) or not self.device or self.simulation:
            return
        previous = self.feed.status
        slots = self.feed.poll()
        if slots is None or (slots == self.remote.slots and previous == self.feed.status):
            return
        index = self.remote.selected
        sid = self.remote.slots[index]['id'] if index is not None else None
        self.remote.slots = slots
        self.remote.selected = next((i for i, s in enumerate(slots) if s and s['id'] == sid), None)
        self.refresh()

    def close(self, conn):
        before = self.active
        if self.dial_down and self.dial_down[0] is conn:
            self.dial_down = None
        if conn in self.editors:
            self.editors.remove(conn)
        self.cloud_clients.discard(conn)
        self.versions.pop(conn, None)
        self.sidebar_clients.discard(conn)
        self.keyboard_clients.discard(conn)
        if conn in self.pointer_clients:
            self.pointer_clients.discard(conn)
            self.pointer.reset()
        if self.active is not before:
            self.dirty = True
        if conn in self.buffers:
            self.sel.unregister(conn)
            del self.buffers[conn]
        conn.close()

    def send(self, conn, data):
        try:
            conn.sendall(wire(data))
        except OSError:
            self.close(conn)

    def snapshot(self, editor=None):
        board = self.active if editor is None else self.for_editor(editor)
        cloud = board is not self.board
        status = self.sidebar_status if board is self.sidebar_view else self.feed.status
        return dict(type='state', slots=board.slots, device=self.status,
                    layer=self.gate.layer, devinActive=self.devin_active, generation=self.generation,
                    source='cloud' if cloud else 'local', selected=board.selected,
                    feed=status if cloud else 'ready')

    def broadcast(self):
        for editor in self.editors[:]:
            self.send(editor, self.snapshot(editor))

    def receive_pad(self, payload):
        key = self.board.control(payload)
        if not self.editors:
            return
        editor = self.editors[-1]
        if key == 'ENC_CLK':
            self.dial_down = (editor, time.monotonic())
            return
        params = payload.get('params', payload.get('p'))
        if (payload.get('method', payload.get('m')) == hid.EVENT_KEY
                and isinstance(params, dict) and params.get('k') == 'ENC_CLK'
                and params.get('act') == 0 and self.dial_down):
            origin, start = self.dial_down
            self.dial_down = None
            if editor is origin:
                key = 'ENC_HOLD' if time.monotonic() - start >= 0.65 else 'ENC_CLK'
        if key:
            board = self.active
            if editor in self.keyboard_clients and key in ('ENC_CW', 'ENC_CC'):
                self.send(editor, dict(type='key', key=key, source='local' if board is self.board else 'cloud'))
                return
            if board is self.sidebar_view and key in AGENTS + ('ENC_CW', 'ENC_CC'):
                self.send(editor, {'type': 'recent', 'key': key, 'generation': self.generation})
                return
            previous = board.selected
            action = board.action(key)
            if board is self.board:
                if board.selected != previous:
                    self.refresh_lights()
            else:
                action['source'] = 'cloud'
                if key in AGENTS:
                    action['tap'] = True
                if action['type'] == 'slot':
                    if self.feed.status != 'ready':
                        action = {'type': 'key', 'key': 'ENC_CLK', 'source': 'cloud'}
                    else:
                        self.refresh()
            self.send(editor, action)

    def process(self, conn, data):
        op = data.get("op")
        if op == "subscribe" or (op == "focus" and conn in self.editors):
            if op == 'subscribe':
                self.versions[conn] = data.get('version')
                self.cloud_clients.discard(conn)
                self.sidebar_clients.discard(conn)
                self.keyboard_clients.discard(conn)
                self.pointer_clients.discard(conn)
                if data.get('pointer') is True and not self.simulation:
                    self.pointer_clients.add(conn)
                if data.get('keyboard') is True:
                    self.keyboard_clients.add(conn)
                if data.get('source') == 'cloud' and not self.simulation:
                    self.cloud_clients.add(conn)
                    if data.get('sidebar') is True:
                        self.sidebar_clients.add(conn)
            self.pointer.reset()
            if conn in self.editors:
                self.editors.remove(conn)
            if data.get("focused") is True or op == "focus":
                self.editors.append(conn)
            else:
                self.editors.insert(0, conn)
            self.dirty = True
            self.send(conn, self.snapshot(conn))
            return
        if op == 'recent' and conn in self.sidebar_clients:
            if conn is not self.editors[-1] or data.get('generation', self.generation) != self.generation:
                return
            previous = self.sidebar_view.slots, self.sidebar_view.selected, self.sidebar_status
            bots = data.get('bots') is True
            board = self.sidebar_view = self.bots if bots else self.sidebar
            selected = board.slots[board.selected]['id'] if board.selected is not None else None
            try:
                rows = data.get('rows')
                board.slots = sidebar_slots(rows, bots)
                current = [row['id'] for row in rows if row.get('selected') is True]
                if len(current) == 1:
                    selected = current[0]
                self.sidebar_status = 'ready'
            except ValueError:
                board.slots = [None] * 6
                self.sidebar_status = 'unavailable'
            board.selected = next((i for i, s in enumerate(board.slots) if s and s['id'] == selected), None)
            key = data.get('key')
            if not key and previous == (board.slots, board.selected, self.sidebar_status):
                return
            if (self.devin_active and data.get('generation') == self.generation and
                    key in AGENTS + ('ENC_CW', 'ENC_CC') and any(board.slots)):
                action = board.action(key)
                if action.get('id'):
                    self.gate.queue((conn, dict(action, source='cloud', tap=key in AGENTS)))
            self.refresh()
            return
        if op == 'select' and conn in self.cloud_clients:
            board = self.for_editor(conn)
            for i, slot in enumerate(board.slots):
                if slot and slot['id'] == data.get('id'):
                    board.selected = i
                    self.refresh()
                    break
            return
        if op == 'hook' and self.board.hook(data):
            self.refresh()
        elif op == "press" and self.simulation and data.get("key") in CONTROLS + AGENTS + DIRECTIONS:
            for event in simulated(data["key"], data.get("ble")):
                self.receive_pad(event)
        elif op == "status":
            leds = self.device.leds if self.simulation else self.lights()
            self.send(conn, dict(self.snapshot(), editors=len(self.editors), cloudEditors=len(self.cloud_clients),
                                 extension=self.versions.get(self.editors[-1]) if self.editors else None,
                                 pointerReady=self.devin_active and bool(self.editors) and self.editors[-1] in self.pointer_clients,
                                 leds=leds if self.devin_active else None))
        self.close(conn)

    def pump(self, timeout=0):
        for item, _ in self.sel.select(timeout):
            conn = item.fileobj
            if item.data == "listener":
                client, _ = conn.accept()
                if len(self.buffers) >= 64:
                    client.close()
                    continue
                client.setblocking(False)
                self.sel.register(client, selectors.EVENT_READ)
                self.buffers[client] = b""
                continue
            if conn not in self.buffers:
                continue
            try:
                chunk = conn.recv(4096)
                if not chunk:
                    self.close(conn)
                    continue
                buf = self.buffers[conn] + chunk
                if len(buf) > 8192:
                    self.close(conn)
                    continue
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    data = json.loads(line)
                    if not isinstance(data, dict):
                        raise ValueError()
                    self.process(conn, data)
                    if conn not in self.buffers:
                        break
                if conn in self.buffers:
                    self.buffers[conn] = buf
            except (ValueError, OSError, RecursionError):
                self.close(conn)

    def tick(self):
        self.pump()
        if not self.running:
            self.device.request_stop()
            return
        self.poll_cloud()
        self.service_hardware()
        if time.monotonic() >= self.next_check:
            self.next_check = time.monotonic() + 2
            if hid.device_identity() != (self.device.transport, self.device.registry_id):
                self.device.request_stop()

    def run(self):
        next_try = 0
        while self.running:
            self.pump(0.1)
            if self.simulation or time.monotonic() < next_try:
                continue
            try:
                pad = hid.open_device()
                if pad:
                    with pad:
                        status = pad.self_test()
                        if not status:
                            raise hid.DeviceError("No device.status reply")
                        self.device = pad
                        self.status = pad.transport
                        self.gate.observe(status)
                        self.next_check = time.monotonic() + 2
                        self.layer_changed()
                        pad.stream(self.receive_hardware, on_tick=self.tick, tick_interval=0.025)
            except (hid.DeviceError, OSError) as error:
                print(error, file=sys.stderr)
            finally:
                if self.device:
                    self.device = None
                    self.status = "offline"
                    self.gate.reset()
                    self.layer_changed()
                next_try = time.monotonic() + 2


def serve(simulation):
    if not simulation and not hid.is_supported():
        sys.exit("Direct HID requires macOS. Use serve --simulate instead.")
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, exist_ok=True)
    if ROOT.is_symlink() or ROOT.stat().st_uid != os.getuid():
        sys.exit("Unsafe bridge directory")
    ROOT.chmod(0o700)
    server = Server(simulation)
    with (ROOT / "lock").open("a") as lock, socket.socket(socket.AF_UNIX) as listener:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            sys.exit("Already running. Stop the other bridge first.")
        with contextlib.suppress(FileNotFoundError):
            os.unlink(SOCKET)
        listener.bind(SOCKET)
        listener.listen(16)
        server.sel.register(listener, selectors.EVENT_READ, "listener")
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: setattr(server, "running", False))
        try:
            server.run()
        finally:
            os.unlink(SOCKET)


def request(data):
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(0.4)
        client.connect(SOCKET)
        client.sendall(wire(data))
        return client.makefile("rb").readline(8192)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="op", required=True)
    commands.add_parser("serve").add_argument("--simulate", action="store_true")
    commands.add_parser("hook")
    commands.add_parser("hook-config")
    commands.add_parser("status")
    press = commands.add_parser("press")
    press.add_argument("key", choices=CONTROLS + AGENTS + DIRECTIONS)
    press.add_argument("--ble", action="store_true")
    args = parser.parse_args()
    if args.op == "serve":
        serve(args.simulate)
    elif args.op == "hook-config":
        cmd = " ".join(shlex.quote(x) for x in (sys.executable, str(Path(__file__).resolve()), "hook"))
        group = [{"hooks": [{"type": "command", "command": cmd, "timeout": 3}]}]
        print(json.dumps({"hooks": {event: group for event in EVENTS}}, indent=2))
    elif args.op == "hook":
        with contextlib.suppress(ValueError, OSError, RecursionError):
            data = json.load(sys.stdin)
            if isinstance(data, dict):
                result = data.get("tool_response")
                request(dict(op="hook", session_id=data.get("session_id"),
                             prompt_id=data.get("prompt_id"),
                             failed=isinstance(result, dict) and result.get("success") is False,
                             hook_event_name=data.get("hook_event_name")))
    else:
        try:
            if args.op == "press" and json.loads(request({"op": "status"}))["device"] != "simulated":
                sys.exit("Start with serve --simulate to enable synthetic input")
            response = request(vars(args))
            if response:
                print(json.dumps(json.loads(response), indent=2))
        except OSError:
            sys.exit("Bridge unavailable. Start with serve first.")


if __name__ == "__main__":
    main()
