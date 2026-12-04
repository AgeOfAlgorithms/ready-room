"""adapters.py - finding and running harness adapters. Harness-agnostic: everything about a harness is in its folder.

An adapter is a folder `adapters/<name>/` (in the repository, or in the data folder's `adapters/` for the user's own)
with an `adapter.json` manifest; adapters/ADAPTERS.md is the contract and adapters/_template/ a starting point.

    {"harness": "claude-code",            the label agents of this harness carry
     "match": ["claude-code"],            other labels it answers for (MCP clientInfo names), optional
     "kind": "push" | "pull",
     "can": ["arm", "open_prefilled"],    arm, wake_open, wake_closed, open_prefilled (none = notification only)
     "run": ["{python}", "{dir}/adapter.py", "wake"],         push: one wake request on stdin, one answer line out
     "listen": ["{python}", "{dir}/adapter.py", "listen"],    pull: how its bridge is started (by the harness)
     "install": [... "install", "{folder}"], "remove": [... "remove", "{folder}"],   optional: a joined folder
     "seen": "...", "docs": "..."}        what was seen working, what is only from documentation

`{python}` is this Python (a build: its own command with `run`), `{dir}` the adapter's folder, `{folder}` a folder
being joined or removed. Folders starting with "_" are templates and never used.
"""
import glob
import json
import os
import subprocess
import sys

CAN = ('arm', 'wake_open', 'wake_closed', 'open_prefilled')


def roots(root, data):
    return [os.path.join(root, 'adapters'), os.path.join(data, 'adapters')]


def load(dirs):
    """every adapter's manifest (the data folder's own override the repository's of the same harness)"""
    out = {}
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, '*', 'adapter.json'))):
            if os.path.basename(os.path.dirname(f)).startswith('_'):
                continue
            try:
                spec = json.load(open(f, encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if not spec.get('harness'):
                continue
            spec['_dir'] = os.path.dirname(f)
            out[spec['harness']] = spec
    return list(out.values())


def find(dirs, harness):
    if not harness:
        return None
    for spec in load(dirs):
        if harness == spec['harness'] or harness in (spec.get('match') or []):
            return spec
    return None


def command(spec, key, folder=''):
    """the manifest's command `key` ready to run"""
    exe = os.environ.get('ROOSTRY_EXE')                    # (a build has no Python: its own command runs the script)
    cmd = []
    for x in spec.get(key) or []:
        if x == '{python}':
            cmd += [exe, 'run'] if exe else [sys.executable]
        else:
            cmd.append(str(x).replace('{dir}', spec['_dir']).replace('{folder}', folder))
    return cmd


def run_all(dirs, key, folder, log=print):
    """every adapter's install / remove for a folder being joined or removed (each is idempotent)"""
    for spec in load(dirs):
        cmd = command(spec, key, folder)
        if not cmd:
            continue
        try:
            r = subprocess.run(cmd, cwd=spec['_dir'], capture_output=True, text=True, timeout=30,
                               **({'creationflags': 0x08000000} if os.name == 'nt' else {}))
            if r.returncode:
                log('adapter %s %s %s: %s' % (spec['harness'], key, folder, (r.stderr or r.stdout)[-300:]))
        except Exception as e:
            log('adapter %s %s %s: %s' % (spec['harness'], key, folder, e))
