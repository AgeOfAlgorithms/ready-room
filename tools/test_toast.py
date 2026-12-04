#!/usr/bin/env python
"""Show one wake notification exactly as the hub shows it, with targets that tell apart which part opened what:

    python tools/test_toast.py                 button 1 opens Windows' notification settings (ms-settings:)
    python tools/test_toast.py --link URL      button 1 opens URL (e.g. claude://claude.ai/new?q=test)

The notification's body opens the Roostry page, its second button "Open Roostry" too. If button 1 opens the Roostry
page instead of its own link, the button's protocol activation is not being used. Needs a person to click; Windows only.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'hub'))
import wake  # noqa: E402

link = sys.argv[sys.argv.index('--link') + 1] if '--link' in sys.argv else 'ms-settings:notifications'
label = '1: open %s' % link.split(':', 1)[0]
page = 'http://127.0.0.1:47812/#chat/harness-tests'
wake.show_toast('Roostry toast test', 'Body click: the Roostry page.\nButton 1: %s' % link[:60], page,
                {'link': link, 'label': label})
print('shown: body -> %s; button 1 (%s) -> %s; button 2 -> the Roostry page' % (page, label, link))
