"""HyperCard 2's palettes: the Palette command (an XCMD built into
HyperCard) shows a PICT in a floating window and sends a message for each
of its buttons, as a PLTE resource of the same name describes them.

Read from HyperCard 2.2's own Palette XCMD and checked in HyperCard 2.2.

The PLTE resource (big-endian):

    0   word   version, 0 (any other value: the palette isn't shown)
    2   word   window definition: 2054 windoid with its title, 2052 without
    4   word   the hilited button: 0 none, -1 the buttons don't stay hilited
    6   word   0 inverts the hilited button, anything else frames it
    8   word   ID of the PICT (else the PICT with the palette's name)
    10  point  where the picture's top left is in the buttons' coordinates
    14  8 bytes
    22  word   number of buttons
    24  the buttons: rect (top, left, bottom, right), word, the message as
        a Pascal string, padded to an even length

A button is its rectangle less the buttons after it, which lie over it."""

import struct

from .pngwrite import png_bytes


class Plte:
    def __init__(self, procid, hilited, frame, pict_id, origin, buttons):
        self.procid = procid
        self.hilited = hilited
        self.frame = frame
        self.pict_id = pict_id
        self.origin = origin            # (v, h)
        self.buttons = buttons          # [(top, left, bottom, right, message)]


def parse(data):
    """The PLTE's contents, or None when HyperCard wouldn't show it."""
    if len(data) < 24 or struct.unpack_from(">h", data, 0)[0] != 0:
        return None
    procid, hilited, frame, pict_id, v, h = struct.unpack_from(">Hhhhhh", data, 2)
    n = struct.unpack_from(">H", data, 22)[0]
    buttons = []
    o = 24
    for _ in range(n):
        if o + 11 > len(data):
            break
        t, l, b, r = struct.unpack_from(">hhhh", data, o)
        size = data[o + 10]
        msg = data[o + 11:o + 11 + size].decode("mac_roman", "replace")
        buttons.append((t, l, b, r, msg))
        o += 10 + ((size + 2) & ~1)
    return Plte(procid, hilited, frame, pict_id, (v, h), buttons)


def hit(plte, x, y):
    """The button (from 1) at x, y of the window, 0 for none: the last one
    whose rectangle holds the point."""
    v0, h0 = plte.origin
    px, py = x + h0, y + v0
    k = 0
    for i, (t, l, b, r, _m) in enumerate(plte.buttons, 1):
        if l <= px < r and t <= py < b:
            k = i
    return k


def _mask(plte, k, w, h):
    """The pixels of button k in a w x h window."""
    m = bytearray(w * h)
    if not 0 < k <= len(plte.buttons):
        return m
    v0, h0 = plte.origin

    def fill(rect, val):
        t, l, b, r = rect[:4]
        t, b = max(0, t - v0), min(h, b - v0)
        l, r = max(0, l - h0), min(w, r - h0)
        if r <= l:
            return
        for y in range(t, b):
            m[y * w + l:y * w + r] = bytes([val]) * (r - l)
    fill(plte.buttons[k - 1], 1)
    for rect in plte.buttons[k:]:
        fill(rect, 0)
    return m


def _frame(m, w, h):
    """The edge of a region one pixel wide, as FrameRgn draws it."""
    out = bytearray(w * h)
    for y in range(h):
        row = y * w
        for x in range(w):
            if m[row + x] and not (0 < x < w - 1 and 0 < y < h - 1 and m[row + x - 1] and
                                   m[row + x + 1] and m[row - w + x] and m[row + w + x]):
                out[row + x] = 1
    return out


def render(plte, w, h, px, hilites):
    """A PNG of the picture (RGBA pixels px, w x h) with the buttons in
    hilites inverted or framed; a button there twice is back to normal."""
    flip = bytearray(w * h)
    for k in hilites:
        m = _mask(plte, k, w, h)
        if plte.frame:
            m = _frame(m, w, h)
        for i, v in enumerate(m):
            if v:
                flip[i] ^= 1
    out = bytearray(px)
    for i, v in enumerate(flip):
        if v:
            j = i * 4
            out[j] = 255 - out[j]
            out[j + 1] = 255 - out[j + 1]
            out[j + 2] = 255 - out[j + 2]
    rows = [bytes(out[y * w * 4:(y + 1) * w * 4]) for y in range(h)]
    return png_bytes(w, h, rows, 6)
