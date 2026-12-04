"""Roostry adapter for Claude Code (CLI and the VS Code extension). The contract: ../ADAPTERS.md.

    adapter.py wake               one wake request on stdin -> one answer line
    adapter.py install <folder>   arm: the rewake hook in the folder's .claude/settings.local.json, and the status
                                  line that reports the plan's limits (only where no status line is set; idempotent)
    adapter.py remove <folder>    take them out again
    adapter.py usage              how much of the plan's limits is used, from what the status line last saw
    adapter.py statusline         the status line command (Claude Code runs it, with the session's state on stdin)

usage: the status line's input is the one documented place with the plan's limits: rate_limits.five_hour /
seven_day {used_percentage, resets_at} (code.claude.com/docs/en/statusline; Pro, Max and Ultra plans, after the
session's first reply). The status line command keeps the last figures in Roostry's data folder and shows them;
`usage` reads them back. No credentials are read.

arm: an asyncRewake Stop hook runs `hub.py listen --rewake` at every turn end; a ping makes it exit 2 with the pings
on stderr, which starts the idle session's next turn (Claude Code docs: hooks reference, asyncRewake). Open sessions
are woken that way and never reach `wake`. SessionStart is not used: such a hook held the session's start until it
ended on Claude Code 2.0.50.
open_prefilled: a closed session cannot be woken from outside; `wake` answers with the documented link that opens it
in VS Code with a message filled in, not sent (vscode://anthropic.claude-code/open?session=<id>&prompt=<text>); the
hub's notification offers it as a button.
ROOSTRY_ADAPTER_DRY=1 changes nothing here (it never acts by itself).
"""
import json
import os
import sys
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = 'listen --rewake'
LINE_MARK = 'adapter.py" statusline'
STATE = os.path.join(os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME') or
                     os.path.join(os.path.expanduser('~'), '.local', 'share'),
                     'Roostry' if os.name == 'nt' else 'roostry', 'usage', 'claude-code.json')
WINDOWS = (('five_hour', '5-hour limit'), ('seven_day', 'weekly limit'))


def wake():
    req = json.loads(sys.stdin.read() or '{}')
    sid = str(req.get('session') or '')
    if not sid:
        return {'ok': False, 'error': 'no Claude Code session id in the request'}
    who = req.get('sender') or 'someone'
    who = 'the user' if who == 'user' else '@' + who
    prompt = ('New messages for you in Roostry (%s in #%s). Read your hub inbox and answer them.'
              % (who, req.get('room') or '?'))
    link = 'vscode://anthropic.claude-code/open?' + urllib.parse.urlencode({'session': sid, 'prompt': prompt},
                                                                            quote_via=urllib.parse.quote)
    return {'ok': True, 'mode': 'open_prefilled', 'open': link}


def me_command(arg):
    if os.environ.get('ROOSTRY_EXE'):
        return '"%s" run "%s" %s' % (os.environ['ROOSTRY_EXE'].replace(os.sep, '/'),
                                     os.path.join(HERE, 'adapter.py').replace(os.sep, '/'), arg)
    return 'python "%s" %s' % (os.path.join(HERE, 'adapter.py').replace(os.sep, '/'), arg)


def statusline():
    """Claude Code's status line: keep the plan's limits for `usage`, and show them"""
    try:
        d = json.loads(sys.stdin.read() or '{}')
    except ValueError:
        d = {}
    rl = d.get('rate_limits') or {}
    shown = []
    try:                                                       # (that it ran at all, with or without limits)
        os.makedirs(os.path.dirname(STATE), exist_ok=True)
        json.dump({'as_of': time.time(), 'rate_limits': bool(rl)}, open(STATE.replace('.json', '-seen.json'), 'w'))
    except OSError:
        pass
    if any(isinstance(rl.get(k), dict) for k, _ in WINDOWS):
        try:
            os.makedirs(os.path.dirname(STATE), exist_ok=True)
            tmp = STATE + '.tmp'
            json.dump({'rate_limits': {k: rl[k] for k, _ in WINDOWS if isinstance(rl.get(k), dict)}, 'as_of': time.time()},
                      open(tmp, 'w', encoding='utf-8'))
            os.replace(tmp, STATE)
        except OSError:
            pass
        for k, label in (('five_hour', '5h'), ('seven_day', 'week')):
            w = rl.get(k)
            if isinstance(w, dict) and w.get('used_percentage') is not None:
                shown.append('%s %d%%' % (label, round(w['used_percentage'])))
    model = ((d.get('model') or {}).get('display_name') or '') if isinstance(d.get('model'), dict) else ''
    return ' | '.join([x for x in [model, ' · '.join(shown)] if x])


def usage():
    try:
        st = json.load(open(STATE, encoding='utf-8'))
    except (OSError, ValueError):
        try:
            json.load(open(STATE.replace('.json', '-seen.json'), encoding='utf-8'))
            return {'ok': False, 'error': 'Roostry\'s status line runs, but Claude Code gave it no plan limits (they come '
                    'only on Pro, Max and Ultra plans, after a session\'s first reply)'}
        except (OSError, ValueError):
            return {'ok': False, 'error': 'no Claude Code session has run Roostry\'s status line yet (it gets the plan\'s '
                    'limits; the VS Code panel may not run status lines, a terminal session does)'}
    now, plans = time.time(), []
    for k, label in WINDOWS:
        w = st.get('rate_limits', {}).get(k)
        if isinstance(w, dict) and (not w.get('resets_at') or w['resets_at'] > now):   # (a window past its reset is gone)
            plans.append({'name': label, 'used_pct': w.get('used_percentage'), 'resets_at': w.get('resets_at')})
    if not plans:
        return {'ok': False, 'error': 'the last figures are from before the limits reset; they come back with the next '
                'reply in any session', 'as_of': st.get('as_of')}
    return {'ok': True, 'plans': plans, 'as_of': st.get('as_of'),
            'source': "Claude Code's status line (rate_limits), at a session's last reply"}


def hook_command():
    exe = os.environ.get('ROOSTRY_EXE')                        # (a build: its own command)
    if exe:
        return '"%s" hub listen --rewake --minutes 1400' % exe.replace(os.sep, '/')
    hub = os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tools', 'hub.py')
    return 'python "%s" listen --rewake --minutes 1400' % hub.replace(os.sep, '/')


def settings(folder):
    f = os.path.join(folder, '.claude', 'settings.local.json')
    try:
        return f, (json.load(open(f, encoding='utf-8')) if os.path.exists(f) else {})
    except ValueError:
        return f, None


def strip(cur):
    stop = cur.get('hooks', {}).get('Stop', [])
    for g in stop:
        g['hooks'] = [h for h in g.get('hooks', []) if MARK not in (h.get('command') or '')]
    stop[:] = [g for g in stop if g.get('hooks')]


def install(folder):
    f, cur = settings(folder)
    if cur is None:
        return {'ok': False, 'error': f + ' is not valid JSON'}
    changed = False
    want = {'type': 'command', 'command': hook_command(), 'asyncRewake': True, 'timeout': 86400}
    have = [h for g in cur.get('hooks', {}).get('Stop', []) for h in g.get('hooks', []) if MARK in (h.get('command') or '')]
    if have != [want]:
        strip(cur)
        cur.setdefault('hooks', {}).setdefault('Stop', []).append({'hooks': [want]})
        changed = True
    line = {'type': 'command', 'command': me_command('statusline')}
    sl = cur.get('statusLine')
    if not sl or (LINE_MARK in (sl.get('command') or '') and sl != line):    # (never over the user's own)
        cur['statusLine'] = line
        changed = True
    if changed:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        json.dump(cur, open(f, 'w', encoding='utf-8'), indent=2)
    return {'ok': True, 'changed': changed}


def remove(folder):
    f, cur = settings(folder)
    if not cur:
        return {'ok': True, 'changed': False}
    strip(cur)
    if LINE_MARK in ((cur.get('statusLine') or {}).get('command') or ''):
        cur.pop('statusLine')
    cur.setdefault('hooks', {})
    if not cur['hooks'].get('Stop'):
        cur['hooks'].pop('Stop', None)
    if not cur.get('hooks'):
        cur.pop('hooks', None)
    if cur:
        json.dump(cur, open(f, 'w', encoding='utf-8'), indent=2)
    else:
        os.remove(f)
    return {'ok': True, 'changed': True}


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['statusline']:
        sys.stdout.reconfigure(encoding='utf-8')               # (Claude Code reads it as UTF-8; Windows would write cp1252)
        print(statusline())
        sys.exit(0)
    res = (wake() if a[:1] == ['wake'] else usage() if a[:1] == ['usage'] else install(a[1]) if a[:1] == ['install'] and len(a) > 1
           else remove(a[1]) if a[:1] == ['remove'] and len(a) > 1 else {'ok': False, 'error': 'usage: wake | install <folder> | remove <folder>'})
    print(json.dumps(res))
    sys.exit(0 if res.get('ok') else 1)
