"""Roostry adapter for the Claude desktop app (its chats; Claude Code sessions have their own adapter). The contract:
../ADAPTERS.md. Built from documentation only: not seen working here, and the MCP client name it sends ("claude-ai")
comes from a community list, not from Anthropic.

    adapter.py wake      one wake request on stdin -> one answer line

A chat cannot be woken from outside. The documented link claude://claude.ai/new?q=... opens a new chat with the
prompt filled in ("No link sends a prompt automatically"); the notification offers it. A link to an existing chat
cannot fill anything in, so the new chat's prompt says who it is for.
"""
import json
import sys
import urllib.parse


def wake(req):
    who = req.get('sender') or 'someone'
    text = ('Roostry: new messages for @%s (%s in #%s). Read them with the hub tools (hub_inbox) and answer them.'
            % (req.get('name') or '?', 'the user' if who == 'user' else '@' + who, req.get('room') or '?'))
    if req.get('session'):                                 # (a new chat: with the agent's session it answers as that agent)
        text += ' Pass session="%s" on every hub_* call, so you answer as @%s.' % (req['session'], req.get('name') or '?')
    return {'ok': True, 'mode': 'open_prefilled', 'open_label': 'Open a new Claude chat',
            'open_hint': 'Opens a new Claude Desktop chat with a line filled in, not sent: press Enter to send it.',
            'open': 'claude://claude.ai/new?' + urllib.parse.urlencode({'q': text}, quote_via=urllib.parse.quote)}


if __name__ == '__main__':
    print(json.dumps(wake(json.loads(sys.stdin.read() or '{}'))))
