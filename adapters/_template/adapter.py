"""Template for a Roostry harness adapter (copy the folder, rename it, fill in `act`). The contract: ../ADAPTERS.md.

    adapter.py wake      push: one wake request on stdin -> one answer line on stdout
    adapter.py listen    pull: a bridge the harness starts; it takes the requests from Roostry and answers each

Test: python tools/test_adapter.py adapters/<name>
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DRY = os.environ.get('ROOSTRY_ADAPTER_DRY') == '1'          # (the test: everything but the harness action)
HUB = ([os.environ['ROOSTRY_EXE'], 'hub'] if os.environ.get('ROOSTRY_EXE') else      # (a build: its own command)
       [sys.executable, os.environ.get('ROOSTRY_HUB_CLI') or os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tools',
                                                                          'hub.py')])


def act(req):
    """the harness action for one request -> the answer. Replace this."""
    conv = str(req.get('conversation') or '')
    if not conv:
        return {'ok': False, 'error': 'no conversation id in the request'}
    if DRY:
        return {'ok': True, 'mode': 'wake_closed'}
    # e.g. subprocess.run(['my-harness', 'send', conv, 'New messages in Roostry: read your hub inbox'], check=True)
    return {'ok': False, 'error': 'the template does nothing'}


def listen(harness, can):
    """pull: keep a feed open and answer each request (the harness starts this, e.g. as a background process)"""
    feed = subprocess.Popen(HUB + ['wake-listen', '--harness', harness, '--can', ','.join(can)], stdout=subprocess.PIPE,
                            text=True)
    for line in feed.stdout:
        req = json.loads(line)
        res = act(req)
        subprocess.run(HUB + ['wake-ack', str(req['wake_id']), 'ok' if res.get('ok') else 'fail', res.get('mode', ''),
                              res.get('error') or ''], capture_output=True)


if __name__ == '__main__':
    spec = json.load(open(os.path.join(HERE, 'adapter.json'), encoding='utf-8'))
    if sys.argv[1:2] == ['listen']:
        listen(spec['harness'], spec.get('can') or [])
    else:
        print(json.dumps(act(json.loads(sys.stdin.read() or '{}'))))
