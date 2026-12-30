import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bridge'))
import micro


class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.server = micro.Server(False)
        self.addCleanup(self.server.sel.close)
        self.server.device = Mock(transport='Bluetooth Low Energy')
        self.server.send = Mock()
        self.editor = object()
        self.server.process(self.editor, dict(op='subscribe', focused=True, keyboard=True))
        self.server.send.reset_mock()

    def confirm(self, layer):
        s = self.server
        s.gate.due = 0
        s.service_hardware()
        self.assertIsNotNone(s.gate.request)
        s.receive_hardware({'id': s.gate.request, 'result': {'layer_index': layer}})
        s.service_hardware()

    def actions(self):
        return [call.args[1] for call in self.server.send.call_args_list if call.args[1]['type'] != 'state']

    def writes(self):
        return [call.args[0] for call in self.server.device.send.call_args_list if call.args[0]['m'] != 'device.status']

    def press(self, key):
        for data in micro.simulated(key, True):
            self.server.receive_hardware(data)

    def test_codex_and_unknown_layers_are_passive(self):
        for layer in [None, 1, 0, 3, 6, True, '2', 2.0]:
            self.confirm(layer)
            self.server.refresh()
            for key in micro.AGENTS + micro.CONTROLS + micro.DIRECTIONS:
                self.press(key)
            self.confirm(layer)
            self.assertFalse(self.server.snapshot()['devinActive'])
        self.assertEqual(self.actions(), [])
        self.assertEqual(self.writes(), [])

    def test_check_after_press_and_before_led_writes(self):
        self.confirm(2)
        self.press('ACT09')
        self.server.service_hardware()
        self.assertEqual(self.actions(), [])
        self.confirm(2)
        self.assertEqual(self.actions(), [{'type': 'key', 'key': 'ACT09'}])
        self.assertEqual([x['m'] for x in self.writes()], ['v.oai.thstatus'])
        self.assertTrue(all(not (p['sa'] or p['sk']) for p in self.writes()[0]['p']))
        self.press('ACT07')
        self.server.refresh()
        self.confirm(1)
        self.confirm(2)
        self.assertEqual(len(self.actions()), 1)
        self.assertEqual([x['m'] for x in self.writes()], ['v.oai.thstatus'] * 2)

    def test_switch_discards_delayed_sidebar_actions(self):
        s = self.server
        s.process(self.editor, dict(op='subscribe', source='cloud', sidebar=True, focused=True))
        self.confirm(2)
        old = s.generation
        self.confirm(1)
        self.confirm(2)
        s.process(self.editor, dict(op='recent', key='AG00', rows=[dict(id='a'*32, title='Test')], generation=old))
        self.confirm(2)
        self.assertEqual(self.actions(), [])
        self.assertEqual(s.sidebar.slots, [None] * 6)

    def test_sidebar_reorder_before_confirmation_drops_navigation(self):
        s = self.server
        s.process(self.editor, dict(op='subscribe', source='cloud', sidebar=True, focused=True))
        self.confirm(2)
        rows = [dict(id=i*32, title='Test') for i in 'ab']
        s.process(self.editor, dict(op='recent', key='AG00', rows=rows, generation=s.generation))
        s.process(self.editor, dict(op='recent', rows=rows[::-1], generation=s.generation))
        self.confirm(2)
        self.assertEqual(self.actions(), [])

    @patch('time.monotonic')
    def test_confirmation_expires_before_delayed_service(self, clock):
        clock.return_value = 5
        self.confirm(2)
        s = self.server
        self.press('ACT09')
        s.refresh()
        s.service_hardware()
        s.receive_hardware(dict(id=s.gate.request, result={'layer_index': 2}))
        clock.return_value += 1
        s.service_hardware()
        self.assertEqual(self.actions(), [])
        self.assertFalse(s.devin_active)
        self.assertEqual(len(self.writes()), 1)

    def test_disconnect_or_timeout_discards_input(self):
        s = self.server
        self.confirm(2)
        self.press('ACT12')
        s.service_hardware()
        request = s.gate.request
        s.receive_hardware(dict(id=request + 1, result={'layer_index': 2}))
        s.gate.deadline = 0
        s.service_hardware()
        self.assertIsNone(s.gate.layer)
        s.receive_hardware(dict(id=request, result={'layer_index': 2}))
        self.assertIsNone(s.gate.layer)
        self.confirm(2)
        self.press('ACT07')
        s.gate.reset()
        s.layer_changed()
        self.confirm(2)
        self.assertEqual(self.actions(), [])

    @patch('time.monotonic')
    def test_pointer_requires_live_layer_two_and_fresh_input(self, clock):
        s = self.server
        clock.return_value = 100
        s.process(self.editor, dict(op='subscribe', focused=True, pointer=True))
        def sample(a, d):
            s.receive_hardware({'m': micro.hid.EVENT_JOYSTICK, 'p': {'a': a, 'd': d}})
        self.confirm(1)
        sample(0, 1)
        self.assertIsNone(s.pointer.speed)
        self.confirm(2)
        sample(0, 1)
        s.service_hardware()
        self.assertEqual(self.actions(), [])
        clock.return_value += 0.025
        self.confirm(2)
        self.assertEqual(self.actions()[-1]['type'], 'pointer')
        self.assertGreater(self.actions()[-1]['dx'], 0)
        self.assertEqual(self.actions()[-1]['dy'], 0)
        sample(0.25, 0.6)
        clock.return_value += 0.025
        s.service_hardware()
        self.assertGreater(self.actions()[-1]['dy'], 0)
        self.assertLess(self.actions()[-1]['dy'], self.actions()[-2]['dx'])
        count = len(self.actions())
        for position in [(0, 0.12), (None, 1), (1, float('nan')), (1, 3)]:
            sample(*position)
            self.assertIsNone(s.pointer.speed)
        sample(0, 1)
        clock.return_value += 0.16
        self.confirm(2)
        self.assertIsNone(s.pointer.speed)
        sample(0, 1)
        self.confirm(1)
        self.assertIsNone(s.pointer.speed)
        self.assertEqual(len(self.actions()), count)
        self.confirm(2)
        s.process(self.editor, dict(op='subscribe', focused=True, pointer=False))
        sample(0, 1)
        self.assertIsNone(s.pointer.speed)
