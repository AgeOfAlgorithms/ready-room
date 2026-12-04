"""Roostry adapter for Cursor (renamed Grok Build around 2026-11-30). The contract: ../ADAPTERS.md. Built from its
documentation only: Cursor is not installed on the PC it was written on, so nothing here has been seen working, and
the MCP client name it sends is not documented (community lists say "cursor-vscode", an issue shows "cursor").

    adapter.py wake      one wake request on stdin -> one answer line

Cursor cannot be woken from outside. Its documented deep link opens a new agent chat with a prompt filled in, never
sent ("Deeplinks never trigger automatic execution", at most 10,000 characters): the notification offers it. It is a
new chat, not the agent's own conversation, so the prompt says who it is for.
"""
import json
import sys
import urllib.parse


def wake(req):
    who = req.get('sender') or 'someone'
    text = ('Roostry: new messages for @%s (%s in #%s). Read them with the hub tools (hub_inbox) and answer them.'
            % (req.get('name') or '?', 'the user' if who == 'user' else '@' + who, req.get('room') or '?'))
    return {'ok': True, 'mode': 'open_prefilled',
            'open': 'cursor://anysphere.cursor-deeplink/prompt?' + urllib.parse.urlencode({'text': text[:9000]},
                                                                                           quote_via=urllib.parse.quote)}


if __name__ == '__main__':
    print(json.dumps(wake(json.loads(sys.stdin.read() or '{}'))))
