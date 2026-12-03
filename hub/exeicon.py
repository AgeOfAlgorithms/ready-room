"""exeicon.py - the icon of a program on this machine, as a small PNG (the window shows each task with the icon of the
program it ran, found from the task's processes - nothing about any program is written into Ready Room).

    png_of(exe, cache_dir) -> path of a PNG, or None when the program has no icon we can read

Windows: the icon inside the .exe (System.Drawing through PowerShell, so nothing to install). Linux (programs carry
no icon there): a Steam game's steam_icon_<app id>, else the program's
desktop entry's icon, or an icon with the program's name in the usual icon folders. Each program is looked up once;
the answer (a PNG, or "none") is kept in cache_dir.
"""
import configparser
import glob
import hashlib
import os
import re
import shutil
import subprocess

NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
PS = ("Add-Type -AssemblyName System.Drawing; "
      "$i = [System.Drawing.Icon]::ExtractAssociatedIcon('{src}'); "
      "if ($i) {{ $i.ToBitmap().Save('{dst}', [System.Drawing.Imaging.ImageFormat]::Png) }}")
SIZES = ('256x256', '128x128', '64x64', '48x48', '32x32', 'scalable')


def _windows(exe, dst):
    q = lambda s: s.replace("'", "''")                       # (a single-quoted PowerShell string)
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', PS.format(src=q(exe), dst=q(dst))],
                   capture_output=True, creationflags=NOWIN, timeout=20)
    return os.path.exists(dst)


def _linux_icon_name(exe):
    """the Icon= of a desktop entry whose Exec runs this program, else the program's own name"""
    base = os.path.basename(exe)
    dirs = [os.path.expanduser('~/.local/share/applications'), '/usr/share/applications',
            '/usr/local/share/applications', '/var/lib/flatpak/exports/share/applications']
    for d in dirs:
        for f in glob.glob(os.path.join(d, '*.desktop')):
            cp = configparser.RawConfigParser(strict=False, interpolation=None)
            try:
                cp.read(f, encoding='utf-8')
                ex = cp.get('Desktop Entry', 'Exec', fallback='').split()
                if ex and os.path.basename(ex[0].strip('"')) == base:
                    return cp.get('Desktop Entry', 'Icon', fallback='') or base
            except (configparser.Error, OSError, UnicodeDecodeError):
                pass
    return base


def _steam_icon_name(exe):
    """a game Steam installed (.../steamapps/common/<folder>/...): Steam keeps its icon as steam_icon_<app id>, and
    the app id is in the appmanifest that names that folder"""
    parts = os.path.normpath(exe).split(os.sep)
    low = [p.lower() for p in parts]
    for i in range(len(parts) - 2):
        if low[i] == 'steamapps' and low[i + 1] == 'common':
            apps, folder = os.sep.join(parts[:i + 1]) or os.sep, parts[i + 2]
            for f in glob.glob(os.path.join(apps, 'appmanifest_*.acf')):
                try:
                    text = open(f, encoding='utf-8', errors='replace').read()
                except OSError:
                    continue
                if re.search(r'"installdir"\s+"%s"' % re.escape(folder), text, re.I):
                    m = re.search(r'"appid"\s+"(\d+)"', text)
                    if m:
                        return 'steam_icon_' + m.group(1)
    return None


def _linux(exe, dst):
    name = _steam_icon_name(exe) or _linux_icon_name(exe)
    if os.path.isabs(name) and name.endswith('.png') and os.path.exists(name):
        shutil.copyfile(name, dst)
        return True
    roots = [os.path.expanduser('~/.local/share/icons'), '/usr/share/icons', '/usr/share/pixmaps']
    for root in roots:
        cands = [os.path.join(root, name + '.png')]
        for theme in ('hicolor', '*'):
            for size in SIZES:
                cands += glob.glob(os.path.join(root, theme, size, 'apps', name + '.png'))
        for c in cands:
            if os.path.exists(c):
                shutil.copyfile(c, dst)
                return True
    return False


def png_of(exe, cache_dir):
    if not exe:
        return None
    os.makedirs(cache_dir, exist_ok=True)
    key = hashlib.sha1(exe.lower().encode('utf-8', 'replace')).hexdigest()[:16]
    dst, none = os.path.join(cache_dir, key + '.png'), os.path.join(cache_dir, key + '.none')
    if os.path.exists(dst):
        return dst
    if os.path.exists(none) or not os.path.exists(exe):
        return None
    try:
        ok = _windows(exe, dst) if os.name == 'nt' else _linux(exe, dst)
    except (OSError, subprocess.SubprocessError):
        ok = False
    if ok:
        return dst
    open(none, 'w').close()
    return None
