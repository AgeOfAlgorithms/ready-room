#!/usr/bin/env python
"""make_icon.py - Ready Room's mark: two birds on one perch with a chat bubble between them, in Pine & Ochre (the user's
pick, 2026-12-03; drawn by the hub-naming session, roostry-logos/dual-perch-palettes/c2-pine-ochre-*.svg). Writes

    hub/logo.svg              the mark on a parchment tile (the hub's own picture in chat)
    hub/icon.png              the same, 256 px (the README)
    hub/ready-room-perch.ico  16 to 256 px (the window, the shortcut, the taskbar; a new file name makes Windows drop
                              the picture it cached for the old one)

    python hub/make_icon.py        (needs Pillow - conda env `teardown` has it - and Microsoft Edge, which draws the
                                    SVG into a PNG)

The page draws the same shapes itself (ui.html, .brand), in the light or the dark colours of the theme.
"""
import os
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ICO = 'ready-room-perch.ico'
LIGHT = {'ink': '#182420', 'cut': '#F5F2EB', 'a': '#1F5C4A', 'a2': '#164235', 'b': '#D48B22', 'b2': '#A86B14'}
DARK = {'ink': '#E7E2D6', 'cut': '#141A18', 'a': '#388E72', 'a2': '#64B89B', 'b': '#E3A038', 'b2': '#F2BF66'}
TILE = '#F5F2EB'

# (the shapes on a 128 x 128 canvas: bubble, left bird facing right, right bird facing left, perch)
SHAPES = [
    ('ink', '<rect x="42" y="14" width="44" height="24" rx="12"/>'),
    ('ink', '<polygon points="56,36 64,45 72,36"/>'),
    ('cut', '<circle cx="54" cy="26" r="3.4"/><circle cx="64" cy="26" r="3.4"/><circle cx="74" cy="26" r="3.4"/>'),
    ('a2', '<polygon points="48,57 59,61.5 48,66"/>'),
    ('a', '<path d="M38 48C47 48 53 54 53 63C53 80 42 93 26 93C23 93 20 92 17 91L8 100L6 97L19 78C22 65 28 48 38 48Z"/>'),
    ('cut', '<path d="M14 63C24 62 34 63 39 66C44 69 44 77 37 80L30 84L30 79C22 77 16 70 14 63Z"/>'),
    ('b2', '<polygon points="80,57 69,61.5 80,66"/>'),
    ('b', '<path d="M90 48C81 48 75 54 75 63C75 80 86 93 102 93C105 93 108 92 111 91L120 100L122 97L109 78C106 65 100 48 90 48Z"/>'),
    ('cut', '<path d="M114 63C104 62 94 63 89 66C84 69 84 77 91 80L98 84L98 79C106 77 112 70 114 63Z"/>'),
    ('ink', '<rect x="16" y="100" width="96" height="9" rx="4.5"/>'),
]


def mark(colors=None, classes=False):
    """the shapes as SVG groups: filled with the colours, or with class names (lg-ink, lg-a ...) for the page's CSS"""
    out = []
    for key, el in SHAPES:
        out.append('<g class="lg-%s">%s</g>' % (key, el) if classes else '<g fill="%s">%s</g>' % (colors[key], el))
    return ''.join(out)


def tile_svg():
    """the mark on a rounded parchment square (the mark keeps a margin, so it reads at 16 px)"""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><rect width="128" height="128" rx="26" '
            'fill="%s"/><g transform="translate(10 8) scale(0.84375)">%s</g></svg>' % (TILE, mark(LIGHT)))


def render(svg, size, out):
    """the SVG drawn by Edge into a PNG with a transparent background"""
    edge = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
    with tempfile.TemporaryDirectory() as d:
        page = os.path.join(d, 'm.html')
        open(page, 'w', encoding='utf-8').write('<html><body style="margin:0">%s</body></html>' % svg.replace(
            '<svg ', '<svg width="%d" height="%d" ' % (size, size), 1))
        subprocess.run([edge, '--headless=new', '--disable-gpu', '--hide-scrollbars', '--default-background-color=00000000',
                        '--window-size=%d,%d' % (size, size), '--user-data-dir=' + os.path.join(d, 'p'),
                        '--screenshot=' + out, 'file:///' + page.replace(os.sep, '/')], capture_output=True, timeout=60)


def main():
    from PIL import Image
    svg = tile_svg()
    open(os.path.join(HERE, 'logo.svg'), 'w', encoding='utf-8', newline='\n').write(svg + '\n')
    with tempfile.TemporaryDirectory() as d:
        png = os.path.join(d, 'big.png')
        render(svg, 512, png)
        im = Image.open(png).convert('RGBA')
    im.resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, 'icon.png'))
    im.resize((256, 256), Image.LANCZOS).save(os.path.join(HERE, ICO), sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    print('logo.svg, icon.png, %s written' % ICO)


if __name__ == '__main__':
    main()
