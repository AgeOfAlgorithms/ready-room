#!/usr/bin/env python
"""test_resume.py - does the Claude Code adapter resume a CLOSED session in the background (wake_closed)? Against a
throwaway hub (wake_unattended: claude-code) and a throwaway project folder (its only hook the rewake one; Bash
allowed for `python ...`, so the session can use hub.py): a headless session answers once and ends, the hub learns it,
it gets a direct message, and it must answer in the hub by itself; then its background process must end (the rewake
hook stays unarmed there). Also, without starting anything: an open session is never resumed, and with the switch off
the answer is the link only.

    python tools/test_resume.py [--model haiku] [--keep]

Needs Claude Code (the adapter's own choice of binary). Costs two or three model turns. --keep leaves the throwaway
session's transcript in ~/.claude/projects.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HUBCLI = os.path.join(HERE, 'hub.py')
ADAPTER = os.path.join(ROOT, 'adapters', 'claude-code', 'adapter.py')
PY = sys.executable
PORT = 47995
TMP = tempfile.mkdtemp(prefix='resumetest')
ENV = dict(os.environ, TURN_TEST='1', TURN_PORT=str(PORT), TURN_DIR=TMP, HUB_CLAUDE_HOME=os.path.join(TMP, 'claude'),
           ROOSTRY_RESUME_LOG=os.path.join(TMP, 'resume.log'))           # (what the resumed turn printed)
for k in ('HUB_AGENT', 'HUB_SESSION', 'CLAUDE_CODE_SESSION_ID', 'CLAUDECODE', 'CLAUDE_CODE_ENTRYPOINT',
          'ROOSTRY_UNATTENDED', 'ROOSTRY_ADAPTER_DRY', 'ROOSTRY_NO_REWAKE'):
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


def wait(cond, secs):
    t0 = time.time()
    while time.time() - t0 < secs:
        r = cond()
        if r:
            return r
        time.sleep(1)
    return None


def adapter(req, **env):
    out = subprocess.run([PY, ADAPTER, 'wake'], input=json.dumps(req), capture_output=True, text=True, timeout=30,
                         env=dict(ENV, **env)).stdout
    return json.loads(out.strip().splitlines()[-1])


def resumers(sid):
    """running claude processes resuming this session"""
    if os.name == 'nt':
        out = subprocess.run(['powershell', '-NoProfile', '-Command',
                              "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*--resume*%s*' "
                              "-and $_.Name -like 'claude*' } | ForEach-Object { $_.ProcessId }" % sid],
                             capture_output=True, text=True).stdout
    else:
        out = subprocess.run(['pgrep', '-f', '--resume %s' % sid], capture_output=True, text=True).stdout
    return [int(x) for x in out.split() if x.strip().isdigit()]


# -- the checks that start nothing ---------------------------------------------------------------------------------
SID0 = '11111111-2222-4333-8444-555555555555'
fake = os.path.join(TMP, 'fakeclaude')
os.makedirs(os.path.join(fake, 'sessions'))
json.dump({'pid': os.getpid(), 'sessionId': SID0, 'kind': 'interactive'},
          open(os.path.join(fake, 'sessions', '%d.json' % os.getpid()), 'w'))
r = adapter({'session': SID0, 'sender': 'user', 'room': 'general'}, ROOSTRY_UNATTENDED='1', ROOSTRY_ADAPTER_DRY='1',
            CLAUDE_CONFIG_DIR=fake)
check('an open session is never resumed, and gets no link either (its hook delivers at the end of its turn)',
      r.get('ok') and r.get('mode') == 'open_session' and 'open' not in r, r)
empty = os.path.join(TMP, 'noclaude')
os.makedirs(os.path.join(empty, 'sessions'))
r = adapter({'session': SID0, 'sender': 'user', 'room': 'general'}, ROOSTRY_UNATTENDED='0', CLAUDE_CONFIG_DIR=empty)
check('a closed session with the switch off: the link only', r.get('mode') == 'open_prefilled' and 'note' not in r, r)
r = adapter({'session': 'not-a-session', 'sender': 'user', 'room': 'general'}, ROOSTRY_UNATTENDED='1',
            ROOSTRY_ADAPTER_DRY='1')
check('a malformed session id is never resumed', r.get('mode') == 'open_prefilled' and 'not a Claude Code' in r.get('note', ''), r)

# -- the real one --------------------------------------------------------------------------------------------------
json.dump({'wake_unattended': ['claude-code'], 'wake_notify': False}, open(os.path.join(TMP, 'config.json'), 'w'))
subprocess.run([PY, HUBCLI, 'who'], env=dict(ENV, CLAUDE_CODE_SESSION_ID='aaaaaaaa-test'), capture_output=True, timeout=60)
proj = os.path.join(TMP, 'proj')
os.makedirs(os.path.join(proj, '.claude'))
cmd = '"%s" "%s" listen --rewake --minutes 30' % (PY.replace('\\', '/'), HUBCLI.replace('\\', '/'))
json.dump({'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': cmd, 'asyncRewake': True, 'timeout': 1900}]}]},
           'permissions': {'allow': ['Bash(python *)', 'Bash(python3 *)']}},
          open(os.path.join(proj, '.claude', 'settings.json'), 'w'))
sys.path.insert(0, os.path.dirname(ADAPTER))
import importlib.util
spec = importlib.util.spec_from_file_location('cc_adapter', ADAPTER)
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)
claude = cc.claude_bin()
print('claude:', claude)
sid, transcript = None, None
try:
    first = subprocess.run([claude, '-p', 'This is a test session. Reply with just OK.', '--model', MODEL,
                            '--output-format', 'json'], cwd=proj, env=dict(ENV, ROOSTRY_NO_REWAKE='1'), capture_output=True, text=True,
                           encoding='utf-8', timeout=180)
    try:
        sid = json.loads(first.stdout).get('session_id')
    except ValueError:
        sid = None
    check('the throwaway session answers once and ends (its rewake hook unarmed by ROOSTRY_NO_REWAKE)', bool(sid) and first.returncode == 0,
          (first.returncode, first.stdout[-300:], first.stderr[-300:]))
    transcript = cc.transcript(sid)[0] if sid else None
    subprocess.run([PY, HUBCLI, 'who'], env=dict(ENV, CLAUDE_CODE_SESSION_ID=sid or 'x'), cwd=proj,
                   capture_output=True, timeout=60)
    me = next((a for a in api('/api/chat')['agents'] if sid and (a.get('session') == sid or sid[:8] in json.dumps(a))), None)
    check('the hub knows the session, as Claude Code', me and me.get('harness') == 'claude-code', me)
    print('    waiting 35 s: the session counts as working for 15 s, and its transcript must be 30 s old')
    time.sleep(35)
    out = subprocess.run([PY, HUBCLI, 'dm', me['handle'] if me else 'x', 'Background wake test: reply in this room '
                          'with just the word PONG.'], env=dict(ENV, CLAUDE_CODE_SESSION_ID='aaaaaaaa-test'),
                         capture_output=True, text=True, timeout=30)
    print('   ', out.stdout.strip())
    w = wait(lambda: next((x for x in api('/api/wakes')['wakes'] if me and x['name'] == me['handle'] and x['done']), None), 30)
    check('the ping makes a wake request that the adapter answers with a background resume',
          w and w['ok'] == 1 and w['mode'] == 'wake_closed', w)
    running = wait(lambda: resumers(sid), 20)
    check('... a claude process resumes that session', bool(running), running)
    reply = wait(lambda: next((m for m in api('/api/chat/search?q=PONG')['messages']
                               if me and m.get('author') == sid), None), 240)
    check('the closed session answers in the hub by itself', reply is not None, reply)
    if reply is None:
        try:
            print('    resumed turn printed:', open(os.path.join(TMP, 'resume.log'), encoding='utf-8', errors='replace').read()[-1500:])
        except OSError:
            print('    (no resume log)')
    gone = wait(lambda: not resumers(sid), 90)
    check('... and its background process ends with the turn (no rewake listener holds it)', bool(gone), resumers(sid))
    st = next((a for a in api('/api/chat')['agents'] if a.get('session') == sid or sid[:8] in json.dumps(a)), {})
    check('... and leaves no listener behind', not st.get('listening'), st)
finally:
    for pid in resumers(sid) if sid else []:
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)] if os.name == 'nt' else ['kill', str(pid)],
                       capture_output=True)
    try:                                                       # (the throwaway hub: its pid is in its log)
        pid = open(os.path.join(TMP, 'hub.log')).read().split('pid ')[1].split()[0].strip(',')
        subprocess.run(['taskkill', '/F', '/PID', pid] if os.name == 'nt' else ['kill', pid], capture_output=True)
    except (OSError, IndexError):
        pass
    if transcript and '--keep' not in sys.argv and 'resumetest' in os.path.basename(os.path.dirname(transcript)):
        shutil.rmtree(os.path.dirname(transcript), ignore_errors=True)
print('ALL OK' if not fails else 'FAILED: ' + ', '.join(fails))
sys.exit(1 if fails else 0)
