"""Gate physical events on a matching, fresh device.status response."""
from collections import deque
import math
import time

DEVIN_LAYER = 2


class LayerGate:
    def __init__(self):
        self.serial = 10000
        self.reset()

    def reset(self):
        self.layer = None
        self.request = None
        self.due = 0
        self.pending = deque(maxlen=64)
        self.waiting = []
        self.confirmed = False

    def observe(self, status):
        layer = status.get('layer_index') if isinstance(status, dict) else None
        if type(layer) is not int or not 1 <= layer <= 6:
            layer = None
        if self.layer != layer:
            self.pending.clear()
            self.waiting.clear()
            self.confirmed = False
            self.layer = layer

    def accept(self, message):
        if self.request is None or message.get('id') != self.request:
            return False
        self.request = None
        if time.monotonic() >= self.deadline:
            self.reset()
            return True
        self.observe(message.get('result'))
        self.confirmed = self.layer == DEVIN_LAYER
        return True

    def queue(self, event):
        if self.layer == DEVIN_LAYER:
            self.pending.append((time.monotonic(), event))

    def poll(self, pad, urgent=False):
        now = time.monotonic()
        if self.request is not None:
            if now < self.deadline:
                return
            self.reset()
        if self.confirmed or (not self.pending and not urgent and now < self.due):
            return
        self.serial += 1
        self.request = self.serial
        self.sent = now
        self.deadline = now + 0.5
        self.due = now + 0.65
        # Never authorize a press with a status request sent before the press.
        self.waiting = list(self.pending)
        self.pending.clear()
        pad.send({'m': 'device.status', 'id': self.request})

    def drain(self):
        if not self.confirmed:
            return []
        self.confirmed = False
        batch, self.waiting = self.waiting, []
        now = time.monotonic()
        return [event for timestamp, event in batch if now - timestamp <= 0.45]


class Pointer:
    def __init__(self):
        self.reset()

    def reset(self):
        self.speed = None
        self.last_input = self.last_move = self.valid_until = 0

    def sample(self, params):
        if not isinstance(params, dict):
            self.reset()
            return
        angle, distance = params.get('a'), params.get('d')
        if (not all(type(v) in (float, int) and 0 <= v <= 1 for v in (angle, distance))
                or distance <= 0.20):
            self.reset()
            return
        now = time.monotonic()
        if not self.speed or now - self.last_input > 0.14:
            self.valid_until = 0
            self.started = self.last_move = now
        self.last_input = now
        velocity = 1050 * ((distance - 0.20) / 0.80) ** 2
        self.speed = (math.cos(math.tau * angle) * velocity, math.sin(math.tau * angle) * velocity)

    def confirm(self, sent):
        if self.speed and sent >= self.started:
            self.valid_until = sent + 0.25

    def step(self, now):
        if not self.speed or now - self.last_input > 0.14:
            self.reset()
            return
        dt = min(0.04, now - self.last_move)
        if now <= self.valid_until and dt > 0:
            self.last_move = now
            return tuple(round(v * dt, 3) for v in self.speed)
