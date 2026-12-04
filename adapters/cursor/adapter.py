"""Roostry adapter for Cursor (renamed Grok Build around 2026-11-30). The contract: ../ADAPTERS.md. Seen working with Cursor
(2026-12-04): it joins as "cursor-vscode", and the link opens its "Create chat with prompt" box with the line.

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
    if req.get('session'):                                 # (a new chat: with the agent's session it answers as that agent)
        text += ' Pass session="%s" on every hub_* call, so you answer as @%s.' % (req['session'], req.get('name') or '?')
    return {'ok': True, 'mode': 'open_prefilled', 'open_label': 'Open a new Cursor chat',
            'open_hint': 'Cursor asks "Create chat with prompt"; the line is filled in, not sent.',
            'open': 'cursor://anysphere.cursor-deeplink/prompt?' + urllib.parse.urlencode({'text': text[:9000]},
                                                                                           quote_via=urllib.parse.quote)}


if __name__ == '__main__':
    print(json.dumps(wake(json.loads(sys.stdin.read() or '{}'))))
