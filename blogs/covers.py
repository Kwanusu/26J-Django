"""Generated cover art for articles that have no uploaded photo.

The picture is a pure function of the article's title, so the same story always gets the same cover,
nothing is stored, and the Django site and the React app can both show it (it is served as an SVG).
The palettes are the site's warm browns, oranges and creams.
"""
import hashlib

# background, big shape, accent shape, highlight
PALETTES = [
    ('#3b1a05', '#c2510b', '#f2b27a', '#f7e3c8'),   # ember
    ('#f1e4cc', '#d9822b', '#8a3d09', '#3b1a05'),   # sand
    ('#8a3d09', '#f59a4f', '#fbd9b0', '#2a1304'),   # clay
    ('#1c1b18', '#dd6a12', '#f7f3ea', '#7a4a22'),   # ink
    ('#e9c9a0', '#c2510b', '#fff3e0', '#5c290a'),   # dune
    ('#5c290a', '#e58a3a', '#f8d7a8', '#1c0d03'),   # umber
]
WIDTH, HEIGHT = 800, 450


def _numbers(seed):
    """A stable stream of numbers in 0..1 from the seed text."""
    digest = hashlib.sha256(seed.encode('utf-8')).digest()
    return [b / 255 for b in digest]


def _sun(p, n):
    cx, cy, r = 180 + n[3] * 440, 120 + n[4] * 200, 120 + n[5] * 90
    bands = ''.join(
        f'<rect x="0" y="{HEIGHT - 20 - i * 34}" width="{WIDTH}" height="{10 + (i % 3) * 4}" fill="{p[2]}" opacity="{0.18 + i * 0.06:.2f}"/>'
        for i in range(5)
    )
    return (f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{r * 1.5:.0f}" fill="{p[1]}" opacity=".35"/>'
            f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="{r:.0f}" fill="{p[1]}"/>'
            f'<circle cx="{cx + r * .35:.0f}" cy="{cy - r * .25:.0f}" r="{r * .45:.0f}" fill="{p[3]}" opacity=".85"/>{bands}')


def _arches(p, n):
    ox, oy = n[3] * 260, HEIGHT + 40 - n[4] * 80
    rings = ''.join(
        f'<circle cx="{ox:.0f}" cy="{oy:.0f}" r="{70 + i * 62}" fill="none" stroke="{p[(i % 3) + 1]}" stroke-width="{26 - i * 2}" opacity="{0.95 - i * 0.09:.2f}"/>'
        for i in range(7)
    )
    return rings + f'<circle cx="{WIDTH - 90 - n[5] * 80:.0f}" cy="{70 + n[6] * 40:.0f}" r="26" fill="{p[3]}"/>'


def _grid(p, n):
    dots = ''.join(
        f'<circle cx="{44 + x * 40}" cy="{40 + y * 40}" r="{3 + ((x * 7 + y * 3 + int(n[3] * 9)) % 3)}" fill="{p[3]}" opacity=".35"/>'
        for x in range(19) for y in range(11)
    )
    sx, sy = 120 + n[4] * 280, 60 + n[5] * 100
    return (dots + f'<rect x="{sx:.0f}" y="{sy:.0f}" width="260" height="240" rx="44" fill="{p[1]}" transform="rotate({(n[6] - .5) * 24:.0f} {sx + 130:.0f} {sy + 120:.0f})"/>'
            f'<rect x="{sx + 70:.0f}" y="{sy + 60:.0f}" width="260" height="240" rx="44" fill="{p[2]}" opacity=".8" transform="rotate({(n[7] - .5) * 24:.0f} {sx + 200:.0f} {sy + 180:.0f})"/>')


def _waves(p, n):
    layers = []
    for i in range(5):
        base = 150 + i * 62
        amp = 22 + n[3 + i] * 34
        layers.append(
            f'<path d="M0 {base} C 160 {base - amp:.0f}, 320 {base + amp:.0f}, 480 {base} S 720 {base - amp:.0f}, {WIDTH} {base - 10} V {HEIGHT} H0 Z" '
            f'fill="{p[(i % 3) + 1]}" opacity="{0.55 + i * 0.1:.2f}"/>'
        )
    return ''.join(layers) + f'<circle cx="{120 + n[9] * 520:.0f}" cy="86" r="38" fill="{p[3]}" opacity=".9"/>'


COMPOSITIONS = [_sun, _arches, _grid, _waves]


def cover_svg(seed):
    """SVG text (800x450) for this seed, usually the article title."""
    n = _numbers(seed or 'untitled')
    palette = PALETTES[int(n[0] * len(PALETTES)) % len(PALETTES)]
    shapes = COMPOSITIONS[int(n[1] * len(COMPOSITIONS)) % len(COMPOSITIONS)](palette, n)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" preserveAspectRatio="xMidYMid slice">'
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{palette[0]}"/>{shapes}</svg>'
    )
