"""Roostry adapter for OpenAI Codex (CLI and desktop app). The contract: ../ADAPTERS.md. Built from Codex's
documentation and source only: Codex is not installed on the PC it was written on, so nothing here has been seen
working.

    adapter.py wake      one wake request on stdin -> one answer line

With the user's yes for Codex (config.json "wake_unattended": ["codex-mcp-client"], passed in as
ROOSTRY_UNATTENDED=1): `codex exec resume <session id> -` with the message on stdin ("Prompt to send after resuming
the session" - codex-rs/exec/src/cli.rs). It runs a whole turn, so it is started in the background and the answer
comes at once. The session keeps its own sandbox; approval requests are rejected in exec mode, and this adapter does
not turn approvals off. Without the yes: the link that opens the thread in the Codex desktop app (codex://threads/<id>,
nothing filled in), which the notification offers.
"""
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


if __name__ == '__main__':
    print(json.dumps(wake(json.loads(sys.stdin.read() or '{}'))))
