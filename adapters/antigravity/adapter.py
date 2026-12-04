"""Roostry adapter for Antigravity (MCP client name: antigravity-client). The contract: ../ADAPTERS.md.

    adapter.py listen           pull: the bridge. Antigravity has to start it (see below); it takes the wake requests
                                from Roostry and wakes each conversation with `agentapi send-message`
    adapter.py plugin <dest>    write the plugin that hosts the bridge as a sidecar into <dest>/roostry-wake/
                                (dest: ~/.gemini/config/plugins). Changes nothing else: Antigravity's config.json is
                                the user's to change (the lines to add are printed)
    adapter.py unplugin <dest>  take that plugin folder out again

How to start the bridge. `agentapi` only works in a process Antigravity started (it needs the connection Antigravity
puts in that process's environment; this adapter never looks for it anywhere else). Two ways:
  1. plugin sidecar: `adapter.py plugin <dest>`, then enable the sidecar "roostry-wake/bridge" in Antigravity
     (config.json: "sidecars": {"roostry-wake/bridge": {"enabled": true}}) and restart Antigravity. Documented for the
     Antigravity App only.
  2. bridge conversation: in any Antigravity conversation, run this as a background command:
         python <this file> listen
     It wakes every other conversation, for as long as that process runs.

A wake is one fixed line ("New messages for you in Roostry ...") sent to the conversation: never the message's text.
The woken conversation runs with its usual permissions. ROOSTRY_ADAPTER_DRY=1: everything but the send.
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DRY = os.environ.get('ROOSTRY_ADAPTER_DRY') == '1'
HUB = [os.environ['ROOSTRY_EXE'], 'hub'] if os.environ.get('ROOSTRY_EXE') else [
    sys.executable, os.environ.get('ROOSTRY_HUB_CLI') or os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tools', 'hub.py')]
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
PLUGIN, SIDECAR = 'roostry-wake', 'bridge'
NOWINDOW = {'creationflags': 0x08000000} if os.name == 'nt' else {}


def word(x, fallback):
    """a name safe to put on a command line and in a prompt: letters, digits, _ . - only"""
    return re.sub(r'[^A-Za-z0-9_.-]', '', str(x or ''))[:48] or fallback


def agentapi():
    """Antigravity's own command, as Antigravity put it on this process's PATH (a sidecar, an Antigravity shell)"""
    return os.environ.get('ROOSTRY_AGENTAPI') or shutil.which('agentapi') or shutil.which(
        'agentapi', path=os.path.join(os.path.expanduser('~'), '.gemini', 'antigravity', 'bin'))


def act(req):
    """one wake request -> the answer"""
    conv = str(req.get('conversation') or req.get('session') or '').lower()
    if not UUID.match(conv):
        return {'ok': False, 'error': 'not an Antigravity conversation id: %r' % conv[:40]}
    sender = word(req.get('sender'), 'someone')
    room = word(req.get('room'), 'a room')
    text = ('New messages for you in Roostry (%s in #%s). Read your hub inbox and answer them.'
            % ('the user' if sender == 'user' else '@' + sender, room))
    mode = 'wake_closed'                                    # (open or closed is not known here; the send is the same)
    if DRY:
        return {'ok': True, 'mode': mode}
    exe = agentapi()
    if not exe:
        return {'ok': False, 'error': 'agentapi not found: the bridge has to be started by Antigravity'}
    try:
        r = subprocess.run([exe, 'send-message', '--title=Roostry ping in %s' % room, conv, text], capture_output=True,
                           text=True, timeout=8, **NOWINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {'ok': False, 'error': 'agentapi: %s' % type(e).__name__}
    if r.returncode:
        return {'ok': False, 'error': 'agentapi: ' + ' '.join((r.stdout or r.stderr or '').split())[:200]}
    return {'ok': True, 'mode': mode}


def listen(harness, can):
    """the bridge: answer every wake request for as long as this runs (the feed is back by itself after a hub restart)"""
    feed = subprocess.Popen(HUB + ['wake-listen', '--harness', harness, '--can', ','.join(can)], stdout=subprocess.PIPE,
                            text=True, encoding='utf-8', errors='replace', **NOWINDOW)
    print('roostry bridge: listening for %s (agentapi %s)' % (harness, 'found' if agentapi() else 'NOT FOUND'), flush=True)
    for line in feed.stdout:
        try:
            req = json.loads(line)
            wid = str(int(req['wake_id']))
        except (ValueError, KeyError, TypeError):
            continue
        res = act(req)
        print('roostry bridge: wake #%s %s' % (wid, 'ok' if res.get('ok') else 'failed: %s' % res.get('error')), flush=True)
        subprocess.run(HUB + ['wake-ack', wid, 'ok' if res.get('ok') else 'fail', res.get('mode') or '-',
                              res.get('error') or ''], capture_output=True, timeout=10, **NOWINDOW)
    return feed.wait() or 1                                 # (the feed ended: let whoever started us start us again)


def plugin(dest):
    """the plugin folder that hosts the bridge as a sidecar (the sidecar's command points back at this file)"""
    root = os.path.join(dest, PLUGIN)
    side = os.path.join(root, 'sidecars', SIDECAR)
    os.makedirs(side, exist_ok=True)
    exe = os.environ.get('ROOSTRY_EXE')
    cmd = [exe, 'run'] if exe else [sys.executable]
    files = {
        os.path.join(root, 'plugin.json'): {
            'name': PLUGIN, 'displayName': 'Roostry wake-up',
            'description': 'Lets Roostry wake idle Antigravity conversations that have new messages.'},
        os.path.join(side, 'sidecar.json'): {
            'command': cmd[0].replace(os.sep, '/'),
            'args': cmd[1:] + [os.path.join(HERE, 'adapter.py').replace(os.sep, '/'), 'listen'],
            'restart_policy': 'always', 'display_name': 'Roostry wake-up bridge',
            'description': 'Waits for wake requests from Roostry and sends each conversation one fixed line with '
                           'agentapi send-message.'}}
    for f, data in files.items():
        json.dump(data, open(f, 'w', encoding='utf-8'), indent=2)
    return {'ok': True, 'plugin': root, 'sidecar_id': '%s/%s' % (PLUGIN, SIDECAR),
            'enable': {'sidecars': {'%s/%s' % (PLUGIN, SIDECAR): {'enabled': True}}}}


def unplugin(dest):
    root = os.path.join(dest, PLUGIN)
    try:                                                    # (only the folder `plugin` wrote)
        ours = json.load(open(os.path.join(root, 'plugin.json'), encoding='utf-8')).get('name') == PLUGIN
    except (OSError, ValueError):
        ours = False
    if ours:
        shutil.rmtree(root)
        return {'ok': True, 'changed': True}
    return {'ok': True, 'changed': False}


if __name__ == '__main__':
    a = sys.argv[1:]
    if a[:1] == ['listen']:
        spec = json.load(open(os.path.join(HERE, 'adapter.json'), encoding='utf-8'))
        sys.exit(listen(spec['harness'], spec.get('can') or []))
    res = (plugin(a[1]) if a[:1] == ['plugin'] and len(a) > 1 else unplugin(a[1]) if a[:1] == ['unplugin'] and len(a) > 1
           else {'ok': False, 'error': 'usage: listen | plugin <dest> | unplugin <dest>'})
    print(json.dumps(res))
    sys.exit(0 if res.get('ok') else 1)
