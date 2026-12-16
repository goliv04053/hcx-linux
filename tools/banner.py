"""Draw the README banner, docs/banner.svg, in HCX's own look: a black-and-white
HyperCard card window (striped title bar, square shadow, round-rect buttons) on
the dotted gray desktop pattern of the classic Mac, with the app icon and name.

    python3 tools/banner.py

docs/banner.png is that SVG rendered at 1280 × 360 (2× for sharp screens is fine
too). Any SVG renderer that knows the Cantarell or Inter font works; for example,
with Playwright: page.goto("file://.../docs/banner.svg") and
page.screenshot(omit_background=True).
"""
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
icon = open(os.path.join(ROOT, "packaging/io.github.pgostation.HCX.svg")).read()
inner = re.search(r"<svg[^>]*>(.*)</svg>", icon, re.S).group(1)

W, H = 1280, 360
INK = "#1c1c1c"                 # the icon's black
FONT = "Cantarell, Inter, sans-serif"

# the window
wx, wy, ww, wh = 170, 34, 940, 286
tb = 34                         # title bar height
stripes = "".join('<rect x="%d" y="%d" width="%d" height="2" fill="%s"/>'
                  % (wx + 8, wy + 8 + 4 * i, ww - 16, INK) for i in range(5))
title_w = 120
title = ('<rect x="%d" y="%d" width="%d" height="%d" fill="#fff"/>'
         '<text x="%d" y="%d" text-anchor="middle" font-family="%s" font-weight="700" '
         'font-size="21" fill="%s">HCX</text>'
         % (wx + (ww - title_w) // 2, wy + 3, title_w, tb - 6, wx + ww // 2, wy + 24, FONT, INK))
close_box = ('<rect x="%d" y="%d" width="32" height="28" fill="#fff"/>'
             '<rect x="%d" y="%d" width="20" height="20" fill="#fff" stroke="%s" stroke-width="2"/>'
             % (wx + 16, wy + 3, wx + 22, wy + 7, INK))


def button(x, y, w, h, label, default=False):
    """A HyperCard round-rect button with its 1-bit shadow."""
    out = ('<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="%s"/>'
           % (x + 3, y + 3, w, h, h // 2, INK))
    out += ('<rect x="%d" y="%d" width="%d" height="%d" rx="%d" fill="%s" stroke="%s" stroke-width="3"/>'
            % (x, y, w, h, h // 2, INK if default else "#fff", INK))
    out += label % ("#fff" if default else INK)
    return out


def arrow(cx, cy, d):
    # a filled triangle pointing left (d=-1) or right (d=1)
    return ('<path d="M%d %d l%d -13 v26 z" fill="%%s"/>' % (cx + 9 * d, cy, -18 * d))


bx, by = wx + ww - 250, wy + wh - 66
buttons = (button(bx, by, 100, 40, arrow(bx + 50, by + 20, -1))
           + button(bx + 124, by, 100, 40, arrow(bx + 174, by + 20, 1), default=True))

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <!-- README banner, drawn by tools/banner.py: HCX's icon and name on a HyperCard card
       window, in black and white like HyperCard itself. -->
  <defs>
    <pattern id="desk" width="4" height="4" patternUnits="userSpaceOnUse">
      <rect width="4" height="4" fill="#fff"/>
      <rect width="2" height="2" fill="{INK}"/>
      <rect x="2" y="2" width="2" height="2" fill="{INK}"/>
    </pattern>
    <clipPath id="round"><rect width="{W}" height="{H}" rx="28"/></clipPath>
  </defs>
  <g clip-path="url(#round)">
    <rect width="{W}" height="{H}" fill="url(#desk)"/>
    <rect x="{wx + 8}" y="{wy + 8}" width="{ww}" height="{wh}" fill="{INK}"/>
    <rect x="{wx}" y="{wy}" width="{ww}" height="{wh}" fill="#fff" stroke="{INK}" stroke-width="3"/>
    {stripes}{title}{close_box}
    <rect x="{wx}" y="{wy + tb}" width="{ww}" height="3" fill="{INK}"/>
    <svg x="{wx + 40}" y="{wy + 46}" width="200" height="200" viewBox="0 0 128 128" overflow="visible">{inner}</svg>
    <text x="{wx + 290}" y="{wy + 190}" font-family="{FONT}" font-weight="800" font-size="150"
          letter-spacing="-2" fill="{INK}">HCX</text>
    <path d="M{wx + 296} {wy + 222}h330" stroke="{INK}" stroke-width="3" stroke-dasharray="4 4"/>
    {buttons}
  </g>
</svg>
'''
out = os.path.join(ROOT, "docs/banner.svg")
open(out, "w").write(svg)
print("wrote", out)
