import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

BRIDGE = Path(__file__).resolve().parents[1] / "bridge"
sys.path.insert(0, str(BRIDGE))
import micro
from micro import Board, hid


def event(name, session="one", prompt=None):
    return dict(hook_event_name=name, session_id=session, prompt_id=prompt)


class PadTest(unittest.TestCase):
    def test_reconnect_between_polls(self):
        server = micro.Server(False)
        self.addCleanup(server.sel.close)
        for transport in (hid.TRANSPORT_USB, hid.TRANSPORT_BLE):
            server.device = hid.Device(None, transport, registry_id=101)
            for identity in ((transport, 101), (transport, 102), None, ('other', 101)):
                server.next_check = 0
                with patch.object(hid, 'device_identity', return_value=identity), \
                     patch.object(server.device, 'send'), \
                     patch.object(server.device, 'request_stop') as stop:
                    server.tick()
                    self.assertEqual(stop.called, identity != (transport, 101))

    def test_dial_dispatches_once_on_release(self):
        server = micro.Server(False)
        self.addCleanup(server.sel.close)
        editor = object()
        down, up = micro.simulated('ENC_CLK', False)
        with patch.object(server, 'send') as send, patch.object(micro.time, 'monotonic') as clock:
            for source in ('local', 'cloud'):
                server.process(editor, dict(op='subscribe', source=source, focused=True))
                for duration, key in [(0.64, 'ENC_CLK'), (0.65, 'ENC_HOLD')]:
                    send.reset_mock()
                    clock.return_value = 0
                    server.receive_pad(down)
                    send.assert_not_called()
                    clock.return_value = duration
                    server.receive_pad(up)
                    server.receive_pad(up)
                    event = dict(type='key', key=key)
                    if source == 'cloud':
                        event['source'] = source
                    send.assert_called_once_with(editor, event)
            server.receive_pad(down)
            server.process(object(), dict(op='subscribe', source='local', focused=True))
            send.reset_mock()
            server.receive_pad(up)
            send.assert_not_called()
            self.assertIsNone(server.dial_down)

    def test_protocol(self):
        for transport, size, prefix in [(hid.TRANSPORT_USB, 63, [2]), (hid.TRANSPORT_BLE, 64, [6, 2])]:
            pad = micro.SimulatedPad(transport)
            self.assertEqual(pad.self_test(), {"version": "simulated"})
            leds = micro.led_message(Board().slots)
            pad.send(leds)
            self.assertEqual(pad.leds, leds)
            frames = hid.frame_message(json.dumps(leds), transport)
            self.assertGreater(len(frames), 1)
            for frame in frames:
                self.assertEqual(len(frame), size)
                self.assertTrue(frame.startswith(bytes(prefix)))
            self.assertEqual(hid.FrameDecoder().feed(b"not a packet"), [])

    def test_dedicated_usb_reports(self):
        pad = hid.Device(None, hid.TRANSPORT_USB, dedicated_usb=True)
        message = micro.led_message(Board().slots)
        with patch.object(pad, 'send_report') as send:
            pad.send(message)
        decoder = hid.FrameDecoder()
        decoded = []
        for call in send.call_args_list:
            frame, = call.args
            self.assertEqual(len(frame), 64)
            self.assertEqual(frame[:2], bytes([6, 2]))
            decoded.extend(decoder.feed(frame))
        self.assertEqual(decoded, [message])
        self.assertEqual(pad.transport, hid.TRANSPORT_USB)

    def test_reject_failed_health_check(self):
        pad = micro.SimulatedPad(hid.TRANSPORT_USB)
        with patch.object(pad, "request", return_value={"id": 1, "error": "unknown"}):
            self.assertIsNone(pad.self_test())

    def test_controls(self):
        for ble in (True, False):
            for key in micro.AGENTS + micro.CONTROLS + micro.DIRECTIONS:
                board = Board()
                received = [board.control(p) for p in micro.simulated(key, ble)]
                self.assertEqual(list(filter(None, received)), ["ACT10" if key == "ACT11" else key])
        self.assertIsNone(board.control({"method": hid.EVENT_JOYSTICK, "params": {"a": 1.4, "d": 1}}))
        press = lambda k: board.control(next(micro.simulated(k, False)))
        self.assertEqual(press("ACT10"), "ACT10")
        self.assertIsNone(press("ACT11"))
        self.assertEqual(press("UP"), "UP")
        self.assertIsNone(press("LEFT"))

    def test_slots_and_prompts(self):
        board = Board()
        for i in range(6):
            self.assertTrue(board.hook(event("SessionStart", str(i))))
        self.assertFalse(board.hook(event("SessionStart", "overflow")))
        self.assertEqual(board.action("AG05")["id"], "5")
        self.assertEqual(board.action("ENC_CW")["id"], "0")
        self.assertTrue(board.hook(event("SessionEnd", "5")))
        self.assertEqual(board.action("ENC_CC")["id"], "4")
        board.hook(event("UserPromptSubmit", "one", "a"))
        board.hook(event("UserPromptSubmit", "one", "b"))
        self.assertFalse(board.hook(event("Stop", "one", "a")))
        self.assertEqual(board.slots[5], {"id": "one", "state": "working"})
        self.assertFalse(board.hook(event("SessionStart", "../bad")))


class PipelineTest(unittest.TestCase):
    def cli(self, *args, data=None):
        return subprocess.check_output(self.cmd + list(args), env=self.env,
                                       input=json.dumps(data).encode(), timeout=5)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/tmp")
        self.addCleanup(tmp.cleanup)
        self.env = dict(os.environ, HOME=tmp.name)
        self.cmd = [sys.executable, str(BRIDGE / "micro.py")]
        self.path = tmp.name + "/.devin-micro/pad.sock"
        server = subprocess.Popen(self.cmd + ["serve", "--simulate"], env=self.env)
        self.addCleanup(server.wait, timeout=5)
        self.addCleanup(server.terminate)
        for _ in range(150):
            if Path(self.path).exists():
                return
            time.sleep(0.02)
        self.fail("no simulator socket")

    def editor(self):
        conn = socket.socket(socket.AF_UNIX)
        self.addCleanup(conn.close)
        conn.settimeout(2)
        conn.connect(self.path)
        stream = conn.makefile("rb")
        self.addCleanup(stream.close)
        conn.sendall(micro.wire({"op": "subscribe", "focused": True}))
        read = lambda: json.loads(stream.readline())
        self.assertEqual(read()["device"], "simulated")
        return conn, read

    def test_hook_to_leds_and_keys_to_editor(self):
        self.assertEqual(Path(self.path).parent.stat().st_mode & 0o777, 0o700)
        hook_config = json.loads(self.cli("hook-config"))["hooks"]
        self.assertEqual(set(hook_config), set(micro.EVENTS))
        first, read = self.editor()
        for name, state, color in [
            ("SessionStart", "idle", 0xFFFFFF), ("UserPromptSubmit", "working", 0x304FFE),
            ("PermissionRequest", "waiting", 0xFF6D00), ("PreToolUse", "working", 0x304FFE),
            ("PostToolUse", "tool-error", 0xFF0033), ("Stop", "stopped", 0xFFFFFF)
        ]:
            data = dict(event(name), prompt="private", tool_response={"success": False})
            self.assertEqual(self.cli("hook", data=data), b"")
            self.assertEqual(read()["slots"][0]["state"], state)
            snapshot = self.cli("status")
            self.assertNotIn(b"private", snapshot)
            light = json.loads(snapshot)["leds"]["p"][0]
            self.assertEqual((light["c"], light["e"]), (color, 1 if state == "idle" else 4))
            if state == "idle":
                self.cli("press", "AG00", "--ble")
                self.assertEqual(read(), {"type": "slot", "index": 0, "id": "one"})
                self.assertEqual(json.loads(self.cli("status"))["leds"]["p"][0]["e"], 4)
        _, read2 = self.editor()
        self.cli("press", "LEFT")
        self.assertEqual(read2()["key"], "LEFT")
        first.sendall(micro.wire({"op": "focus"}))
        self.assertEqual(read()["type"], "state")
        self.cli("press", "ACT09")
        self.assertEqual(read()["key"], "ACT09")
        self.cli("hook", data=event("SessionEnd"))
        self.assertEqual(read()["slots"], [None] * 6)
        self.assertEqual(json.loads(self.cli("status"))["leds"]["p"][0]["b"], 0)


if __name__ == "__main__":
    unittest.main()
