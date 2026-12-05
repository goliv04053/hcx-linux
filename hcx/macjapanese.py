"""Mac OS Japanese, the text encoding of KanjiTalk: Shift-JIS as Windows'
code page 932 has it, but for the codes where Apple's mapping table
(JAPANESE.TXT, Apple 2005, from unicode.org) differs, which this lists.

The ones Japanese HyperCard stacks use: 0x817C is the minus sign (−, not
the full-width hyphen-minus), 0x815C the em dash, 0xA0 a no-break space,
0xFD-0xFF ©, ™ and …, 0x5C the yen sign and 0x80 the backslash. Rows 0x85
and 0x86 hold KanjiTalk's own extra symbols (circled and Roman numbers,
units) and 0xEB-0xED vertical forms; 0x87 differs from the NEC row of
cp932. Apple's transcoding hints (U+F860-F87F) are left out."""

import re

_RUNS = (
    (0x005C, "\u00a5"),
    (0x0080, "\u005c"),
    (0x00A0, "\u00a0"),
    (0x00FD, "\u00a9\u2122\u2026"),
    (0x815C, "\u2014"),
    (0x8160, "\u301c\u2016"),
    (0x817C, "\u2212"),
    (0x8191, "\u00a2\u00a3"),
    (0x81CA, "\u00ac"),
    (0x8540, "\u2460\u2461\u2462\u2463\u2464\u2465\u2466\u2467\u2468\u2469\u246a\u246b\u246c\u246d\u246e\u246f\u2470\u2471\u2472\u2473"),
    (0x855E, "\u2474\u2475\u2476\u2477\u2478\u2479\u247a\u247b\u247c\u247d\u247e\u247f\u2480\u2481\u2482\u2483\u2484\u2485\u2486\u2487"),
    (0x857C, "\u2776\u2777\u2778"),
    (0x8580, "\u2779\u277a\u277b\u277c\u277d\u277e"),
    (0x8592, "\u2488\u2489\u248a\u248b\u248c\u248d\u248e\u248f\u2490"),
    (0x859F, "\u2160\u2161\u2162\u2163\u2164\u2165\u2166\u2167\u2168\u2169\u216a\u216b"),
    (0x85B3, "\u2170\u2171\u2172\u2173\u2174\u2175\u2176\u2177\u2178\u2179\u217a\u217b"),
    (0x85DB, "\u249c\u249d\u249e\u249f\u24a0\u24a1\u24a2\u24a3\u24a4\u24a5\u24a6\u24a7\u24a8\u24a9\u24aa\u24ab\u24ac\u24ad\u24ae\u24af\u24b0\u24b1\u24b2\u24b3\u24b4\u24b5"),
    (0x8640, "\u339c\u339f\u339d\u33a0\u33a4\uff4d\u33a1\u33a5\u339e\u33a2\u338e\uff47\u338f\u33c4\u3396\u3397\u2113\u3398\u33b3\u33b2\u33b1\u33b0\u2109\u33d4\u33cb\u3390\u3385\u3386\u3387"),
    (0x869B, "\u2116\u33cd\u2121"),
    (0x869F, "\u2664\u2667\u2661\u2662\u2660\u2663\u2665\u2666"),
    (0x86B3, "\u3020\u260e\u3004"),
    (0x86C7, "\u261e\u261c\u261d\u261f\u21c6\u21c4\u21c5"),
    (0x86CF, "\u21e8\u21e6\u21e7\u21e9\u21e8\u21e6\u21e7\u21e9"),
    (0x8740, "\u3230\u322a\u322b\u322c\u322d\u322e\u322f\u3240\u3237\u3242\u3243\u3239\u323a\u3231\u323e\u3234\u3232\u323b\u3236\u3233\u3235\u323c\u323d\u323f\u3238"),
    (0x8793, "\u32a4\u32a5\u32a6\u32a7\u32a8\u32a9\u3296\u329d\u3298\u329e"),
    (0x879E, "\u3299\u3349\u3322\u334d\u3314\u3316\u3305\u3333\u334e\u3303\u3336\u3318\u3315\u3327\u3351\u334a\u3339\u3357\u330d\u3342\u3323\u3326\u333b\u332b"),
    (0x87BD, "\u3300\u331e\u332a\u3331\u3347"),
    (0x87E5, "\u337e\u337d\u337c\u337b"),
    (0x87FA, "\u337f"),
    (0x8840, "\u222e\u221f\u22bf"),
    (0x8854, "\u301d\u301f"),
    (0x8868, "\u3094"),
    (0x886A, "\u30f7\u30f8\u30f9\u30fa"),
    (0xEB41, "\u3001\u3002"),
    (0xEB50, "\uffe3\ufe33"),
    (0xEB5B, "\u30fc\ufe31\u2010"),
    (0xEB60, "\u301c\u2016\uff5c\u2026\ufe30"),
    (0xEB69, "\ufe35\ufe36\ufe39\ufe3a\uff3b\uff3d\ufe37\ufe38\ufe3f\ufe40\ufe3d\ufe3e\ufe41\ufe42\ufe43\ufe44\ufe3b\ufe3c"),
    (0xEB81, "\uff1d"),
    (0xEC9F, "\u3041"),
    (0xECA1, "\u3043"),
    (0xECA3, "\u3045"),
    (0xECA5, "\u3047"),
    (0xECA7, "\u3049"),
    (0xECC1, "\u3063"),
    (0xECE1, "\u3083"),
    (0xECE3, "\u3085"),
    (0xECE5, "\u3087"),
    (0xECEC, "\u308e"),
    (0xED40, "\u30a1"),
    (0xED42, "\u30a3"),
    (0xED44, "\u30a5"),
    (0xED46, "\u30a7"),
    (0xED48, "\u30a9"),
    (0xED62, "\u30c3"),
    (0xED83, "\u30e3"),
    (0xED85, "\u30e5"),
    (0xED87, "\u30e7"),
    (0xED8E, "\u30ee"),
    (0xED95, "\u30f5\u30f6"),
)
_MULTI = {
    0x8591: "0.",
    0x85AB: "XIII",
    0x85AC: "XIV",
    0x85AD: "XV",
    0x85BF: "xiii",
    0x85C0: "xiv",
    0x85C1: "xv",
    0x865D: "TB",
    0x869E: "FAX",
    0x86CE: "\u2193\u2191",
    0x8791: "\u5927\u20dd",
    0x8792: "\u5c0f\u20dd",
    0x879D: "\u63a7\u20dd",
    0x87FB: "\u6709\u9650\u4f1a\u793e",
    0x87FC: "\u8ca1\u56e3\u6cd5\u4eba",
}

_TABLE = dict(_MULTI)
for _start, _chars in _RUNS:
    for _k, _ch in enumerate(_chars):
        _TABLE[_start + _k] = _ch
del _start, _chars, _k, _ch

_CHAR = re.compile(rb"[\x81-\x9f\xe0-\xfc][\x40-\x7e\x80-\xfc]|[\x00-\xff]", re.DOTALL)
_cache = {}


def char(code):
    """The text of one code (a byte, or two as lead << 8 | trail), or None
    when there's no character."""
    t = _TABLE.get(code)
    if t is not None:
        return t
    b = bytes((code,)) if code < 256 else bytes((code >> 8, code & 0xFF))
    try:
        return b.decode("cp932")
    except UnicodeDecodeError:
        return None


def _piece(b):
    t = _cache.get(b)
    if t is None:
        t = char(b[0] if len(b) == 1 else b[0] << 8 | b[1])
        _cache[b] = t = "�" if t is None else t
    return t


def decode(raw):
    """Mac OS Japanese bytes as text; codes without a character are U+FFFD."""
    raw = bytes(raw)
    if raw.isascii() and b"\\" not in raw:
        return raw.decode("ascii")
    return "".join(_piece(m) for m in _CHAR.findall(raw))
