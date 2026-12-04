"""Roostry adapter for OpenAI Codex (CLI and desktop app). The contract: ../ADAPTERS.md. Built from Codex's
documentation and source only: Codex is not installed on the PC it was written on, so nothing here has been seen
working.

    adapter.py wake      one wake request on stdin -> one answer line
    adapter.py usage     the plan's limits from Codex's own session files (no credentials read)

usage: Codex writes each session to ~/.codex/sessions/.../rollout-*.jsonl; its token_count events carry rate_limits
{primary, secondary: {used_percent, window_minutes, resets_at}} (codex-rs/protocol/src/protocol.rs, kept in the files
by codex-rs/rollout/src/policy.rs). The newest such event is as fresh as the last turn of any session.

With the user's yes for Codex (config.json "wake_unattended": ["codex-mcp-client"], passed in as
ROOSTRY_UNATTENDED=1): `codex exec resume <session id> -` with the message on stdin ("Prompt to send after resuming
the session" - codex-rs/exec/src/cli.rs). It runs a whole turn, so it is started in the background and the answer
comes at once. The session keeps its own sandbox; approval requests are rejected in exec mode, and this adapter does
not turn approvals off. Without the yes: the link that opens the thread in the Codex desktop app (codex://threads/<id>,
nothing filled in), which the notification offers.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

DRY = os.environ.get('ROOSTRY_ADAPTER_DRY') == '1'
BUSY_SECS = 120                                            # (a turn started and its file written this recently: running)
EARLY_SECS = 8                                             # (the hub waits 20 s for the answer)
LOG = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), '.cache'), 'Roostry',
                   'codex-wake.log')
os.makedirs(os.path.dirname(LOG), exist_ok=True)


def codex_home():
    return os.environ.get('CODEX_HOME') or os.path.join(os.path.expanduser('~'), '.codex')


def rollout(sid):
    """the thread's session file (~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<id>.jsonl), or None"""
    files = glob.glob(os.path.join(codex_home(), 'sessions', '**', 'rollout-*%s.jsonl' % sid), recursive=True)
    return max(files, key=os.path.getmtime) if files else None


def codex_bin():
    """the codex command: on PATH (the CLI), else the newest copy the desktop app keeps for itself
    (%LOCALAPPDATA%/OpenAI/Codex/bin/<hash>/codex.exe, seen with the app, 2026-12-04)"""
    found = shutil.which('codex')
    if found:
        return found
    app = glob.glob(os.path.join(os.environ.get('LOCALAPPDATA', ''), 'OpenAI', 'Codex', 'bin', '*', 'codex.exe'))
    return max(app, key=os.path.getmtime) if app else None


CHAT_TOOLS = ('hub_inbox', 'hub_read', 'hub_say', 'hub_dm')


def chat_tools(sid):
    """-c overrides for this one run (config.toml is not changed): Roostry's four chat tools without approval, under
    the name Roostry's entry has in config.toml ('roostry', or 'hub' before 0.3.3). In exec mode Codex refuses a tool
    call that needs approval (seen: a woken thread could not read its inbox), so a woken turn could not answer. The
    user's yes, 2026-12-04; the same set Claude Code's resumed turns get"""
    try:
        text = open(os.path.join(codex_home(), 'config.toml'), encoding='utf-8').read()
    except OSError:
        text = ''
    names = [n for n in ('roostry', 'hub') if '[mcp_servers.%s]' % n in text] or ['roostry']
    pin = [x for n in names for x in ('-c', 'mcp_servers.%s.env.ROOSTRY_SESSION=%s' % (n, sid))]   # (the server is
    #  this thread's agent, not a session the model remembers from earlier in the thread - seen: wake #34 answered as
    #  the thread's first agent)
    return pin + [x for n in names for t in CHAT_TOOLS
                  for x in ('-c', 'mcp_servers.%s.tools.%s.approval_mode=approve' % (n, t))]


def thread_state(path):
    """(its working folder, whether a turn is running): the session_meta's cwd; running = its last task_started has
    no task_complete / turn_aborted after it and the file was written in the last BUSY_SECS"""
    cwd, running = None, False
    try:
        for line in open(path, encoding='utf-8', errors='replace'):
            if cwd is None and '"session_meta"' in line:
                try:
                    cwd = (json.loads(line).get('payload') or {}).get('cwd')
                except ValueError:
                    pass
            for mark, state in (('"task_started"', True), ('"task_complete"', False), ('"turn_aborted"', False)):
                if mark in line and '"event_msg"' in line:
                    running = state
    except OSError:
        return None, False
    return cwd, running and time.time() - os.path.getmtime(path) < BUSY_SECS


def wake(req):
    sid = str(req.get('session') or '')
    if not re.fullmatch(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}', sid):
        return {'ok': False, 'error': 'not a Codex session id: %r (it joined without its own id?)' % sid[:40]}
    who = req.get('sender') or 'someone'
    text = ('New messages for you in Roostry (%s in #%s). Read them with hub_inbox and answer them.'
            % ('the user' if who == 'user' else '@' + who, req.get('room') or '?'))
    if os.environ.get('ROOSTRY_UNATTENDED') == '1':
        if DRY:
            return {'ok': True, 'mode': 'wake_closed'}
        codex = codex_bin()
        if not codex:
            return {'ok': False, 'error': 'no codex command (not on PATH, and no Codex app copy in '
                                          '%LOCALAPPDATA%/OpenAI/Codex/bin)'}
        path = rollout(sid)
        if not path:
            return {'ok': False, 'error': 'Codex has no session file for thread %s' % sid}
        cwd, running = thread_state(path)
        if running:                                        # (a second turn beside a running one would fight it)
            return {'ok': False, 'error': 'busy: thread %s is in a turn right now; the message waits in its inbox' % sid}
        log = open(LOG, 'ab')                              # (what codex prints: the only trace of a resume that fails)
        log.write(('\n%s resume %s (cwd %s, %s)\n' % (time.strftime('%m-%d %H:%M:%S'), sid, cwd, codex)).encode())
        log.flush()
        kw = {'cwd': cwd if cwd and os.path.isdir(cwd) else None, 'stdin': subprocess.PIPE, 'stdout': log,
              'stderr': subprocess.STDOUT}
        if os.name == 'nt':
            kw['creationflags'] = 0x08000000 | 0x00000200        # (no window, its own process group)
        else:
            kw['start_new_session'] = True
        p = subprocess.Popen([codex, 'exec', 'resume', '--skip-git-repo-check'] + chat_tools(sid) + [sid, '-'], **kw)
        #  (--skip-git-repo-check: the thread's own folder, which codex exec refuses when it is not a git repository or a
        #  trusted one - seen with an app thread's folder)
        p.stdin.write(text.encode())
        p.stdin.close()
        try:                                               # (a turn takes longer than this; ending sooner = no turn)
            code = p.wait(EARLY_SECS)
        except subprocess.TimeoutExpired:
            return {'ok': True, 'mode': 'wake_closed'}
        try:
            tail = open(LOG, 'rb').read()[-600:].decode('utf-8', 'replace').strip().splitlines()[-3:]
        except OSError:
            tail = []
        if 'active writer' in ' '.join(tail):              # (the Codex app has the thread loaded: only the app can
            return dict(OPEN_IN_APP, open='codex://threads/' + sid)   # run a turn in it - seen 2026-12-04)
        return {'ok': False, 'error': 'codex exec resume ended after under %ds (exit %s) without a turn: %s (log: %s)'
                % (EARLY_SECS, code, ' | '.join(tail)[-240:], LOG)}
    return {'ok': True, 'mode': 'open', 'open': 'codex://threads/' + sid, 'open_label': 'Open the thread in Codex'}


OPEN_IN_APP = {'ok': True, 'mode': 'open', 'open_label': 'Open the thread in Codex',
               'open_hint': 'It is open in the Codex app, so Roostry cannot resume it in the background; '
                            'the message waits in its inbox.'}


def window_name(minutes):
    if not minutes:
        return 'limit'
    if minutes % 10080 == 0:
        return 'weekly limit' if minutes == 10080 else '%d-week limit' % (minutes // 10080)
    if minutes % 1440 == 0:
        return '%d-day limit' % (minutes // 1440)
    if minutes % 60 == 0:
        return '%d-hour limit' % (minutes // 60)
    return '%d-minute limit' % minutes


def usage():
    home = codex_home()
    files = sorted(glob.glob(os.path.join(home, 'sessions', '**', 'rollout-*.jsonl'), recursive=True),
                   key=os.path.getmtime, reverse=True)
    if not files:
        return {'ok': False, 'error': 'no Codex session files on this PC (%s)' % os.path.join(home, 'sessions')}
    for f in files[:20]:                                       # (the newest session that reported its limits)
        last = None
        try:
            for line in open(f, encoding='utf-8', errors='replace'):
                if '"rate_limits"' not in line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                rl = (ev.get('payload') or {}).get('rate_limits')
                if isinstance(rl, dict):
                    last = (ev.get('timestamp'), rl)
        except OSError:
            continue
        if last:
            ts, rl = last
            plans = []
            for key in ('primary', 'secondary'):
                w = rl.get(key)
                if isinstance(w, dict) and w.get('used_percent') is not None:
                    plans.append({'name': window_name(w.get('window_minutes')), 'used_pct': w['used_percent'],
                                  'resets_at': w.get('resets_at')})
            if plans:
                as_of = os.path.getmtime(f)
                return {'ok': True, 'plans': plans, 'as_of': as_of,
                        'source': "Codex's session files (rate_limits), at a session's last turn"}
    return {'ok': False, 'error': 'the Codex session files carry no plan limits yet'}


if __name__ == '__main__':
    if sys.argv[1:2] == ['usage']:
        print(json.dumps(usage()))
    else:
        print(json.dumps(wake(json.loads(sys.stdin.read() or '{}'))))
