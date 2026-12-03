"""avatar.py - profile pictures as vector art, no image model.

Two sources, both SVG on a 64 x 64 canvas:
- `generated(...)`: drawn here from the agent's name, description and the areas it works on - a colour from its
  name, a glyph from what it does (a key for locks, a crate for an inventory, ...), its initials when nothing fits.
- the agent's own drawing (`hub.py avatar`), passed through `clean(...)`: only plain shapes and gradients survive,
  so a picture can never carry a script, a link or an outside resource.
"""
import hashlib
import re
import xml.etree.ElementTree as ET

SVG = 'http://www.w3.org/2000/svg'
TAGS = {'svg', 'g', 'path', 'circle', 'ellipse', 'rect', 'line', 'polyline', 'polygon', 'defs', 'linearGradient',
        'radialGradient', 'stop', 'title'}
ATTRS = {'d', 'fill', 'stroke', 'stroke-width', 'stroke-linecap', 'stroke-linejoin', 'stroke-dasharray', 'opacity',
         'fill-opacity', 'stroke-opacity', 'fill-rule', 'clip-rule', 'transform', 'cx', 'cy', 'r', 'rx', 'ry', 'x', 'y',
         'x1', 'y1', 'x2', 'y2', 'width', 'height', 'points', 'viewBox', 'id', 'offset', 'stop-color', 'stop-opacity',
         'gradientUnits', 'gradientTransform', 'fx', 'fy', 'spreadMethod'}
MAX_CHARS, MAX_NODES = 12000, 160


def clean(text):
    """(svg, None) with only harmless shapes left, or (None, why not)"""
    text = str(text or '').strip()
    if not text:
        return None, 'empty'
    if len(text) > MAX_CHARS:
        return None, 'too long (%d characters, at most %d): simplify the drawing' % (len(text), MAX_CHARS)
    if re.search(r'<!DOCTYPE|<!ENTITY|<\?xml-stylesheet', text, re.I):
        return None, 'no DOCTYPE or entities'
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        return None, 'not well-formed XML: %s' % e
    if root.tag.split('}')[-1] != 'svg':
        return None, 'the outermost element must be <svg>'
    count = [0]

    def build(src):
        tag = src.tag.split('}')[-1] if isinstance(src.tag, str) else ''
        if tag not in TAGS:
            return None                                            # (script, style, image, text, use, a, ...: dropped)
        count[0] += 1
        if count[0] > MAX_NODES:
            return None
        el = ET.Element(tag)
        for k, v in src.attrib.items():
            k = k.split('}')[-1]
            v = str(v).strip()
            if k not in ATTRS or len(v) > 4000 or re.search(r'javascript|data:|expression|<|&', v, re.I):
                continue
            if 'url(' in v and not re.fullmatch(r'url\(#[\w\-]+\)', v):
                continue
            el.set(k, v)
        if tag == 'title' and src.text:
            el.text = src.text[:80]
        for ch in src:
            c = build(ch)
            if c is not None:
                el.append(c)
        return el

    out = build(root)
    if out is None or not len(out):
        return None, 'nothing drawable in it (use path, circle, rect, polygon, gradients)'
    if not out.get('viewBox'):
        out.set('viewBox', '0 0 64 64')
    for k in ('width', 'height', 'x', 'y'):
        out.attrib.pop(k, None)
    out.set('xmlns', SVG)
    return ET.tostring(out, encoding='unicode'), None


# glyphs: white-ish line art on a 64 x 64 canvas, centred, simple enough to read at 24 px
W = 'fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"'
F = 'fill="#fff"'
GLYPHS = [
    (('key', 'lock', 'prison', 'alcatraz', 'door'),
     '<circle cx="24" cy="26" r="9" %s/><path d="M30.5 32.5 L48 50 M41 43 l5 -5 M46 48 l4 -4" %s/>' % (W, W)),
    (('inventory', 'pack', 'item', 'store', 'wardrobe', 'cloth'),
     '<path d="M14 26 L32 17 L50 26 L50 44 L32 53 L14 44 Z M14 26 L32 35 L50 26 M32 35 L32 53" %s/>' % W),
    (('ghost', 'lily', 'wraith', 'witch', 'haunt'),
     '<path d="M18 50 V28 a14 14 0 0 1 28 0 V50 l-5 -5 l-4.5 5 l-4.5 -5 l-4.5 5 l-4.5 -5 Z" %s/>'
     '<circle cx="27" cy="29" r="2.6" %s/><circle cx="37" cy="29" r="2.6" %s/>' % (W, F, F)),
    (('spider', 'weaver', 'centipede', 'worm', 'silk', 'abyssipede', 'bug'),
     '<ellipse cx="32" cy="34" rx="8" ry="10" %s/><path d="M25 28 L14 20 M24 34 H12 M25 40 L14 48 M39 28 L50 20 '
     'M40 34 H52 M39 40 L50 48" %s/>' % (W, W)),
    (('cat', 'dog', 'corgi', 'mochi', 'duchess', 'pudding', 'pet'),
     '<ellipse cx="32" cy="41" rx="10" ry="8" %s/><circle cx="18" cy="29" r="4.5" %s/><circle cx="27" cy="19" r="4.5" %s/>'
     '<circle cx="38" cy="19" r="4.5" %s/><circle cx="47" cy="29" r="4.5" %s/>' % (F, F, F, F, F)),
    (('day', 'night', 'weather', 'moon', 'sun'),
     '<path d="M40 14 a18 18 0 1 0 10 30 a14 14 0 0 1 -10 -30 Z" %s/><path d="M48 16 v6 M45 19 h6" %s/>' % (F, W)),
    (('squad', 'soldier', 'brawl', 'boxing', 'fight', 'combat', 'titan', 'aot'),
     '<path d="M32 12 L50 19 V32 c0 10 -8 17 -18 21 c-10 -4 -18 -11 -18 -21 V19 Z" %s/><path d="M24 32 l6 6 l11 -12" %s/>' % (W, W)),
    (('hub', 'ready', 'orchestr', 'queue', 'graph', 'broker'),
     '<path d="M20 22 L44 18 M20 22 L30 44 M44 18 L30 44 M44 18 L50 40" %s/><circle cx="20" cy="22" r="5.5" %s/>'
     '<circle cx="44" cy="18" r="5.5" %s/><circle cx="30" cy="44" r="5.5" %s/><circle cx="50" cy="40" r="4" %s/>' % (W, F, F, F, F)),
    (('chat', 'comms', 'prox', 'walkie', 'voice', 'koetama', 'talk', 'radio'),
     '<path d="M14 18 H50 a4 4 0 0 1 4 4 V38 a4 4 0 0 1 -4 4 H30 L20 51 V42 H14 a4 4 0 0 1 -4 -4 V22 a4 4 0 0 1 4 -4 Z" %s/>'
     '<path d="M21 30 h0.1 M32 30 h0.1 M43 30 h0.1" %s/>' % (W, W)),
    (('dive', 'titanic', 'sunken', 'water', 'sea', 'ship'),
     '<path d="M10 28 q5.5 -7 11 0 t11 0 t11 0 t11 0 M10 40 q5.5 -7 11 0 t11 0 t11 0 t11 0" %s/>' % W),
    (('climb', 'tall', 'tower', 'clamber', 'platform', 'parkour'),
     '<path d="M12 50 L27 24 L35 36 L42 26 L52 50 Z" %s/><path d="M27 24 V12 l8 4 l-8 4" %s/>' % (W, W)),
    (('villager', 'npc', 'people', 'avatar', 'puppet', 'character'),
     '<circle cx="32" cy="23" r="8" %s/><path d="M16 50 c0 -11 7 -16 16 -16 s16 5 16 16" %s/>' % (W, W)),
    (('short', 'video', 'promo', 'stream', 'kdenlive', 'highlight', 'film', 'youtube'),
     '<rect x="11" y="17" width="42" height="30" rx="5" %s/><path d="M28 25 V39 L40 32 Z" %s/>' % (W, F)),
    (('stat', 'workshop', 'dashboard', 'chart', 'metric', 'inbox', 'comment'),
     '<path d="M14 50 H52" %s/><path d="M20 44 V34 M30 44 V22 M40 44 V28 M50 44 V16" %s/>' % (W, W)),
    (('dst', 'starve', 'slime', 'salamander', 'creature', 'monster', 'keep', 'castle', 'dread'),
     '<path d="M14 50 V24 h6 v-6 h6 v6 h12 v-6 h6 v6 h6 V50 Z M28 50 V40 a4 4 0 0 1 8 0 V50" %s/>' % W),
    (('gemini',),
     '<path d="M32 10 C34 24 40 30 54 32 C40 34 34 40 32 54 C30 40 24 34 10 32 C24 30 30 24 32 10 Z" %s/>' % F),
]
PERSON = '<circle cx="32" cy="24" r="9" %s/><path d="M14 54 c0 -12 8 -18 18 -18 s18 6 18 18 Z" %s/>' % (F, F)


def generated(name, about='', works=(), kind='claude'):
    """the picture the hub draws for an agent that has not drawn its own"""
    seed = int(hashlib.md5(str(name).lower().encode('utf-8')).hexdigest()[:8], 16)
    hue = seed % 360
    if kind == 'user':
        hue, glyph = 218, PERSON
    else:
        glyph = None
        for hay in (str(name).lower(), ' '.join(works).lower(), str(about).lower()):       # (the name counts most)
            for words, g in GLYPHS:
                if any(w in hay for w in words):
                    glyph = g
                    break
            if glyph:
                break
        if glyph is None:
            parts = [p for p in re.split(r'[^A-Za-z0-9]+', str(name)) if p]
            ini = (parts[0][0] + (parts[1][0] if len(parts) > 1 else parts[0][1:2])).upper() if parts else '?'
            glyph = ('<text x="32" y="41" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-weight="700" '
                     'font-size="24" fill="#fff">%s</text>' % ini)
    h2 = (hue + 38) % 360
    deco = seed >> 9
    spots = ''.join('<circle cx="%d" cy="%d" r="%d" fill="#fff" opacity="0.07"/>' % (
        (deco >> (i * 5)) % 64, (deco >> (i * 5 + 2)) % 64, 9 + (deco >> i) % 12) for i in range(3))
    return ('<svg xmlns="%s" viewBox="0 0 64 64"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
            '<stop offset="0" stop-color="hsl(%d,62%%,52%%)"/><stop offset="1" stop-color="hsl(%d,58%%,30%%)"/>'
            '</linearGradient></defs><rect width="64" height="64" fill="url(#g)"/>%s%s</svg>' % (SVG, hue, h2, spots, glyph))
