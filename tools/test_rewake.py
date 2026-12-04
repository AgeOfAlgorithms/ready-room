#!/usr/bin/env python
"""test_rewake.py - does the Claude Code adapter wake an idle session? Against a throwaway hub and a throwaway project
folder whose only hook is the rewake one (`hub.py listen --rewake` as an asyncRewake Stop hook; at SessionStart
such a hook holds the session's start until it ends, seen 2026-12-03),
a headless Claude Code session (stream-json, kept open, a small model) answers once, sits idle, gets a direct message
in the hub, and must take a new turn by itself - once, not once per armed hook.

    python tools/test_rewake.py [--model haiku] [--claude <path to claude>]

Needs the `claude` command. Costs a few small model turns.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
HUBCLI = os.path.join(HERE, 'hub.py')
PY = sys.executable
PORT = 47975
TMP = tempfile.mkdtemp(prefix='rewaketest')
ENV = dict(os.environ, TURN_TEST='1', TURN_PORT=str(PORT), TURN_DIR=TMP, HUB_CLAUDE_HOME=os.path.join(TMP, 'claude'))
for k in ('HUB_AGENT', 'HUB_SESSION', 'CLAUDE_CODE_SESSION_ID', 'CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT'):
    ENV.pop(k, None)
MODEL = sys.argv[sys.argv.index('--model') + 1] if '--model' in sys.argv else 'haiku'
fails = []


def check(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name + ('' if ok else ' - %s' % (detail,)))
    if not ok:
        fails.append(name)


def api(path):
    with urllib.request.urlopen('http://127.0.0.1:%d%s' % (PORT + 1, path), timeout=5) as r:
        return json.loads(r.read())


subprocess.run([PY, HUBCLI, 'who'], env=dict(ENV, CLAUDE_CODE_SESSION_ID='aaaaaaaa-test'), capture_output=True, timeout=60)
proj = os.path.join(TMP, 'proj')
os.makedirs(os.path.join(proj, '.claude'))
cmd = '"%s" "%s" listen --rewake --minutes 30' % (PY.replace('\\', '/'), HUBCLI.replace('\\', '/'))
hook = [{'hooks': [{'type': 'command', 'command': cmd, 'asyncRewake': True, 'timeout': 1900}]}]
json.dump({'hooks': {'Stop': hook}}, open(os.path.join(proj, '.claude', 'settings.json'), 'w'))

claude = (sys.argv[sys.argv.index('--claude') + 1] if '--claude' in sys.argv     # (default: the VS Code extension's
          else os.environ.get('CLAUDE_CODE_EXECPATH') or shutil.which('claude'))   #  own binary when run from it)
print('claude:', claude)
p = subprocess.Popen([claude, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose',
                      '--model', MODEL, '--setting-sources', 'project'], cwd=proj, env=ENV, stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
events = []


def pump():
    for line in p.stdout:
        try:
            events.append(json.loads(line))
        except ValueError:
            pass


threading.Thread(target=pump, daemon=True).start()


def say(text):
    p.stdin.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': text}}) + '\n')
    p.stdin.flush()


def results():                                                 # (replies: 'result' events wait for the hook)
    return [e for e in events if e.get('type') == 'assistant' and any(
        isinstance(c, dict) and c.get('type') == 'text' for c in (e.get('message') or {}).get('content', []))]


def wait(cond, secs):
    t0 = time.time()
    while time.time() - t0 < secs:
        if cond():
            return True
        time.sleep(0.5)
    return False


try:
    say('This is a test. Reply with just OK. Later, when a system reminder brings you messages from the hub, reply '
        'with the word WOKEN followed by the message text, and run no tools.')
    check('the session answers its first message', wait(lambda: len(results()) >= 1, 120), events[-3:])
    sid = next((e.get('session_id') for e in events if e.get('type') == 'system'), None)
    armed = wait(lambda: any(a.get('listening') for a in api('/api/chat')['agents'] if a.get('session') == sid
                             or sid and sid[:8] in json.dumps(a)), 30)
    check('its hooks armed a listener in the hub', armed, [a for a in api('/api/chat')['agents']])
    time.sleep(3)
    target = next((a for a in api('/api/chat')['agents'] if sid and sid[:8] in json.dumps(a)), None)
    out = subprocess.run([PY, HUBCLI, 'dm', target['handle'] if target else 'x', 'the build passed'],
                         env=dict(ENV, CLAUDE_CODE_SESSION_ID='aaaaaaaa-test'), capture_output=True, text=True, timeout=30)
    print('   ', out.stdout.strip())
    woke = wait(lambda: len(results()) >= 2, 120)
    text = ' '.join(c.get('text', '') for e in events if e.get('type') == 'assistant'
                    for c in (e.get('message') or {}).get('content', []) if isinstance(c, dict))
    check('the idle session takes a turn by itself when pinged', woke, events[-4:])
    check('... and is shown the message', 'build passed' in text, text[-400:])
    time.sleep(15)
    check('... once (one armed listener, not one per hook)', len(results()) == 2, len(results()))
    armed = wait(lambda: any(a.get('listening') for a in api('/api/chat')['agents'] if sid and sid[:8] in json.dumps(a)), 30)
    check('after that turn the Stop hook arms it again', armed)
    p.stdin.close()                                            # (the session ends: its armed listener must go too,
    try:                                                       #  or it would swallow pings for a session that is gone)
        p.wait(15)
    except subprocess.TimeoutExpired:                          # (it waits for its async hook: closed like a window)
        subprocess.run(['taskkill', '/F', '/PID', str(p.pid)] if os.name == 'nt' else ['kill', str(p.pid)],
                       capture_output=True)
    gone = wait(lambda: not any(a.get('listening') for a in api('/api/chat')['agents'] if sid and sid[:8] in json.dumps(a)), 20)
    check('when the session ends, its armed listener ends with it', gone,
          [a for a in api('/api/chat')['agents'] if sid and sid[:8] in json.dumps(a)])
finally:
    try:
        p.stdin.close()
    except OSError:
        pass
    try:
        p.wait(20)
    except subprocess.TimeoutExpired:
        p.kill()
    try:                                                       # (the throwaway hub: its pid is in its log)
        pid = open(os.path.join(TMP, 'hub.log')).read().split('pid ')[1].split()[0].strip(',')
        subprocess.run(['taskkill', '/F', '/PID', pid] if os.name == 'nt' else ['kill', pid], capture_output=True)
    except (OSError, IndexError):
        pass
print('ALL OK' if not fails else 'FAILED: ' + ', '.join(fails))
sys.exit(1 if fails else 0)
