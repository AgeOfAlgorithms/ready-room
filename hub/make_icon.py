#!/usr/bin/env python
"""make_icon.py - draws Ready Room's mark (two angular R's, mirrored, a gap between them; paper and ink) and writes
hub/ready-room.ico (the window, the shortcut, the taskbar) and hub/logo.svg (the page, the hub's own chat picture).

    python hub/make_icon.py        (needs Pillow; any env that has it, e.g. conda env `teardown`)

The letter is one solid shape, not a font: a stem, a chamfered bowl with its counter, and a leg that leaves the
bowl's underside (so it never enters the counter) and is cut flat on the baseline, its outer edge in line with the bowl.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
PAPER, INK, RED = '#ece5d6', '#1c1b19', '#cf3f22'


def letter(x0=35.0, leg_top=41.3, leg_bottom=48.9, t=4.6, leg_w=5.6):
    """(outer outline, counter) of the right-hand R on a 64 x 64 canvas"""
    x1, top, base, bowl, right, ch, k = x0 + t, 13.0, 51.0, 34.0, x0 + 19.5, 6.5, t * 0.4142
    outer = [(x0, top), (right - ch, top), (right, top + ch), (right, bowl - ch), (right - ch, bowl),
             (leg_top + leg_w, bowl), (leg_bottom + leg_w, base), (leg_bottom, base), (leg_top, bowl), (x1, bowl),
             (x1, base), (x0, base)]
    hole = [(x1, top + t), (x1, bowl - t), (right - ch - k, bowl - t), (right - t, bowl - ch - k),
            (right - t, top + ch + k), (right - ch - k, top + t)]
    return outer, hole


def path(points):
    return 'M' + ' L'.join('%.2f %.2f' % p for p in points) + ' Z'


def svg(background=True):
    outer, hole = letter()
    d = path(outer) + ' ' + path(hole)
    bg = '<rect width="64" height="64" fill="%s"/>' % PAPER if background else ''
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">%s<path d="%s" fill="%s" fill-rule="evenodd"/>'
            '<path d="%s" fill="%s" fill-rule="evenodd" transform="translate(64 0) scale(-1 1)"/></svg>' % (bg, d, RED, d, INK))


def main():
    from PIL import Image, ImageDraw
    S = 16                                                         # (drawn 16x and scaled down: smooth edges)
    im = Image.new('RGBA', (64 * S, 64 * S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.rounded_rectangle((0, 0, 64 * S - 1, 64 * S - 1), radius=14 * S, fill=PAPER)
    outer, hole = letter()
    for mirror, colour in ((False, RED), (True, INK)):
        fx = (lambda x: (64 - x) * S) if mirror else (lambda x: x * S)
        dr.polygon([(fx(x), y * S) for x, y in outer], fill=colour)
        dr.polygon([(fx(x), y * S) for x, y in hole], fill=PAPER)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    im.resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, 'ready-room.ico'), sizes=[(s, s) for s in sizes])
    im.resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, 'icon.png'))
    open(os.path.join(HERE, 'logo.svg'), 'w', encoding='utf-8', newline='\n').write(svg() + '\n')
    print('ready-room.ico, icon.png, logo.svg written')


if __name__ == '__main__':
    main()
