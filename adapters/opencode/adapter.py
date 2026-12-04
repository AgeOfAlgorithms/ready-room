"""Roostry adapter for OpenCode (sst/opencode, the desktop app and the CLI). The contract: ../ADAPTERS.md.

    adapter.py wake      one wake request on stdin -> one answer line
    adapter.py usage     OpenCode's own plan (OpenCode Go) from its local server: GET /api/experimental/usage/limits
                         -> {location, data: {go: {rolling, weekly, monthly: {percent, resetsAt}}} | null}. Not the
                         limits of other providers' plans used through OpenCode.

OpenCode's clients share one local server. Its HTTP API takes a message for an existing session and starts the agent:
POST /api/session/{sessionID}/prompt with {"text": ...} ("Send a user message and start the agent unless resume is
false. Returns once the message is queued" - the server's own /openapi.json). That wakes an open idle session and a
closed one alike, with nobody watching, so it runs only with the user's yes (the Connect tab's switch).

The server (seen with OpenCode Desktop 2.4.4, 2026-12-04): the app runs `opencode-cli serve --service` on a port of its
own choosing on 127.0.0.1, with HTTP Basic authentication, user "opencode" and the password the app keeps in
~/.config/opencode/service.json (read only to talk to that server, with the user's yes, 2026-12-04; never stored or
shown). The address: ROOSTRY_OPENCODE_URL, else the port an opencode-cli / opencode process listens on, else
http://127.0.0.1:4096. The password: OPENCODE_SERVER_PASSWORD, else service.json, else none (a server started
without one).
"""
import base64
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

DRY = os.environ.get('ROOSTRY_ADAPTER_DRY') == '1'
NOWINDOW = {'creationflags': 0x08000000} if os.name == 'nt' else {}


def server():
    """the local server's address"""
    if os.environ.get('ROOSTRY_OPENCODE_URL'):
        return os.environ['ROOSTRY_OPENCODE_URL'].rstrip('/')
    ports = []
    try:
        if os.name == 'nt':
            out = subprocess.run(['powershell', '-NoProfile', '-Command',
                                  "$ids = (Get-Process opencode-cli, opencode -ErrorAction SilentlyContinue).Id; "
                                  "if ($ids) { Get-NetTCPConnection -State Listen -LocalAddress 127.0.0.1 "
                                  "-ErrorAction SilentlyContinue | Where-Object { $ids -contains $_.OwningProcess } | "
                                  "ForEach-Object { $_.LocalPort } }"], capture_output=True, text=True, timeout=15,
                                 **NOWINDOW).stdout
        else:
            out = ' '.join(re.findall(r'127\.0\.0\.1:(\d+)\s.*opencode', subprocess.run(
                ['ss', '-ltnpH'], capture_output=True, text=True, timeout=10).stdout))
        ports = [int(p) for p in out.split() if p.strip().isdigit()]
    except (OSError, subprocess.SubprocessError):
        pass
    for p in ports:                                            # (the one that answers as OpenCode's server)
        try:
            urllib.request.urlopen('http://127.0.0.1:%d/global/health' % p, timeout=2).read()
            return 'http://127.0.0.1:%d' % p
        except (urllib.error.URLError, OSError):
            continue
    return DEFAULT


DEFAULT = 'http://127.0.0.1:4096'                              # (opencode serve's default port, when no app server is found)


def missing(url, e):
    """the error for a server that did not answer"""
    if url == DEFAULT and not os.environ.get('ROOSTRY_OPENCODE_URL'):
        return ("OpenCode's server is not running (no OpenCode process listening; nothing at the default %s either). "
                "Opening the OpenCode app starts it." % url)
    return 'no OpenCode server at %s: %s' % (url, e)


def headers():
    pw = os.environ.get('OPENCODE_SERVER_PASSWORD')
    if not pw:
        try:
            pw = json.load(open(os.path.join(os.path.expanduser('~'), '.config', 'opencode', 'service.json'),
                                encoding='utf-8')).get('password')
        except (OSError, ValueError):
            pw = None
    h = {'Content-Type': 'application/json'}
    if pw:
        user = os.environ.get('OPENCODE_SERVER_USERNAME') or 'opencode'
        h['Authorization'] = 'Basic ' + base64.b64encode(('%s:%s' % (user, pw)).encode()).decode()
    return h


def call(url, path, body=None, timeout=8):
    req = urllib.request.Request(url + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers=headers())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b'null')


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
    url = server()
    try:
        call(url, '/api/session/%s/prompt' % sid, {'text': text})
    except urllib.error.HTTPError as e:
        return {'ok': False, 'error': 'OpenCode\'s server at %s answered %d%s' % (
            url, e.code, ' (its password: service.json / OPENCODE_SERVER_PASSWORD)' if e.code == 401 else '')}
    except (urllib.error.URLError, OSError) as e:
        return {'ok': False, 'error': missing(url, e)}
    return {'ok': True, 'mode': 'wake_closed'}


def usage():
    url = server()
    try:
        d = call(url, '/api/experimental/usage/limits', timeout=5)
    except (urllib.error.URLError, OSError, ValueError) as e:
        return {'ok': False, 'error': 'no answer from OpenCode\'s server at %s (%s)' % (url, type(e).__name__)}
    go = (((d or {}).get('data') or {}).get('go')) or {}
    plans = []
    for key, label in (('rolling', 'rolling limit'), ('weekly', 'weekly limit'), ('monthly', 'monthly limit')):
        w = go.get(key)
        if isinstance(w, dict) and w.get('percent') is not None:
            reset = w.get('resetsAt')
            if isinstance(reset, (int, float)) and reset > 1e11:
                reset = reset / 1000.0
            plans.append({'name': label, 'used_pct': w['percent'], 'resets_at': reset})
    if not plans:
        return {'ok': False, 'error': 'OpenCode reports no plan of its own (no OpenCode Go subscription)'}
    return {'ok': True, 'plans': plans, 'as_of': time.time(), 'source': "OpenCode's local server (OpenCode Go plan)"}


if __name__ == '__main__':
    if sys.argv[1:2] == ['usage']:
        print(json.dumps(usage()))
    else:
        print(json.dumps(wake(json.loads(sys.stdin.read() or '{}'))))
