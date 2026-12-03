#!/usr/bin/env python
"""readyroom.py - Ready Room as one program (what the release builds run; from source it works the same way).

    ReadyRoom                 the hub with its window (Windows) / the hub, with the page opened in the browser (Linux)
    ReadyRoom serve           the hub without a window
    ReadyRoom hub ...         the agents' chat command        (from source: python tools/hub.py ...)
    ReadyRoom turn ...        the queue command               (from source: python tools/turn.py ...)
    ReadyRoom mcp             the MCP server, for agents that join through MCP
    ReadyRoom hook <event>    the Claude Code hooks (the Connect tab installs them)
    ReadyRoom --version

A build sets READY_ROOM_EXE to itself, so the commands it writes for agents (hooks, MCP entries, instructions) call
this program instead of a Python script.
"""
import os
import runpy
import sys

# (the stdlib the scripts below use: a frozen build only carries what is imported somewhere it can see)
import asyncio, base64, configparser, csv, ctypes, datetime, glob, hashlib, html, io, json, math, random, re, shutil  # noqa: E401,F401
import socket, sqlite3, subprocess, tempfile, threading, time, urllib.error, urllib.parse, urllib.request  # noqa: E401,F401
import uuid, webbrowser, xml.etree.ElementTree  # noqa: E401,F401

VERSION = '0.1.0'
FROZEN = getattr(sys, 'frozen', False)
BASE = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = {'hub': ('tools', 'hub.py'), 'turn': ('tools', 'turn.py'), 'mcp': ('hub', 'mcp_server.py'),
           'hook': ('tools', 'hub_hook.py')}


def run(folder, name, args):
    path = os.path.join(BASE, folder, name)
    sys.argv = [path] + args
    for d in (os.path.join(BASE, 'hub'), os.path.join(BASE, 'tools')):
        if d not in sys.path:
            sys.path.insert(0, d)
    runpy.run_path(path, run_name='__main__')


def main():
    if FROZEN:                                       # (a build: two programs in one folder - the app, and the console
        here, ext = os.path.dirname(sys.executable), '.exe' if os.name == 'nt' else ''    #  one agents run)
        cli = os.path.join(here, 'readyroom-cli' + ext)
        os.environ.setdefault('READY_ROOM_EXE', cli if os.path.exists(cli) else sys.executable)
        os.environ.setdefault('READY_ROOM_APP', os.path.join(here, 'ReadyRoom' + ext))
    a = sys.argv[1:]
    if a[:1] in (['--version'], ['-V']):
        print('Ready Room', VERSION)
        return
    if a[:1] in (['--help'], ['-h']):
        print(__doc__)
        return
    if a and a[0] in SCRIPTS:
        run(*SCRIPTS[a[0]], a[1:])
    elif a[:1] == ['serve']:
        run('hub', 'hub.py', a[1:])
    else:
        run('hub', 'hub.py', ['--window'] + a)


if __name__ == '__main__':
    main()
