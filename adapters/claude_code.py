"""claude_code.py - Roostry's push adapter for Claude Code (see hub/wake.py for the contract).

Reads one wake request (JSON) on stdin, prints one answer line. Claude Code cannot be woken from outside while it is
closed, so the answer is the link that opens the session in VS Code with a message filled in, not sent (documented:
vscode://anthropic.claude-code/open?session=<id>&prompt=<text>); the hub's notification offers it as a button.
A session that is open keeps its own listener armed (hub.py listen --rewake as an asyncRewake Stop hook) and never
gets here.
"""
import json
import sys
import urllib.parse

req = json.loads(sys.stdin.read() or '{}')
sid = str(req.get('session') or '')
if not sid:
    print(json.dumps({'ok': False, 'error': 'no Claude Code session id in the request'}))
    sys.exit(0)
who = req.get('sender') or 'someone'
who = 'the user' if who == 'user' else '@' + who
prompt = 'New messages for you in Roostry (%s in #%s). Read your hub inbox and answer them.' % (who, req.get('room') or '?')
link = 'vscode://anthropic.claude-code/open?' + urllib.parse.urlencode({'session': sid, 'prompt': prompt},
                                                                        quote_via=urllib.parse.quote)
print(json.dumps({'ok': True, 'mode': 'open_prefilled', 'open': link}))
