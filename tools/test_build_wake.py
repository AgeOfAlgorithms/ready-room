#!/usr/bin/env python
"""test_build_wake.py - the waking steps of docs/waking.md, run the way a downloaded app runs them: the BUILT
roostry-cli (dist/Roostry, `python build.py` first), throwaway data, spare ports, a throwaway project folder.

    python tools/test_build_wake.py [--model haiku] [--skip-claude]

1. joining a folder (the Connect tab's Folders) installs the hooks, all calling roostry-cli, and the rewake hook
2. an open, idle Claude Code session in that folder is woken by a DM (the hook Roostry installed)          [model turns]
3. with Claude Code's switch on, a closed session is resumed in the background by a DM and answers         [model turns]
4. the Antigravity helper command from the setup text starts and connects; it quits when its parent goes
5. every other adapter answers through roostry-cli run (dry: Codex, OpenCode, Cursor, Claude Desktop are not installed)
--skip-claude leaves out 2 and 3. Needs Claude Code for them (the adapter's own choice of binary).
"""
import glob
import importlib.util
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
ROOT = os.path.dirname(HERE)
EXT = '.exe' if os.name == 'nt' else ''
APP = os.path.join(ROOT, 'dist', 'Roostry')
CLI = os.path.join(APP, 'roostry-cli' + EXT)
PORT = 47941
TMP = tempfile.mkdtemp(prefix='buildwake')
ENV = dict(os.environ, TURN_PORT=str(PORT), TURN_DIR=os.path.join(TMP, 'data'), TURN_TEST='1',
           HUB_CLAUDE_HOME=os.path.join(TMP, 'claude'))
for k in ('ROOSTRY_EXE', 'ROOSTRY_APP', 'HUB_AGENT', 'HUB_SESSION', 'CLAUDE_CODE_SESSION_ID', 'CLAUDECODE',
          'CLAUDE_CODE_ENTRYPOINT', 'ROOSTRY_HUB_CLI', 'ROOSTRY_UNATTENDED', 'ROOSTRY_ADAPTER_DRY', 'ROOSTRY_NO_REWAKE'):
    ENV.pop(k, None)
MODEL = sys.argv[sys.argv.index('--model') + 1] if '--model' in sys.argv else 'haiku'
fails, procs = [], []


def check(name, ok, detail=''):
    print(('ok    ' if ok else 'FAIL  ') + name + ('' if ok else ' - %s' % (str(detail)[:600],)))
    if not ok:
        fails.append(name)
    return ok


def api(path, body=None):
    req = urllib.request.Request('http://127.0.0.1:%d%s' % (PORT + 1, path),
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={'Content-Type': 'application/json', 'X-Hub': '1'})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def wait(cond, secs):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            r = cond()
        except Exception:
            r = None
        if r:
            return r
        time.sleep(1)
    return None


def cli(*args, env=None, **kw):
    return subprocess.run([CLI] + list(args), env=env or ENV, capture_output=True, text=True, timeout=60, **kw)


def agent_of(sid):
    return next((a for a in api('/api/chat')['agents'] if sid and (a.get('session') == sid or sid[:8] in json.dumps(a))),
                None)


def dm(handle, text):
    return cli('hub', 'dm', handle, text, env=dict(ENV, HUB_AGENT='tester')).stdout.strip()


def replied(sid, word):
    return next((m for m in api('/api/chat/search?q=' + word)['messages'] if m.get('author') == sid), None)


if not os.path.exists(CLI):
    sys.exit('no build at %s: run python build.py first' % CLI)
os.makedirs(ENV['TURN_DIR'])
json.dump({'wake_notify': False}, open(os.path.join(ENV['TURN_DIR'], 'config.json'), 'w'))
hub = subprocess.Popen([CLI, 'serve'], env=ENV, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
procs.append(hub)
try:
    check('the built app serves on spare ports with throwaway data', wait(lambda: api('/api/state'), 60), '')
    cli('hub', 'who', env=dict(ENV, HUB_AGENT='tester'))

    # 1. joining a folder --------------------------------------------------------------------------------------------
    proj = os.path.join(TMP, 'proj')
    os.makedirs(proj)
    r = api('/api/folders/add', {'path': proj})
    st = json.load(open(os.path.join(proj, '.claude', 'settings.local.json'), encoding='utf-8'))
    cmds = [h['command'] for ev in st.get('hooks', {}).values() for g in ev for h in g.get('hooks', [])]
    exe = CLI.replace(os.sep, '/')
    check('1. joining a folder (Connect > Folders) works', r.get('ok'), r)
    check('   ... its hooks call the app (roostry-cli), not Python', cmds and all(exe in c or CLI in c for c in cmds), cmds)
    check('   ... and include the rewake hook (listen --rewake, asyncRewake)',
          any('listen --rewake' in h['command'] and h.get('asyncRewake')
              for g in st['hooks'].get('Stop', []) for h in g.get('hooks', [])), st['hooks'].get('Stop'))

    spec = importlib.util.spec_from_file_location('cc', os.path.join(ROOT, 'adapters', 'claude-code', 'adapter.py'))
    cc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cc)
    claude = cc.claude_bin()
    transcripts = []
    if '--skip-claude' not in sys.argv and claude:
        print('claude:', claude)
        # 2. an open idle session is woken -------------------------------------------------------------------------
        p = subprocess.Popen([claude, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json',
                              '--verbose', '--model', MODEL], cwd=proj, env=ENV, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding='utf-8')
        procs.append(p)
        events = []
        threading.Thread(target=lambda: [events.append(json.loads(x)) for x in p.stdout if x.startswith('{')],
                         daemon=True).start()

        def texts():
            return [c.get('text', '') for e in events if e.get('type') == 'assistant'
                    for c in (e.get('message') or {}).get('content', []) if isinstance(c, dict) and c.get('type') == 'text']
        p.stdin.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content':
                      'This is a test. Reply with just OK. Later, when a system reminder brings you messages from '
                      'Roostry, reply with the word WOKEN and the message text, and run no tools.'}}) + '\n')
        p.stdin.flush()
        check('2. an open Claude Code session in the joined folder answers', wait(lambda: len(texts()) >= 1, 150), events[-3:])
        sid = next((e.get('session_id') for e in events if e.get('type') == 'system'), None)
        armed = wait(lambda: (agent_of(sid) or {}).get('listening'), 40)
        check('   ... the hooks Roostry installed arm a listener at the end of its turn', armed, agent_of(sid))
        time.sleep(3)
        print('   ', dm((agent_of(sid) or {}).get('handle', 'x'), 'the build passed'))
        check('   ... a DM wakes the idle session by itself', wait(lambda: len(texts()) >= 2, 150), texts())
        check('   ... and it is shown the message', 'build passed' in ' '.join(texts()), texts()[-1:])
        p.stdin.close()
        try:
            p.wait(15)
        except subprocess.TimeoutExpired:
            p.kill()
        transcripts.append(cc.transcript(sid)[0] if sid else None)

        # 3. a closed session is resumed in the background ---------------------------------------------------------
        r = api('/api/connect/wake', {'harness': 'claude-code', 'on': True})
        check('3. Connect > 4: Claude Code\'s switch turns on', r.get('ok'), r)
        first = subprocess.run([claude, '-p', 'This is a test session. Reply with just OK.', '--model', MODEL,
                                '--output-format', 'json'], cwd=proj, env=dict(ENV, ROOSTRY_NO_REWAKE='1'),
                               capture_output=True, text=True, encoding='utf-8', timeout=180)
        try:                                                   # (ROOSTRY_NO_REWAKE: a headless test session must end;
            sid2 = json.loads(first.stdout).get('session_id')  #  a real one is simply closed by the user)
        except ValueError:
            sid2 = None
        check('   ... a session in the folder answers once and is closed', bool(sid2), first.stdout[-300:])
        transcripts.append(cc.transcript(sid2)[0] if sid2 else None)
        print('    waiting 35 s (it counts as working for 15 s; its transcript must be 30 s old)')
        time.sleep(35)
        print('   ', dm((agent_of(sid2) or {}).get('handle', 'x'), 'Background wake test: reply in this room with just '
                                                                       'the word PONG.'))
        w = wait(lambda: next((x for x in api('/api/wakes')['wakes'] if x['done'] and agent_of(sid2)
                               and x['name'] == agent_of(sid2)['handle']), None), 40)
        check('   ... the DM makes a wake request answered with a background resume',
              w and w['ok'] == 1 and w['mode'] == 'wake_closed', w)
        check('   ... the closed session answers in Roostry by itself', wait(lambda: replied(sid2, 'PONG'), 240), '')
    else:
        print('skip  2. and 3. (Claude Code runs: --skip-claude or no claude found)')

    # 4. the Antigravity helper --------------------------------------------------------------------------------------
    ag = next(a for a in api('/api/connect')['adapters'] if a['harness'] == 'antigravity-client')
    line = next(t for t in ag['setup'] if '`' in t and 'listen' in t).split('`')[1]
    check('4. the Antigravity setup text names the app\'s own command', line.startswith('"%s" run' % exe), line)
    check("   ... Connect > 4: Antigravity's switch turns on", api('/api/connect/wake', {'harness': 'antigravity-client', 'on': True}).get('ok'))
    helper = subprocess.Popen(line, shell=True, env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    procs.append(helper)
    first_line = []
    threading.Thread(target=lambda: first_line.append(helper.stdout.readline()), daemon=True).start()
    on = wait(lambda: 'connected now' in next(a for a in api('/api/connect')['adapters']
                                               if a['harness'] == 'antigravity-client')['wake'], 30)
    check('   ... the helper starts and connects (Connect shows "helper connected now")', on, first_line)
    print('    the helper printed:', (first_line or [''])[0].strip())

    def wake_listens():
        if os.name != 'nt':
            return subprocess.run(['pgrep', '-f', 'wake-listen.*antigravity-client.*'], capture_output=True,
                                  text=True).stdout.split()
        out = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-CimInstance Win32_Process -Filter \"Name='roostry-cli.exe'\" | "
                              "Where-Object { $_.CommandLine -like '*wake-listen*' -and $_.CommandLine -like '*%s*' } | "
                              "ForEach-Object { $_.ProcessId }" % CLI.replace(os.sep, '\\')], capture_output=True,
                             text=True).stdout
        return out.split()
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(helper.pid)] if os.name == 'nt' else ['kill', str(helper.pid)],
                   capture_output=True)
    check('   ... stopping it leaves nothing connected', wait(lambda: 'not running' in next(
        a for a in api('/api/connect')['adapters'] if a['harness'] == 'antigravity-client')['wake'], 20) and
        wait(lambda: not wake_listens(), 10), wake_listens())

    # 5. the other adapters through the app ----------------------------------------------------------------------------
    for name, sess in (('codex', '019a1b2c-3d4e-7f60-8a9b-0c1d2e3f4a5b'), ('opencode', 'ses_test4adapter01'),
                       ('cursor', 'x'), ('claude-desktop', 'x')):
        out = cli('run', os.path.join(APP, '_internal', 'adapters', name, 'adapter.py'), 'wake',
                  env=dict(ENV, ROOSTRY_ADAPTER_DRY='1', ROOSTRY_UNATTENDED='1'),
                  input=json.dumps({'session': sess, 'sender': 'user', 'room': 'general'}))
        try:
            ans = json.loads(out.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            ans = {'raw': out.stdout + out.stderr}
        check('5. the %s adapter answers through the app (dry; not installed here)' % name, ans.get('ok'), ans)
finally:
    for p in procs:
        if p.poll() is None:
            subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)] if os.name == 'nt' else ['kill', str(p.pid)],
                           capture_output=True)
    time.sleep(1)
    for t in [t for t in locals().get('transcripts', []) if t and 'buildwake' in os.path.basename(os.path.dirname(t))]:
        shutil.rmtree(os.path.dirname(t), ignore_errors=True)
    shutil.rmtree(TMP, ignore_errors=True)
print('ALL OK' if not fails else 'FAILED: ' + ', '.join(fails))
sys.exit(1 if fails else 0)
