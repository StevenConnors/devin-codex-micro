import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bridge'))
import cloud
import micro


def row(i):
    return dict(id=f'devin-{i:032x}', last_activity_at=i, title=f'Chat {i}', state=None)


class CloudTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'darwin', 'requires macOS')
    def test_recent_accessibility_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / 'recent-test'
            subprocess.run(['clang', '-Wall', '-Werror', '-fobjc-arc', '-framework', 'Cocoa',
                            '-framework', 'ApplicationServices', '-framework', 'CoreGraphics',
                            Path(__file__).with_name('recent.m'), '-o', binary], check=True)
            subprocess.run([binary], check=True)

    def test_sidebar_badges_and_fallback(self):
        states = ['review', 'working', 'waiting', 'assigned', 'unread', 'error']
        rows = [dict(id=f'{i:032x}', title='Open pull request', state=state)
                for i, state in enumerate(states)]
        slots = cloud.sidebar_slots(rows)
        self.assertEqual([s['state'] for s in slots], states)
        for selected in [None, *range(6)]:
            lights = micro.led_message(slots, selected)['p']
            self.assertEqual([p['c'] for p in lights],
                             [0x00FF4C, 0x304FFE, 0xFF6D00, 0xFFFFFF, 0xFFFFFF, 0xFF0033])
            self.assertEqual([p['e'] for p in lights], [4 if i == selected else 1 for i in range(6)])
        rows[0].pop('state')
        rows[1]['state'] = 'unexpected'
        rows[2]['state'] = None
        slots = cloud.sidebar_slots(rows[:3])
        self.assertEqual([s['state'] for s in slots[:3]], ['assigned'] * 3)
        empty = micro.led_message(slots, 3)['p'][3]
        self.assertEqual((empty['c'], empty['b'], empty['e']), (0, 0, 1))

    def test_recent(self):
        rows = [row(i) for i in range(10)] + [row(9), dict(row(50), id='../other')]
        slots = cloud.recent(rows)
        self.assertEqual([s['title'] for s in slots], [f'Chat {i}' for i in range(9, 3, -1)])
        self.assertEqual(slots[0]['id'], '0'*31+'9')
        self.assertEqual(cloud.recent([row(1)])[1:], [None]*5)
        self.assertEqual(cloud.recent([dict(row(1), state='waiting')])[0]['state'], 'waiting')
        self.assertEqual(cloud.recent([]), [None]*6)
        with self.assertRaises(ValueError):
            cloud.recent([{'id': 'bad'}])

    def test_cloud_editor_and_legacy_editor(self):
        server = micro.Server(False)
        self.addCleanup(server.sel.close)
        server.device = object()
        old, new = object(), object()
        with patch.object(server, 'send') as send, patch.object(server.feed, 'poll') as poll:
            server.process(old, dict(op='subscribe', focused=True))
            server.process(new, dict(op='subscribe', focused=True, source='cloud'))
            server.feed.status = 'ready'
            poll.return_value = cloud.recent([row(1), row(2)])
            server.poll_cloud()
            for msg in micro.simulated('AG00', False):
                server.receive_pad(msg)
            send.assert_called_with(new, dict(type='slot', index=0, id=f'{2:032x}', source='cloud', tap=True))
            poll.return_value = cloud.recent([row(1), row(2), row(3)])
            server.poll_cloud()
            self.assertEqual(server.remote.selected, 1)
            self.assertEqual(server.lights()['p'][1]['e'], 4)
            server.process(old, dict(op='focus'))
            self.assertEqual(server.snapshot()['slots'], [None]*6)
            server.process(new, dict(op='focus'))
            for msg in micro.simulated('ENC_CLK', False):
                server.receive_pad(msg)
            send.assert_called_with(new, dict(type='key', key='ENC_CLK', source='cloud'))

    def test_visible_recent_order_and_changes(self):
        server = micro.Server(False)
        self.addCleanup(server.sel.close)
        server.device = Mock()
        server.gate.observe({'layer_index': 2})
        editor = object()
        rows = [dict(id=f'{i:032x}', title=title) for i, title in enumerate(
            ('First', 'Child', 'Second', 'Child', 'Third', 'Fourth', 'Fifth', 'Sixth'))]
        with patch.object(server, 'send') as send, patch.object(server.feed, 'poll') as poll:
            server.process(editor, dict(op='subscribe', source='cloud', sidebar=True, focused=True))
            server.poll_cloud()
            poll.assert_not_called()
            for i, key in enumerate(micro.AGENTS):
                send.reset_mock()
                for event in micro.simulated(key, False):
                    server.receive_pad(event)
                send.assert_called_once_with(editor, dict(type='recent', key=key, generation=server.generation))
                server.process(editor, dict(op='recent', key=key, rows=rows[:6], generation=server.generation))
                server.service_hardware()
                server.receive_hardware(dict(id=server.gate.request, result={'layer_index': 2}))
                server.service_hardware()
                send.assert_any_call(editor, dict(type='slot', index=i, id=rows[i]['id'], source='cloud', tap=True))
                self.assertEqual(server.snapshot()['selected'], i)
            collapsed = [rows[i] for i in (0, 2, 4, 5, 6, 7)]
            collapsed[3]['state'] = 'waiting'
            server.process(editor, dict(op='recent', rows=collapsed))
            self.assertEqual(server.snapshot()['selected'], 3)
            lights = server.lights()['p']
            self.assertEqual((lights[3]['c'], lights[3]['e']), (0xFF6D00, 4))
            self.assertEqual(lights[5]['e'], 1)
            server.process(editor, dict(op='select', id=collapsed[0]['id']))
            self.assertEqual(server.lights()['p'][0]['e'], 4)
            self.assertEqual(server.lights()['p'][3]['e'], 1)
            server.process(editor, dict(op='select', id=collapsed[3]['id']))
            server.process(editor, dict(op='recent', rows=collapsed, key='ENC_CW', generation=server.generation))
            self.assertEqual(server.snapshot()['selected'], 4)
            for missing in (None, [], rows[:1], [dict(id='../bad', title='Bad')]):
                send.reset_mock()
                server.process(editor, dict(op='recent', rows=missing, key='AG05', generation=server.generation))
                self.assertFalse(any(c.args[1]['type'] == 'slot' for c in send.call_args_list))
                self.assertIsNone(server.snapshot()['selected'])
            other = object()
            server.process(other, dict(op='subscribe', focused=True))
            send.reset_mock()
            server.process(editor, dict(op='recent', rows=rows[:6], key='AG00'))
            send.assert_not_called()

    def test_keyboard_turns_do_not_select_sessions(self):
        server = micro.Server(False)
        self.addCleanup(server.sel.close)
        editor = object()
        with patch.object(server, 'send') as send:
            for source in ('cloud', 'local'):
                server.process(editor, dict(op='subscribe', source=source, sidebar=True, keyboard=True, focused=True))
                server.active.slots = cloud.recent([row(1), row(2)])
                server.active.selected = 1
                for key in ['ENC_CW'] * 12 + ['ENC_CC'] * 8 + ['ACT12']:
                    send.reset_mock()
                    for event in micro.simulated(key, False):
                        server.receive_pad(event)
                    send.assert_called_once_with(editor, dict(type='key', key=key, **({'source':source} if source == 'cloud' or key != 'ACT12' else {})))
                    self.assertEqual(server.active.selected, 1)

    def test_mouse_selection_updates_pulse_without_reordering(self):
        server = micro.Server(False)
        self.addCleanup(server.sel.close)
        editor = object()
        rows = [dict(id=f'{i:032x}', title='Chat', state='waiting') for i in range(2)]
        with patch.object(server, 'send'):
            server.process(editor, dict(op='subscribe', focused=True, source='cloud', sidebar=True))
            for index in (1, 0):
                for i, row in enumerate(rows):
                    row['selected'] = i == index
                server.process(editor, dict(op='recent', rows=rows))
                self.assertEqual(server.sidebar.selected, index)
                light = server.lights()['p'][index]
                self.assertEqual((light['c'], light['e']), (0xFF6D00, 4))
