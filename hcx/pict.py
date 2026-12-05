"""A QuickDraw picture (PICT version 1 and 2) player.

It draws what HyperCard's pictures, palettes and picture windows use, the
way QuickDraw does (Inside Macintosh I, "QuickDraw"):

* rectangles, rounded rectangles, ovals, arcs, polygons and regions, each
  framed, painted, erased, inverted or filled, with the "same shape"
  opcodes;
* lines with the pen's size;
* the pen, fill and background patterns (8x8 bits, also the 1-bit side of
  a color pattern) and the transfer modes (copy, or, xor, bic and their
  "not" forms);
* text (font, size, face, mode, DHText/DVText), drawn with the user's Mac
  font when HCX has it (see macfonts), else a similar Linux font;
* the clip region and SetOrigin;
* bitmaps and pixmaps (BitsRect/PackBitsRect/DirectBits, with mask
  regions and scaling) in their transfer modes;
* foreground and background colors.

Picture comments are skipped, as QuickDraw's own comment procedure does.
decode() returns (width, height, RGBA bytes); to_png() a PNG."""

import math
import struct

from .pngwrite import png_bytes

WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
_ONES = b"\xff" * 8
_ZEROS = b"\x00" * 8

# FgColor/BkColor: the old QuickDraw color constants
_OLD_COLORS = {33: BLACK, 30: WHITE, 205: (221, 8, 6), 341: (0, 128, 17), 409: (0, 0, 212),
               273: (2, 171, 234), 137: (242, 8, 132), 69: (252, 243, 5)}


# -- spans: a shape is {y: [(x0, x1), ...]} with x1 exclusive ---------------------------------------

def _merge(segs):
    segs = sorted(s for s in segs if s[1] > s[0])
    out = []
    for a, b in segs:
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out


def _union(a, b):
    out = dict(a)
    for y, segs in b.items():
        out[y] = _merge(out.get(y, []) + segs)
    return out


def _subtract(a, b):
    out = {}
    for y, segs in a.items():
        cut = b.get(y)
        if not cut:
            out[y] = segs
            continue
        res = []
        for x0, x1 in segs:
            cur = x0
            for c0, c1 in cut:
                if c1 <= cur or c0 >= x1:
                    continue
                if c0 > cur:
                    res.append((cur, c0))
                cur = max(cur, c1)
            if cur < x1:
                res.append((cur, x1))
        if res:
            out[y] = res
    return out


def _intersect(a, b):
    out = {}
    for y, segs in a.items():
        other = b.get(y)
        if not other:
            continue
        res = []
        for x0, x1 in segs:
            for c0, c1 in other:
                lo, hi = max(x0, c0), min(x1, c1)
                if lo < hi:
                    res.append((lo, hi))
        if res:
            out[y] = res
    return out


def _rect_spans(t, l, b, r):
    if b <= t or r <= l:
        return {}
    return {y: [(l, r)] for y in range(t, b)}


def _oval_spans(t, l, b, r):
    if b <= t or r <= l:
        return {}
    cy, cx = (t + b) / 2.0, (l + r) / 2.0
    ry, rx = (b - t) / 2.0, (r - l) / 2.0
    out = {}
    for y in range(t, b):
        yy = (y + 0.5 - cy) / ry
        if abs(yy) > 1:
            continue
        dx = rx * math.sqrt(max(0.0, 1 - yy * yy))
        x0, x1 = int(round(cx - dx)), int(round(cx + dx))
        if x1 > x0:
            out[y] = [(x0, x1)]
    return out


def _rrect_spans(t, l, b, r, ow, oh):
    if b <= t or r <= l:
        return {}
    ow, oh = min(max(ow, 0), r - l), min(max(oh, 0), b - t)
    if ow < 2 or oh < 2:
        return _rect_spans(t, l, b, r)
    rx, ry = ow / 2.0, oh / 2.0
    out = {}
    for y in range(t, b):
        if y < t + ry:
            yy = (t + ry - (y + 0.5)) / ry
        elif y >= b - ry:
            yy = (y + 0.5 - (b - ry)) / ry
        else:
            out[y] = [(l, r)]
            continue
        if abs(yy) > 1:
            continue
        inset = int(round(rx - rx * math.sqrt(max(0.0, 1 - yy * yy))))
        if r - inset > l + inset:
            out[y] = [(l + inset, r - inset)]
    return out


def _arc_angle(x, y, cx, cy, w, h):
    """QuickDraw's angle of a point: 0 at the top, clockwise, with 45 degrees
    through the corner of the rectangle."""
    a = math.degrees(math.atan2((x - cx) / max(w, 1e-9), -(y - cy) / max(h, 1e-9)))
    return a % 360


def _arc_spans(t, l, b, r, start, arc):
    oval = _oval_spans(t, l, b, r)
    if arc == 0:
        return {}
    if abs(arc) >= 360:
        return oval
    if arc < 0:
        start, arc = start + arc, -arc
    start %= 360
    cx, cy, w, h = (l + r) / 2.0, (t + b) / 2.0, float(r - l), float(b - t)
    out = {}
    for y, segs in oval.items():
        res = []
        for x0, x1 in segs:
            run = None
            for x in range(x0, x1):
                inside = (_arc_angle(x + 0.5, y + 0.5, cx, cy, w, h) - start) % 360 <= arc
                if inside and run is None:
                    run = x
                elif not inside and run is not None:
                    res.append((run, x))
                    run = None
            if run is not None:
                res.append((run, x1))
        if res:
            out[y] = res
    return out


def _poly_spans(points):
    """The inside of a polygon, by the even-odd rule at the pixel centres."""
    if len(points) < 3:
        return {}
    ys = [p[1] for p in points]
    out = {}
    edges = list(zip(points, points[1:] + points[:1]))
    for y in range(min(ys), max(ys)):
        yc = y + 0.5
        xs = []
        for (x0, y0), (x1, y1) in edges:
            if (y0 <= yc < y1) or (y1 <= yc < y0):
                xs.append(x0 + (yc - y0) * (x1 - x0) / float(y1 - y0))
        xs.sort()
        segs = [(int(math.ceil(xs[k] - 0.5)), int(math.ceil(xs[k + 1] - 0.5))) for k in range(0, len(xs) - 1, 2)]
        segs = _merge(segs)
        if segs:
            out[y] = segs
    return out


def _region_spans(data, o):
    """A Region record at data[o:]: (spans, bounding box, size)."""
    size = struct.unpack_from(">H", data, o)[0]
    t, l, b, r = struct.unpack_from(">hhhh", data, o + 2)
    if size <= 10:
        return _rect_spans(t, l, b, r), (t, l, b, r), size
    out = {}
    p = o + 10
    end = o + size
    cur = []
    last_y = None
    while p + 2 <= end:
        y = struct.unpack_from(">h", data, p)[0]
        p += 2
        if y == 0x7FFF:
            break
        if last_y is not None and cur:
            segs = [(cur[k], cur[k + 1]) for k in range(0, len(cur) - 1, 2)]
            for yy in range(last_y, y):
                out[yy] = list(segs)
        while p + 2 <= end:
            x = struct.unpack_from(">h", data, p)[0]
            p += 2
            if x == 0x7FFF:
                break
            if x in cur:
                cur.remove(x)
            else:
                cur.append(x)
        cur.sort()
        last_y = y
    return out, (t, l, b, r), size


def _offset(spans, dx, dy):
    if not dx and not dy:
        return spans
    return {y + dy: [(a + dx, b + dx) for a, b in segs] for y, segs in spans.items()}


def _erode(spans, pw, ph):
    """The pixels of a shape whose pen rectangle (pw x ph, down and right) lies
    inside it; the shape minus this is its frame."""
    if pw <= 0 or ph <= 0:
        return spans
    out = {}
    for y, segs in spans.items():
        res = segs
        for k in range(1, ph):
            res = _intersect({0: res}, {0: spans.get(y + k, [])}).get(0, [])
            if not res:
                break
        res = [(a, b - (pw - 1)) for a, b in res if b - (pw - 1) > a]
        if res:
            out[y] = res
    # a pixel is inside when its pen rect is: grow back by the pen to get the inner shape
    inner = {}
    for y, segs in out.items():
        for k in range(ph):
            inner.setdefault(y + k, []).extend((a, b + pw - 1) for a, b in segs)
    return {y: _merge(s) for y, s in inner.items()}


def _line_spans(x0, y0, x1, y1, pw, ph):
    """The pen (pw x ph, hanging down and to the right) moved from one point to the other."""
    pts = {}
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    x, y = x0, y0
    for _ in range(100000):
        pts.setdefault(y, []).append((x, x + pw))
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy
    out = {}
    for y, segs in pts.items():
        for k in range(ph):
            out.setdefault(y + k, []).extend(segs)
    return {y: _merge(s) for y, s in out.items()}


# -- the canvas ---------------------------------------------------------------------------------------

class _Canvas:
    def __init__(self, top, left, bottom, right):
        self.t, self.l = top, left
        self.w = max(1, right - left)
        self.h = max(1, bottom - top)
        self.px = bytearray(b"\xff" * (self.w * self.h * 4))
        self.fg = BLACK
        self.bk = WHITE
        self.clip = None            # spans, or None for no clipping beyond the frame

    def _segments(self, spans):
        t, l, w, h = self.t, self.l, self.w, self.h
        if self.clip is not None:
            spans = _intersect(spans, self.clip)
        for y, segs in spans.items():
            ty = y - t
            if not 0 <= ty < h:
                continue
            for x0, x1 in segs:
                a, b = max(x0 - l, 0), min(x1 - l, w)
                if a < b:
                    yield y, ty, x0, a, b

    def paint(self, spans, pat, mode, fg=None, bk=None):
        """Draw a shape with an 8x8 pattern in a pattern transfer mode."""
        fg = self.fg if fg is None else fg
        bk = self.bk if bk is None else bk
        m = mode & 7 if mode < 32 else (1 if mode == 36 else 0)
        px = self.px
        fgb, bkb = bytes((fg[0], fg[1], fg[2], 255)), bytes((bk[0], bk[1], bk[2], 255))
        for y, ty, x0, a, b in self._segments(spans):
            row = pat[y & 7]
            base = ty * self.w * 4
            for tx in range(a, b):
                x = tx + self.l
                bit = (row >> (7 - (x & 7))) & 1
                if m >= 4:
                    bit ^= 1
                    m2 = m - 4
                else:
                    m2 = m
                k = base + tx * 4
                if m2 == 0:
                    px[k:k + 4] = fgb if bit else bkb
                elif not bit:
                    continue
                elif m2 == 1:
                    px[k:k + 4] = fgb
                elif m2 == 2:
                    px[k] ^= 255
                    px[k + 1] ^= 255
                    px[k + 2] ^= 255
                else:
                    px[k:k + 4] = bkb

    def put(self, x, y, rgb):
        x -= self.l
        y -= self.t
        if 0 <= x < self.w and 0 <= y < self.h:
            if self.clip is not None and not any(a <= x + self.l < b for a, b in self.clip.get(y + self.t, ())):
                return
            o = (y * self.w + x) * 4
            self.px[o:o + 4] = bytes((rgb[0], rgb[1], rgb[2], 255))

    def get(self, x, y):
        x -= self.l
        y -= self.t
        if 0 <= x < self.w and 0 <= y < self.h:
            o = (y * self.w + x) * 4
            return tuple(self.px[o:o + 3])
        return WHITE


# -- bitmaps and pixmaps ------------------------------------------------------------------------------

def _unpack_row(b, o, rowbytes, packed, pixel16=False):
    if not packed or rowbytes < 8:
        return bytes(b[o:o + rowbytes]).ljust(rowbytes, b"\0"), o + rowbytes
    if rowbytes > 250:
        cnt = struct.unpack_from(">H", b, o)[0]
        o += 2
    else:
        cnt = b[o]
        o += 1
    end = o + cnt
    row = bytearray()
    unit = 2 if pixel16 else 1
    while o < end and len(row) < rowbytes:
        n = b[o]
        o += 1
        if n < 128:
            row += b[o:o + (n + 1) * unit]
            o += (n + 1) * unit
        elif n > 128:
            row += bytes(b[o:o + unit]) * (257 - n)
            o += unit
    return bytes(row[:rowbytes]).ljust(rowbytes, b"\0"), end


def _color_table(b, o):
    ct_flags, n = struct.unpack_from(">HH", b, o + 4)
    n += 1
    device = bool(ct_flags & 0x8000)   # device table: the entry's position is its index
    pal = {}
    co = o + 8
    for i in range(n):
        v, r, g, bl_ = struct.unpack_from(">HHHH", b, co)
        pal[i if device or v >= 0x8000 or v > 255 else v] = (r >> 8, g >> 8, bl_ >> 8)
        co += 8
    return pal, co


def _bits(cv, b, o, op, v2, origin=(0, 0)):
    """BitsRect/BitsRgn/PackBitsRect/PackBitsRgn/DirectBits*: the image is
    decoded, then copied from srcRect to dstRect (scaled when they differ)
    in the transfer mode, through the mask region if there is one."""
    direct = op in (0x9A, 0x9B)
    if direct:
        o += 4  # baseAddr
    rb = struct.unpack_from(">H", b, o)[0]
    is_pixmap = bool(rb & 0x8000) or direct
    rowbytes = rb & 0x3FFF
    bt, bl, bb, br = struct.unpack_from(">hhhh", b, o + 2)
    o += 10
    depth = 1
    pal = {0: WHITE, 1: BLACK}
    pack_type, cmp_count = 0, 1
    if is_pixmap:
        # pmVersion packType packSize hRes vRes pixelType pixelSize cmpCount cmpSize planeBytes pmTable pmReserved
        pack_type = struct.unpack_from(">H", b, o + 2)[0]
        depth = struct.unpack_from(">H", b, o + 18)[0]
        cmp_count = struct.unpack_from(">H", b, o + 20)[0]
        o += 36
        if not direct:
            pal, o = _color_table(b, o)
    st, sl, sb, sr = struct.unpack_from(">hhhh", b, o)
    dt, dl, db, dr = struct.unpack_from(">hhhh", b, o + 8)
    dt, db, dl, dr = dt - origin[1], db - origin[1], dl - origin[0], dr - origin[0]
    mode = struct.unpack_from(">h", b, o + 16)[0]
    o += 18
    mask = None
    if op in (0x91, 0x99, 0x9B):
        mask, _bbox, size = _region_spans(b, o)
        mask = _offset(mask, -origin[0], -origin[1])
        o += size
    packed = op in (0x98, 0x99, 0x9A, 0x9B) and rowbytes >= 8
    rows = bb - bt
    sw = br - bl
    image = []
    for y in range(rows):
        if direct and depth == 32 and pack_type == 2:
            n = rowbytes * 3 // 4       # the pad byte dropped (Imaging With QuickDraw, A-15)
            row, o = bytes(b[o:o + n]).ljust(n, b"\0"), o + n
        elif direct and depth == 32:
            row, o = _unpack_row(b, o, rowbytes, packed and pack_type != 1)
        else:
            row, o = _unpack_row(b, o, rowbytes, packed, pixel16=(depth == 16))
        image.append(row)

    def pixel(x, y):
        """(rgb, black bit or None) of the image at (x, y), relative to bounds."""
        if not (0 <= y < len(image) and 0 <= x < sw):
            return WHITE, 0
        row = image[y]
        if depth == 1:
            bit = (row[x >> 3] >> (7 - (x & 7))) & 1 if (x >> 3) < len(row) else 0
            return pal.get(bit, BLACK if bit else WHITE), bit
        if depth in (2, 4, 8):
            per = 8 // depth
            byte = row[x // per] if x // per < len(row) else 0
            v = (byte >> (8 - depth * (x % per + 1))) & ((1 << depth) - 1)
            return pal.get(v, BLACK), None
        if depth == 16:
            v = struct.unpack_from(">H", row, x * 2)[0] if x * 2 + 1 < len(row) else 0
            return (((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31), None
        if depth == 32:
            if pack_type == 2:
                k = x * 3
                return (row[k], row[k + 1], row[k + 2]), None
            if cmp_count >= 3 and packed and pack_type != 1:
                off = cmp_count - 3
                w = sw
                if (off + 2) * w + x < len(row):
                    return (row[off * w + x], row[(off + 1) * w + x], row[(off + 2) * w + x]), None
                return BLACK, None
            k = x * 4
            return ((row[k + 1], row[k + 2], row[k + 3]) if k + 3 < len(row) else BLACK), None
        return WHITE, None

    dw, dh = dr - dl, db - dt
    sw_, sh_ = sr - sl, sb - st
    if dw <= 0 or dh <= 0 or sw_ <= 0 or sh_ <= 0:
        return o
    m = mode & 7 if mode < 32 else (36 if mode == 36 else 0)
    area = _rect_spans(dt, dl, db, dr)
    if mask is not None:
        area = _intersect(area, mask)
    for y, ty, x0, a, bnd in cv._segments(area):
        sy = st - bt + (y - dt) * sh_ // dh
        for tx in range(a, bnd):
            x = tx + cv.l
            sx = sl - bl + (x - dl) * sw_ // dw
            rgb, bit = pixel(sx, sy)
            if bit is None:          # a color pixel: copy it (transparent mode skips the background)
                if m == 36 and rgb == cv.bk:
                    continue
                if m in (1, 5, 36) and rgb == WHITE and mode != 0:
                    continue
                cv.put(x, y, rgb if m < 4 or m == 36 else (255 - rgb[0], 255 - rgb[1], 255 - rgb[2]))
                continue
            if is_pixmap and pal:
                on, off = pal.get(1, cv.fg), pal.get(0, cv.bk)
            else:
                on, off = cv.fg, cv.bk
            if m >= 4 and m != 36:
                bit ^= 1
            mm = m - 4 if 4 <= m < 8 else m
            if mm == 0:
                cv.put(x, y, on if bit else off)
            elif not bit:
                continue
            elif mm in (1, 36):
                cv.put(x, y, on)
            elif mm == 2:
                c = cv.get(x, y)
                cv.put(x, y, (255 - c[0], 255 - c[1], 255 - c[2]))
            else:
                cv.put(x, y, off)
    return o


def _pixpat(b, o):
    """A PixPat in a PICT: (the 1-bit pattern, offset after it)."""
    pat_type = struct.unpack_from(">H", b, o)[0]
    pat1 = bytes(b[o + 2:o + 10])
    o += 10
    if pat_type == 1:
        rb = struct.unpack_from(">H", b, o)[0] & 0x3FFF
        t, _l, bot, _r = struct.unpack_from(">hhhh", b, o + 2)
        o += 46
        _pal, o = _color_table(b, o)
        for _ in range(bot - t):
            _row, o = _unpack_row(b, o, rb, rb >= 8)
    elif pat_type == 2:
        o += 6
    return pat1, o


def _jpeg_pixels(data):
    """(width, height, rowstride, n_channels, pixels) of a JPEG, or None."""
    try:
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        loader = GdkPixbuf.PixbufLoader.new_with_type("jpeg")
        loader.write(bytes(data))
        loader.close()
        pb = loader.get_pixbuf()
    except Exception:  # noqa: BLE001 - no JPEG loader, or a damaged image
        return None
    if pb is None:
        return None
    return pb.get_width(), pb.get_height(), pb.get_rowstride(), pb.get_n_channels(), pb.get_pixels()


def _quicktime(cv, b, o, size, origin=(0, 0)):
    """CompressedQuickTime ($8200): an image compressed by QuickTime, placed
    by its matrix. Only JPEG ('jpeg') is drawn. True when it was."""
    end = o + size
    matrix = struct.unpack_from(">9i", b, o + 2)
    matte_size = struct.unpack_from(">I", b, o + 38)[0]
    st, sl, sb, sr = struct.unpack_from(">hhhh", b, o + 52)
    mask_size = struct.unpack_from(">I", b, o + 64)[0]
    p = o + 68 + matte_size
    mask = None
    if mask_size:
        mask = _offset(_region_spans(b, p)[0], -origin[0], -origin[1])
    p += mask_size
    id_size = struct.unpack_from(">I", b, p)[0]
    ctype = bytes(b[p + 4:p + 8])
    data_size = struct.unpack_from(">I", b, p + 44)[0]
    if ctype != b"jpeg" or p + id_size > end:
        return False
    img = _jpeg_pixels(b[p + id_size:min(end, p + id_size + (data_size or end))])
    if img is None:
        return False
    iw, ih, stride, nch, pixels = img
    a, bb_, _u, c, d, _v, tx, ty, _w = (m / 65536.0 for m in matrix)
    if abs(bb_) > 1e-6 or abs(c) > 1e-6 or a == 0 or d == 0:
        return False       # rotated or skewed: not drawn
    sw, sh = max(1, sr - sl), max(1, sb - st)
    # the source rectangle, mapped by the matrix
    x0, x1 = sorted((sl * a + tx, sr * a + tx))
    y0, y1 = sorted((st * d + ty, sb * d + ty))
    x0, y0, x1, y1 = (int(round(x0)) - origin[0], int(round(y0)) - origin[1],
                      int(round(x1)) - origin[0], int(round(y1)) - origin[1])
    area = _rect_spans(y0, x0, y1, x1)
    if mask is not None:
        area = _intersect(area, mask)
    px = cv.px
    for y, ty_, _x, aa, bnd in cv._segments(area):
        sy = (y - y0) * sh // max(1, y1 - y0)
        sy = min(ih - 1, max(0, sy * ih // sh))
        row = sy * stride
        for tx_ in range(aa, bnd):
            sx = (tx_ + cv.l - x0) * sw // max(1, x1 - x0)
            sx = min(iw - 1, max(0, sx * iw // sw))
            k = row + sx * nch
            q = (ty_ * cv.w + tx_) * 4
            px[q:q + 4] = bytes((pixels[k], pixels[k + 1], pixels[k + 2], 255))
    return True


# -- text ---------------------------------------------------------------------------------------------

_MAC_FONTS = {0: "Chicago", 1: "Geneva", 2: "New York", 3: "Geneva", 4: "Monaco", 5: "Venice",
              6: "London", 7: "Athens", 8: "San Francisco", 9: "Toronto", 11: "Cairo",
              12: "Los Angeles", 13: "Zapf Dingbats", 14: "Bookman", 16: "Palatino",
              18: "Zapf Chancery", 20: "Times", 21: "Helvetica", 22: "Courier", 23: "Symbol",
              24: "Taliesin"}


def _family(name, size):
    try:
        from .render import linux_family
        return linux_family(name, size)
    except Exception:  # noqa: BLE001 - no GTK here: a similar font
        low = name.lower()
        if low in ("monaco", "courier"):
            return "Monospace"
        if low in ("new york", "times", "palatino", "bookman", "athens", "london", "venice", "toronto"):
            return "Serif"
        return "Sans"


def _text_mask(text, family, size, face):
    """The glyphs of text as {y: spans} with the baseline at y 0 and the
    pen at x 0, and the advance width. None when Pango isn't there."""
    try:
        import cairo
        import gi
        gi.require_version("Pango", "1.0")
        gi.require_version("PangoCairo", "1.0")
        from gi.repository import Pango, PangoCairo
    except (ImportError, ValueError):
        return None
    fd = Pango.FontDescription.new()
    fd.set_family(family)
    fd.set_absolute_size(max(1, size) * Pango.SCALE)
    if face & 1:
        fd.set_weight(Pango.Weight.BOLD)
    if face & 2:
        fd.set_style(Pango.Style.ITALIC)
    if face & 32:
        fd.set_stretch(Pango.Stretch.CONDENSED)
    elif face & 64:
        fd.set_stretch(Pango.Stretch.EXPANDED)
    probe = cairo.ImageSurface(cairo.FORMAT_A8, 1, 1)
    ctx = cairo.Context(probe)
    opts = cairo.FontOptions()
    opts.set_antialias(cairo.ANTIALIAS_NONE)
    opts.set_hint_style(cairo.HINT_STYLE_FULL)
    lay = PangoCairo.create_layout(ctx)
    PangoCairo.context_set_font_options(lay.get_context(), opts)
    lay.set_font_description(fd)
    lay.set_text(text, -1)
    _ink, logical = lay.get_pixel_extents()
    base = lay.get_baseline() // Pango.SCALE
    width = logical.width
    pad = 4 + size // 2
    w, h = max(1, width + 2 * pad), max(1, logical.height + 2 * pad)
    surf = cairo.ImageSurface(cairo.FORMAT_A8, w, h)
    ctx = cairo.Context(surf)
    lay = PangoCairo.create_layout(ctx)
    PangoCairo.context_set_font_options(lay.get_context(), opts)
    lay.set_font_description(fd)
    lay.set_text(text, -1)
    ctx.move_to(pad, pad)
    PangoCairo.show_layout(ctx, lay)
    surf.flush()
    data, stride = surf.get_data(), surf.get_stride()
    spans = {}
    for y in range(h):
        run = None
        segs = []
        for x in range(w):
            on = data[y * stride + x] >= 128
            if on and run is None:
                run = x
            elif not on and run is not None:
                segs.append((run - pad, x - pad))
                run = None
        if run is not None:
            segs.append((run - pad, w - pad))
        if segs:
            spans[y - pad - base] = segs
    if face & 4:                    # underline: one pixel under the baseline
        spans = _union(spans, {1: [(0, width)]})
    if face & (8 | 16):             # outline and shadow: the edge of the glyphs, hollow
        grown = {}
        for y, segs in spans.items():
            for dy in (-1, 0, 1):
                grown.setdefault(y + dy, []).extend((a - 1, b + 1) for a, b in segs)
        grown = {y: _merge(s) for y, s in grown.items()}
        if face & 16:
            grown = _union(grown, _offset(grown, 1, 1))
        spans = _subtract(grown, spans)
    return spans, width


# -- the player ---------------------------------------------------------------------------------------

_V1_SIZES = {0x00: 0, 0x11: 1, 0x15: 2, 0x16: 2, 0x17: 0, 0x18: 0, 0x19: 0, 0x1C: 0, 0x1D: 6, 0x1E: 0,
             0x1F: 6, 0x02FF: 2}


class _Player:
    def __init__(self, data, cv, v2):
        self.d = data
        self.cv = cv
        self.v2 = v2
        self.trace = None           # a list to log (offset, opcode) into, for debugging
        self.qt_clip = None         # (clip,) while the fallback of a drawn QuickTime image is hidden
        self.pen = (0, 0)
        self.pnsize = (1, 1)
        self.pnmode = 8
        self.pnpat = _ONES
        self.fillpat = _ONES
        self.bkpat = _ZEROS
        self.ov = (0, 0)
        self.font, self.face, self.size, self.txmode = 0, 0, 0, 1
        self.fontnames = {}
        self.sp_extra = 0.0
        self.textloc = (0, 0)
        self.origin = (0, 0)
        t, l = cv.t, cv.l
        self.last = {"rect": (t, l, t, l), "rrect": (t, l, t, l), "oval": (t, l, t, l),
                     "arc": (t, l, t, l, 0, 0), "poly": [], "rgn": {}}

    # coordinates after SetOrigin: the same pixel has larger local coordinates
    def _pt(self, v, h):
        return h - self.origin[0], v - self.origin[1]

    def _rect(self, o):
        t, l, b, r = struct.unpack_from(">hhhh", self.d, o)
        x0, y0 = self._pt(t, l)
        x1, y1 = self._pt(b, r)
        return (min(y0, y1), min(x0, x1), max(y0, y1), max(x0, x1))

    def _draw(self, verb, spans, frame=None):
        """verb 0..4: frame, paint, erase, invert, fill."""
        cv = self.cv
        if verb == 0:
            cv.paint(frame if frame is not None else spans, self.pnpat, self.pnmode)
        elif verb == 1:
            cv.paint(spans, self.pnpat, self.pnmode)
        elif verb == 2:
            cv.paint(spans, self.bkpat, 8)
        elif verb == 3:
            cv.paint(spans, _ONES, 10)
        elif verb == 4:
            cv.paint(spans, self.fillpat, 8)

    def _framed(self, spans):
        pw, ph = self.pnsize
        return _subtract(spans, _erode(spans, pw, ph))

    def _shape(self, op, o):
        """The shape opcodes $30-$8F. Returns the offset after the data."""
        d = self.d
        group, verb, same = op & 0xF0, op & 0x07, bool(op & 0x08)
        if verb > 4:        # reserved: skip the data an opcode of the group would have
            if group in (0x30, 0x40, 0x50):
                return o + (0 if same else 8)
            if group == 0x60:
                return o + (4 if same else 12)
            if same:
                return o
            return o + struct.unpack_from(">H", d, o)[0]
        pw, ph = self.pnsize
        if group in (0x30, 0x40, 0x50):
            kind = {0x30: "rect", 0x40: "rrect", 0x50: "oval"}[group]
            if not same:
                self.last[kind] = self._rect(o)
                o += 8
            t, l, b, r = self.last[kind]
            if group == 0x30:
                spans = _rect_spans(t, l, b, r)
                inner = _rect_spans(t + ph, l + pw, b - ph, r - pw)
            elif group == 0x40:
                oh, ow = self.ov
                spans = _rrect_spans(t, l, b, r, ow, oh)
                inner = _rrect_spans(t + ph, l + pw, b - ph, r - pw, ow - 2 * pw, oh - 2 * ph)
            else:
                spans = _oval_spans(t, l, b, r)
                inner = _oval_spans(t + ph, l + pw, b - ph, r - pw)
            self._draw(verb, spans, _subtract(spans, inner))
            return o
        if group == 0x60:
            if not same:
                t, l, b, r = self._rect(o)
                o += 8
            else:
                t, l, b, r = self.last["arc"][:4]
            start, arc = struct.unpack_from(">hh", d, o)
            o += 4
            self.last["arc"] = (t, l, b, r, start, arc)
            spans = _arc_spans(t, l, b, r, start, arc)
            inner = _arc_spans(t + ph, l + pw, b - ph, r - pw, start, arc)
            # an arc's frame is the curved edge only
            ring = _subtract(_oval_spans(t, l, b, r), _oval_spans(t + ph, l + pw, b - ph, r - pw))
            self._draw(verb, spans, _intersect(_subtract(spans, inner), ring))
            return o
        if group == 0x70:
            if not same:
                size = struct.unpack_from(">H", d, o)[0]
                pts = []
                for k in range(o + 10, o + size - 3, 4):
                    v, h = struct.unpack_from(">hh", d, k)
                    pts.append(self._pt(v, h))
                self.last["poly"] = pts
                o += size
            pts = self.last["poly"]
            if verb == 0:
                lines = {}
                for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                    lines = _union(lines, _line_spans(x0, y0, x1, y1, pw, ph))
                self.cv.paint(lines, self.pnpat, self.pnmode)
            else:
                self._draw(verb, _poly_spans(pts))
            return o
        # $80: regions
        if not same:
            spans, _bbox, size = _region_spans(d, o)
            self.last["rgn"] = _offset(spans, -self.origin[0], -self.origin[1])
            o += size
        spans = self.last["rgn"]
        self._draw(verb, spans, self._framed(spans) if verb == 0 else None)
        return o

    def _text(self, text):
        cv = self.cv
        x, y = self._pt(self.textloc[1], self.textloc[0])
        size = self.size or 12
        name = self.fontnames.get(self.font) or _MAC_FONTS.get(self.font, "Geneva")
        got = _text_mask(text, _family(name, size), size, self.face)
        if got is None:
            return
        spans, width = got
        spans = _offset(spans, x, y)
        m = self.txmode if self.txmode < 8 else 1     # other modes draw like srcOr
        if m >= 4:              # the "not" modes: the rest of the text's box is the source
            box = _rect_spans(y - size, x, y + max(2, size // 3), x + width)
            spans, m = _subtract(box, spans), m - 4
        if m == 0:              # srcCopy: the box behind the glyphs too
            box = _rect_spans(y - size, x, y + max(2, size // 3), x + width)
            cv.paint(box, _ZEROS, 8)
            m = 1
        cv.paint(spans, _ONES, 8 + m)   # srcOr, srcXor, srcBic as their pattern modes

    def run(self, o):
        d, cv, v2 = self.d, self.cv, self.v2
        while o < len(d):
            if v2:
                if o & 1:
                    o += 1
                op = struct.unpack_from(">H", d, o)[0]
                o += 2
            else:
                op = d[o]
                o += 1
            if self.trace is not None:
                self.trace.append((o, op))
            if op == 0xFF:
                break
            if op == 0x0C00:
                o += 24
            elif op in (0x90, 0x91, 0x98, 0x99, 0x9A, 0x9B):
                o = _bits(cv, d, o, op, v2, self.origin)
            elif op in (0x8200, 0x8201):                # CompressedQuickTime, UncompressedQuickTime
                # The drawing that follows an image is what a Mac without
                # QuickTime shows instead ("QuickTime and a decompressor are
                # needed..."): when the image is drawn it stays hidden, up to
                # the next clip region or image, as QuickTime hides it.
                size = struct.unpack_from(">I", d, o)[0]
                if self.qt_clip is not None:
                    cv.clip = self.qt_clip[0]
                    self.qt_clip = None
                drawn = False
                if op == 0x8200:
                    try:
                        drawn = _quicktime(cv, d, o + 4, size, self.origin)
                    except (struct.error, IndexError):
                        pass
                if drawn:
                    self.qt_clip = (cv.clip,)
                    cv.clip = {}
                o += 4 + size
            elif 0x30 <= op <= 0x8F:
                o = self._shape(op, o)
            elif op == 0x01:                            # ClipRgn
                spans, bbox, size = _region_spans(d, o)
                t, l, b, r = bbox
                big = t <= cv.t and l <= cv.l and b >= cv.t + cv.h and r >= cv.l + cv.w and size <= 10
                cv.clip = None if big else _offset(spans, -self.origin[0], -self.origin[1])
                self.qt_clip = None
                o += size
            elif op == 0x02:                            # BkPat
                self.bkpat = bytes(d[o:o + 8])
                o += 8
            elif op == 0x03:                            # TxFont
                self.font = struct.unpack_from(">h", d, o)[0]
                o += 2
            elif op == 0x04:                            # TxFace
                self.face = d[o]
                o += 1
            elif op == 0x05:                            # TxMode
                self.txmode = struct.unpack_from(">h", d, o)[0] & 0x3F
                o += 2
            elif op == 0x06:                            # SpExtra
                self.sp_extra = struct.unpack_from(">i", d, o)[0] / 65536.0
                o += 4
            elif op == 0x07:                            # PnSize
                ph, pw = struct.unpack_from(">hh", d, o)
                self.pnsize = (max(0, pw), max(0, ph))
                o += 4
            elif op == 0x08:                            # PnMode
                self.pnmode = struct.unpack_from(">h", d, o)[0] & 0x3F
                o += 2
            elif op == 0x09:                            # PnPat
                self.pnpat = bytes(d[o:o + 8])
                o += 8
            elif op == 0x0A:                            # FillPat
                self.fillpat = bytes(d[o:o + 8])
                o += 8
            elif op == 0x0B:                            # OvSize
                self.ov = struct.unpack_from(">hh", d, o)
                o += 4
            elif op == 0x0C:                            # Origin
                dh, dv = struct.unpack_from(">hh", d, o)
                self.origin = (self.origin[0] + dh, self.origin[1] + dv)
                o += 4
            elif op == 0x0D:                            # TxSize
                self.size = struct.unpack_from(">h", d, o)[0]
                o += 2
            elif op in (0x0E, 0x0F):                    # FgColor, BkColor
                c = _OLD_COLORS.get(struct.unpack_from(">i", d, o)[0])
                if c is not None:
                    if op == 0x0E:
                        cv.fg = c
                    else:
                        cv.bk = c
                o += 4
            elif op == 0x10:                            # TxRatio
                o += 8
            elif op in (0x12, 0x13, 0x14):              # BkPixPat, PnPixPat, FillPixPat
                pat, o = _pixpat(d, o)
                if op == 0x12:
                    self.bkpat = pat
                elif op == 0x13:
                    self.pnpat = pat
                else:
                    self.fillpat = pat
            elif op in (0x1A, 0x1B):                    # RGBFgCol, RGBBkCol
                r, g, b_ = struct.unpack_from(">HHH", d, o)
                if op == 0x1A:
                    cv.fg = (r >> 8, g >> 8, b_ >> 8)
                else:
                    cv.bk = (r >> 8, g >> 8, b_ >> 8)
                o += 6
            elif op == 0x20:                            # Line
                v0, h0, v1, h1 = struct.unpack_from(">hhhh", d, o)
                self._line((h0, v0), (h1, v1))
                o += 8
            elif op == 0x21:                            # LineFrom
                v1, h1 = struct.unpack_from(">hh", d, o)
                self._line(self.pen, (h1, v1))
                o += 4
            elif op == 0x22:                            # ShortLine
                v0, h0 = struct.unpack_from(">hh", d, o)
                dh, dv = struct.unpack_from(">bb", d, o + 4)
                self._line((h0, v0), (h0 + dh, v0 + dv))
                o += 6
            elif op == 0x23:                            # ShortLineFrom
                dh, dv = struct.unpack_from(">bb", d, o)
                self._line(self.pen, (self.pen[0] + dh, self.pen[1] + dv))
                o += 2
            elif op == 0x28:                            # LongText
                v, h = struct.unpack_from(">hh", d, o)
                self.textloc = (h, v)
                o += 4
                o = self._string(o)
            elif op in (0x29, 0x2A):                    # DHText, DVText
                delta = d[o]
                x, y = self.textloc
                self.textloc = (x + delta, y) if op == 0x29 else (x, y + delta)
                o = self._string(o + 1)
            elif op == 0x2B:                            # DHDVText
                dh, dv = d[o], d[o + 1]
                self.textloc = (self.textloc[0] + dh, self.textloc[1] + dv)
                o = self._string(o + 2)
            elif op == 0x2C:                            # fontName: id, name
                n = struct.unpack_from(">H", d, o)[0]
                fid = struct.unpack_from(">h", d, o + 2)[0]
                ln = d[o + 4]
                self.fontnames[fid] = bytes(d[o + 5:o + 5 + ln]).decode("mac_roman", "replace")
                o += 2 + n
            elif op in (0x2D, 0x2E, 0x2F, 0x24, 0x25, 0x26, 0x27):
                o += 2 + struct.unpack_from(">H", d, o)[0]
            elif op == 0xA0:                            # ShortComment
                o += 2
            elif op == 0xA1:                            # LongComment
                o += 4 + struct.unpack_from(">H", d, o + 2)[0]
            elif op in _V1_SIZES:
                o += _V1_SIZES[op]
            elif v2 and (0x92 <= op <= 0x97 or 0x9C <= op <= 0x9F or 0xA2 <= op <= 0xAF):
                o += 2 + struct.unpack_from(">H", d, o)[0]
            elif v2 and 0xB0 <= op <= 0xCF:
                pass
            elif v2 and 0xD0 <= op <= 0xFE:
                o += 4 + struct.unpack_from(">I", d, o)[0]
            elif v2 and 0x0100 <= op <= 0x7FFF:
                o += (op >> 8) * 2
            elif v2 and 0x8000 <= op <= 0x80FF:
                pass
            elif v2 and op >= 0x8100:
                o += 4 + struct.unpack_from(">I", d, o)[0]
            else:
                break  # unknown opcode: keep what was drawn so far

    def _line(self, p0, p1):
        """A line between two points in the picture's coordinates (the pen
        and text locations are kept in them, as QuickDraw records them)."""
        pw, ph = self.pnsize
        self.pen = p1
        if pw > 0 and ph > 0:
            (x0, y0), (x1, y1) = self._pt(p0[1], p0[0]), self._pt(p1[1], p1[0])
            self.cv.paint(_line_spans(x0, y0, x1, y1, pw, ph), self.pnpat, self.pnmode)

    def _string(self, o):
        n = self.d[o]
        text = bytes(self.d[o + 1:o + 1 + n]).decode("mac_roman", "replace").replace("\r", " ")
        if text.strip():
            self._text(text)
        return o + 1 + n


def decode(data):
    """Decode a PICT resource (without the 512-byte file header)."""
    if len(data) < 12:
        return None
    top, left, bottom, right = struct.unpack_from(">hhhh", data, 2)
    o = 10
    v2 = data[o:o + 2] == b"\x00\x11"
    if v2:
        o += 4  # 0011 02FF
    elif data[o:o + 2] == b"\x11\x01":
        o += 2
    space = (top, left, bottom, right)
    if v2 and data[o:o + 2] == b"\x0c\x00" and len(data) >= o + 26 \
            and struct.unpack_from(">h", data, o + 2)[0] == -2:
        # an extended version 2 header: the picture is drawn in the source
        # rectangle at its own resolution and shown in the frame at 72 dpi
        st, sl, sb, sr = struct.unpack_from(">hhhh", data, o + 14)
        if sb > st and sr > sl and (sb - st, sr - sl) != (bottom - top, right - left) \
                and (sb - st) * (sr - sl) <= 16_000_000:
            space = (st, sl, sb, sr)
    cv = _Canvas(*space)
    try:
        _Player(data, cv, v2).run(o)
    except (struct.error, IndexError):
        pass
    w, h = max(1, right - left), max(1, bottom - top)
    if (cv.w, cv.h) == (w, h):
        return w, h, bytes(cv.px)
    return w, h, _shrink(cv.px, cv.w, cv.h, w, h)


def _shrink(px, sw, sh, w, h):
    """Scale an RGBA image to w x h, averaging the source pixels under each
    target pixel (or repeating them when it grows)."""
    out = bytearray(w * h * 4)
    for y in range(h):
        y0 = y * sh // h
        y1 = max(y0 + 1, (y + 1) * sh // h)
        for x in range(w):
            x0 = x * sw // w
            x1 = max(x0 + 1, (x + 1) * sw // w)
            r = g = b = n = 0
            for yy in range(y0, y1):
                base = yy * sw * 4
                for xx in range(x0, x1):
                    k = base + xx * 4
                    r += px[k]
                    g += px[k + 1]
                    b += px[k + 2]
                    n += 1
            k = (y * w + x) * 4
            out[k:k + 4] = bytes((r // n, g // n, b // n, 255))
    return bytes(out)


def to_png(data):
    r = decode(data)
    if r is None:
        return None
    w, h, px = r
    rows = [px[y * w * 4:(y + 1) * w * 4] for y in range(h)]
    return png_bytes(w, h, rows, 6)
