"""Read visible Desktop sessions, retaining the CLI feed for older extensions."""
import json
from pathlib import Path
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
import time


def session_state(row):
    state = row.get('state')
    if state in ('review', 'working', 'waiting', 'unread', 'error'):
        return state
    return 'assigned'


def sidebar_slots(rows, bots=False):
    if not isinstance(rows, list) or len(rows) > 6:
        raise ValueError('Unexpected Recent rows')
    pattern = r'/bots/(?:chats/)?[a-zA-Z0-9_-]{1,128}' if bots else r'(?:[0-9a-f]{32}|acp/devin-cli/[a-zA-Z0-9_-]{1,128})'
    slots = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('title'), str):
            raise ValueError('Invalid Recent row')
        sid = row.get('id')
        if not isinstance(sid, str) or not re.fullmatch(pattern, sid):
            raise ValueError('Unsupported Recent session')
        title = ' '.join(row['title'].split())[:72] or 'Untitled'
        slots.append(dict(id=sid, title=title, source='cloud', state='bot' if bots else session_state(row)))
    return slots + [None] * (6 - len(slots))


def recent(rows):
    if not isinstance(rows, list):
        raise ValueError('Unexpected Cloud list')
    sessions = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('last_activity_at'), int):
            continue
        match = re.fullmatch(r'devin-([0-9a-f]{32})', str(row.get('id')))
        if not match:
            continue
        sid = match[1]
        if sid not in sessions or sessions[sid]['last_activity_at'] < row['last_activity_at']:
            sessions[sid] = row
    if rows and not sessions:
        raise ValueError('No Cloud IDs')
    result = []
    for sid in sorted(sessions, key=lambda k: sessions[k]['last_activity_at'], reverse=True)[:6]:
        row = sessions[sid]
        title = ' '.join(str(row.get('title') or 'Untitled').split())[:96]
        result.append(dict(id=sid, title=title, source='cloud', state=session_state(row)))
    return result + [None] * (6 - len(result))


def fetch():
    cli = Path.home() / '.local/bin/devin'
    response = subprocess.run([str(cli), '--cloud', 'list', '--format', 'json'],
                              cwd=Path.home(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, timeout=12, check=True)
    return recent(json.loads(response.stdout))


class Feed:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.next_refresh = 0
        self.status = 'loading'

    def poll(self):
        if self.job is None:
            if time.monotonic() >= self.next_refresh:
                self.job = self.pool.submit(fetch)
            return None
        if not self.job.done():
            return None
        job, self.job = self.job, None
        try:
            slots = job.result()
        except (OSError, ValueError, subprocess.SubprocessError):
            self.status = 'unavailable'
            self.next_refresh = time.monotonic() + 60
            return [None] * 6
        self.status = 'ready'
        self.next_refresh = time.monotonic() + 20
        return slots
