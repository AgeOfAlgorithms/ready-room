"""Roostry adapter for Claude Code (CLI and the VS Code extension). The contract: ../ADAPTERS.md.

    adapter.py wake               one wake request on stdin -> one answer line
    adapter.py install <folder>   arm: the rewake hook in the folder's .claude/settings.local.json (idempotent)
    adapter.py remove <folder>    take it out again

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
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
MARK = 'listen --rewake'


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
    want = {'type': 'command', 'command': hook_command(), 'asyncRewake': True, 'timeout': 86400}
    have = [h for g in cur.get('hooks', {}).get('Stop', []) for h in g.get('hooks', []) if MARK in (h.get('command') or '')]
    if have == [want]:
        return {'ok': True, 'changed': False}
    strip(cur)
    cur.setdefault('hooks', {}).setdefault('Stop', []).append({'hooks': [want]})
    os.makedirs(os.path.dirname(f), exist_ok=True)
    json.dump(cur, open(f, 'w', encoding='utf-8'), indent=2)
    return {'ok': True, 'changed': True}


def remove(folder):
    f, cur = settings(folder)
    if not cur:
        return {'ok': True, 'changed': False}
    strip(cur)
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
    res = (wake() if a[:1] == ['wake'] else install(a[1]) if a[:1] == ['install'] and len(a) > 1
           else remove(a[1]) if a[:1] == ['remove'] and len(a) > 1 else {'ok': False, 'error': 'usage: wake | install <folder> | remove <folder>'})
    print(json.dumps(res))
    sys.exit(0 if res.get('ok') else 1)
