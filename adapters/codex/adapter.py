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

DRY = os.environ.get('ROOSTRY_ADAPTER_DRY') == '1'


def wake(req):
    sid = str(req.get('session') or '')
    if not re.fullmatch(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}', sid):
        return {'ok': False, 'error': 'not a Codex session id: %r (it joined without its own id?)' % sid[:40]}
    who = req.get('sender') or 'someone'
    text = ('New messages for you in Roostry (%s in #%s). Read them with hub_inbox and answer them.'
            % ('the user' if who == 'user' else '@' + who, req.get('room') or '?'))
    if os.environ.get('ROOSTRY_UNATTENDED') == '1':
        codex = shutil.which('codex')
        if DRY:
            return {'ok': True, 'mode': 'wake_closed'}
        if not codex:
            return {'ok': False, 'error': 'no codex command on PATH'}
        kw = {'cwd': req.get('cwd') or None, 'stdin': subprocess.PIPE, 'stdout': subprocess.DEVNULL,
              'stderr': subprocess.DEVNULL}
        if os.name == 'nt':
            kw['creationflags'] = 0x08000000 | 0x00000200        # (no window, its own process group)
        else:
            kw['start_new_session'] = True
        p = subprocess.Popen([codex, 'exec', 'resume', sid, '-'], **kw)
        p.stdin.write(text.encode())
        p.stdin.close()
        return {'ok': True, 'mode': 'wake_closed'}
    return {'ok': True, 'mode': 'open', 'open': 'codex://threads/' + sid}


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
    home = os.environ.get('CODEX_HOME') or os.path.join(os.path.expanduser('~'), '.codex')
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
