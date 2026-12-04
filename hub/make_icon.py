#!/usr/bin/env python
"""make_icon.py - Roostry's icon files, from the mark in hub/brand/ (two birds on one perch with a chat bubble between
them, Pine & Ochre: the user's pick, 2026-12-03; drawn by the hub-naming session, final files from
roostry-logos/final-c2-pine-ochre/). Writes

    hub/logo.svg       the mark on a parchment tile (the hub's own picture in chat)
    hub/icon.png       the same, 256 px
    hub/roostry.ico    16 to 256 px (the window, the shortcut, the taskbar): the 16-24 px sizes from the tile tuned for
                       16 px (fuller birds, one bar in the bubble), the rest from the full tile
    and prints the page's own copy of the mark (ui.html, .brand: class names instead of colours, so it takes the
    theme's light or dark colours) with --page

    python hub/make_icon.py [--page]   (needs Pillow - conda env `teardown` has it - and Microsoft Edge, which draws the
                                        SVGs into PNGs)
The README shows docs/roostry-lockup-light.svg / -dark.svg (the mark with the name; its letters are shapes).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BRAND = os.path.join(HERE, 'brand')
ICO = 'roostry.ico'
CLASSES = {'#182420': 'lg-ink', '#164235': 'lg-a2', '#1F5C4A': 'lg-a', '#A86B14': 'lg-b2', '#D48B22': 'lg-b'}


def page_mark():
    """the light mark with its colours swapped for class names (ui.html colours them per theme)"""
    svg = open(os.path.join(BRAND, 'roostry-mark-light.svg'), encoding='utf-8').read()
    body = re.sub(r'\s*\n\s*', '', svg.split('>', 1)[1].rsplit('</svg>', 1)[0])
    body = re.sub(r'fill="(#[0-9A-Fa-f]{6})"', lambda m: 'class="%s"' % CLASSES[m.group(1).upper()], body)
    return '<svg viewBox="2 10 124 102" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">%s</svg>' % body


def render(svg_file, size, out):
    """an SVG drawn by Edge into a PNG with a transparent background"""
    edge = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
    svg = open(svg_file, encoding='utf-8').read().replace('<svg ', '<svg width="%d" height="%d" ' % (size, size), 1)
    with tempfile.TemporaryDirectory() as d:
        page = os.path.join(d, 'm.html')
        open(page, 'w', encoding='utf-8').write('<html><body style="margin:0">%s</body></html>' % svg)
        subprocess.run([edge, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--default-background-color=00000000',
                        '--window-size=%d,%d' % (size, size), '--user-data-dir=' + os.path.join(d, 'p'),
                        '--screenshot=' + out, 'file:///' + page.replace(os.sep, '/')], capture_output=True, timeout=60)


def main():
    if '--page' in sys.argv:
        print(page_mark())
        return
    from PIL import Image
    tile, small = os.path.join(BRAND, 'roostry-icon-tile-light.svg'), os.path.join(BRAND, 'roostry-icon-16px-tile-light.svg')
    shutil.copyfile(tile, os.path.join(HERE, 'logo.svg'))
    with tempfile.TemporaryDirectory() as d:
        render(tile, 512, os.path.join(d, 'big.png'))
        render(small, 128, os.path.join(d, 'small.png'))
        big = Image.open(os.path.join(d, 'big.png')).convert('RGBA')
        tiny = Image.open(os.path.join(d, 'small.png')).convert('RGBA')
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, 'icon.png'))
    frames = [(tiny if s <= 24 else big).resize((s, s), Image.LANCZOS) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
    frames[-1].save(os.path.join(HERE, ICO), format='ICO', sizes=[f.size for f in frames], append_images=frames[:-1])
    for name in ('roostry-lockup-light.svg', 'roostry-lockup-dark.svg'):
        shutil.copyfile(os.path.join(BRAND, name), os.path.join(os.path.dirname(HERE), 'docs', name))
    print('logo.svg, icon.png, %s, docs/roostry-lockup-*.svg written' % ICO)


if __name__ == '__main__':
    main()
