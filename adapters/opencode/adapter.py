"""Roostry adapter for OpenCode (sst/opencode). The contract: ../ADAPTERS.md. Built from OpenCode's documentation
and source only: OpenCode is not installed on the PC it was written on, so nothing here has been seen working.

    adapter.py wake      one wake request on stdin -> one answer line

OpenCode's local clients (the TUI included) share one background server. Its HTTP API takes a message for an
existing session and starts the agent: POST /api/session/{sessionID}/prompt with {"text": ...} ("Send a user message
and start the agent unless resume is false. Returns once the message is queued" - packages/protocol/openapi.json).
That wakes an open idle session and a closed one alike, with nobody watching, so it runs only with the user's yes
(config.json "wake_unattended": ["opencode"]). The server address: ROOSTRY_OPENCODE_URL, else http://127.0.0.1:4096
(the port OpenCode's own web client defaults to - an assumption to check on a real install).
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

DRY = os.environ.get('ROOSTRY_ADAPTER_DRY') == '1'
URL = os.environ.get('ROOSTRY_OPENCODE_URL', 'http://127.0.0.1:4096').rstrip('/')


def wake(req):
    sid = str(req.get('session') or '')
    if not re.fullmatch(r'ses_[A-Za-z0-9]{6,64}', sid):
        return {'ok': False, 'error': 'not an OpenCode session id: %r (it joined without its own id?)' % sid[:40]}
    if os.environ.get('ROOSTRY_UNATTENDED') != '1' and not DRY:
        return {'ok': False, 'error': 'waking OpenCode sessions unattended is not allowed'}
    who = req.get('sender') or 'someone'
    text = ('New messages for you in Roostry (%s in #%s). Read them with hub_inbox and answer them.'
            % ('the user' if who == 'user' else '@' + who, req.get('room') or '?'))
    if DRY:
        return {'ok': True, 'mode': 'wake_closed'}
    body = json.dumps({'text': text}).encode()
    r = urllib.request.Request('%s/api/session/%s/prompt' % (URL, sid), data=body,
                               headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(r, timeout=8) as resp:
            if resp.status >= 300:
                return {'ok': False, 'error': 'OpenCode answered %d' % resp.status}
    except (urllib.error.URLError, OSError) as e:
        return {'ok': False, 'error': 'no OpenCode server at %s: %s' % (URL, e)}
    return {'ok': True, 'mode': 'wake_closed'}


if __name__ == '__main__':
    print(json.dumps(wake(json.loads(sys.stdin.read() or '{}'))))
