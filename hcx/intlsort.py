"""The Macintosh's international string ordering, as IUMagString, HyperCard's
sort and HyperTalk's < and > use it, and the case and diacritical folding
of HyperTalk's =, contains, is in and offset.

The Mac Roman characters are ranked in a two-dimensional table: each row is
a class of characters (all the A's, with and without case and accents),
and the rows are ordered. Comparing two strings looks at the rows first
(the primary ordering) and only when those are equal at the order within
the rows (the secondary ordering), from the first character on:
'Ac' > 'ab' but 'Ab' < 'ab'. A shorter string that is the start of a
longer one comes first ('a' < 'Ab'). The ligatures Æ æ Œ œ ß ﬁ ﬂ are the
two letters they join in the primary ordering and come after them in the
secondary one (AE < Ae < Æ < ae < æ).

The table was measured in HyperCard 2.2 under System 7.5.3 (U.S.), comparing
every pair of characters: it is the order of Inside Macintosh I, figure 6,
with the characters added to Mac Roman later put in it, the accented
capitals in their letters' order (À after Á), ı tied with i, Ÿ after ÿ and
ª º Ω among the symbols."""

import functools

# The rows in their order, each with its characters in their secondary order.
_ORDER = [
    *"\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
     "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f",
    " \u00a0", "!", '"«»“”', *"#$%&", "'‘’", *"()*+,-./0123456789:;<=>?@",
    "AÁÀÂÄÃÅaáàâäãå", "Ææ", "Bb", "CÇcç", "Dd", "EÉÈÊËeéèêë", "Ff", "ﬁ", "ﬂ",
    "Gg", "Hh", "IÍÌÎÏiıíìîï", "Jj", "Kk", "Ll", "Mm", "NÑnñ",
    "OÓÒÔÖÕØoóòôöõø", "Œœ", "Pp", "Qq", "Rr", "Ss", "ß", "Tt", "UÚÙÛÜuúùûü",
    "Vv", "Ww", "Xx", "YyÿŸ", "Zz",
    *"[\\]^_`{|}~\x7f†°¢£§•¶®©™´¨≠∞±≤≥¥µ∂∑∏π∫ªºΩ¿¡¬√ƒ≈∆…–—÷◊⁄€‹›‡·‚„‰\uf8ffˆ˜¯˘˙˚¸˝˛ˇ",
]
_LIGATURES = {"Æ": "AE", "æ": "ae", "Œ": "OE", "œ": "oe", "ß": "ss", "ﬁ": "fi", "ﬂ": "fl"}
_TIED = {"ı": "i"}                      # no difference at all, not even a secondary one


def _build():
    table = {"\x00": ((0,), (0,))}
    for r, row in enumerate(_ORDER, 1):
        for k, c in enumerate(row):
            table[c] = ((r,), (k,))
    for c, same in _TIED.items():
        table[c] = table[same]
    # HCX keeps HyperCard's return (13) as a newline
    table["\n"], table["\r"] = table["\r"], table["\n"]
    # a ligature is its first letter, then its second one after all of that row
    for lig, pair in _LIGATURES.items():
        first, second = table[pair[0]], table[pair[1]]
        table[lig] = (first[0] + second[0], first[1] + (100,))
    return table


_TABLE = _build()


def _units(text):
    prim, sec = [], []
    for c in str(text):
        p = _TABLE.get(c)
        if p is None:                   # not a Mac Roman character: after all of them
            p = ((0x10000 + ord(c),), (0,))
        prim += p[0]
        sec += p[1]
    return tuple(prim), tuple(sec)


def primary_key(text):
    """The key for an order that ignores case and accents (HyperCard's
    sort style text): the rows of the characters."""
    return _units(text)[0]


def sort_key(text):
    """The key for IUMagString's order (HyperCard's sort style
    international, HyperTalk's < and >): the rows, then the order within
    the rows."""
    return _units(text)


def compare(a, b):
    """IUMagString: -1, 0 or 1."""
    ka, kb = sort_key(a), sort_key(b)
    return (ka > kb) - (ka < kb)


def equal(a, b):
    """IUEqualString: the same but for case and accents."""
    return primary_key(a) == primary_key(b)


cmp_key = functools.cmp_to_key(compare)


# HyperTalk's =, contains, is in and offset ignore case and diacritical marks
# one character for one character (the Toolbox's EqualString without case or
# marks): Æ is an A and Œ an O, ß and ı are themselves, and ≈ is the
# character 5. Measured in HyperCard 2.2 for every pair of characters.
_EQUAL_CLASSES = [
    "AaÄÅáàâäãåÆªæÀÃÂÁ", "CcÇç", "EeÉéèêëÊËÈ", "IiíìîïÍÎÏÌ", "NnÑñ",
    "OoÖóòôöõØºøÕŒœÓÔÒ", "UuÜúùûüÚÛÙ", "YyÿŸ", "\x05≈",
]


def _build_fold():
    fold = {}
    for c in "BDFGHJKLMPQRSTVWXZ":
        fold[c] = c.lower()
    for cls in _EQUAL_CLASSES:
        for c in cls:
            fold[c] = cls[1] if cls[0].isupper() else cls[0]
    return fold


_FOLD = _build_fold()


def fold(text):
    """text as HyperTalk's = and contains see it: the same length, each
    character in its class's lowercase."""
    return "".join(_FOLD.get(c, c) for c in str(text))


def text_key(text):
    """The key of HyperCard's sort ... text: each character as = sees it
    (case and accents gone, Æ an a, Œ an o), then by its Mac Roman code
    taken as a signed byte, so ß, ﬁ, ı and the other characters from 128 up
    that keep their own form come before the space, the digits and the
    letters. Measured in HyperCard 2.2."""
    out = []
    for c in fold(text):
        if c == "\n":
            out.append(13)
            continue
        try:
            k = c.encode("mac_roman")[0]
        except UnicodeEncodeError:
            out.append(0x10000 + ord(c))
            continue
        out.append(k - 256 if k >= 128 else k)
    return tuple(out)


def search_fold(text, international=False):
    """text as find compares it, and where each of its characters came from.
    find pays no attention to case or diacritical marks, like = (apple
    Cømpüter is aPPle cOmputer, Æ is an a); with international it looks
    for the exact characters, case and marks included. Measured in
    HyperCard 2.2."""
    t = str(text) if international else fold(text)
    return t, list(range(len(t)))
