import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bridge'))
import micro


class BotRailTests(unittest.TestCase):
    def test_bot_slots_use_the_layer_gate_and_preserve_recent_selection(self):
        server = micro.Server(False)
        self.addCleanup(server.sel.close)
        server.device = Mock()
        server.send = Mock()
        server.gate.observe({'layer_index': 2})
        editor = object()
        server.process(editor, dict(op='subscribe', focused=True, source='cloud', sidebar=True))

        def refresh(rows, key=None, bots=True, layer=2):
            server.send.reset_mock()
            server.process(editor, dict(op='recent', generation=server.generation, rows=rows, key=key, bots=bots))
            server.gate.due = 0
            server.service_hardware()
            self.assertFalse(any(c.args[1]['type'] == 'slot' for c in server.send.call_args_list))
            server.receive_hardware(dict(id=server.gate.request, result={'layer_index': layer}))
            server.service_hardware()
            return [c.args[1] for c in server.send.call_args_list if c.args[1]['type'] == 'slot']

        sessions = [dict(id=str(i)*32, title='Session') for i in range(3)]
        bots = [dict(id=f'/bots/{i:032x}', title=f'Bot {i}') for i in range(6)]
        refresh(sessions, 'AG01', bots=False)
        for i, key in enumerate(micro.AGENTS):
            self.assertEqual(refresh(bots, key), [
                dict(type='slot', id=bots[i]['id'], index=i, tap=True, source='cloud')])
        self.assertEqual([entry['c'] for entry in server.lights()['p']], [0xA855F7] * 6)
        self.assertEqual(server.lights()['p'][5]['e'], 4)
        for missing in (bots[:2], [], sessions, [dict(id='/bots/../x', title='Bad')]):
            self.assertEqual(refresh(missing, 'AG05'), [])
            self.assertEqual(server.lights()['p'][5]['c'], 0)
        refresh(sessions[::-1], bots=False)
        self.assertEqual(server.snapshot()['selected'], 1)
        self.assertEqual(server.lights()['p'][1]['c'], 0xFFFFFF)
        self.assertEqual(refresh(bots, 'AG00', layer=1), [])
