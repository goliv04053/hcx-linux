"""The Macintosh's international string ordering (Inside Macintosh I, "The
International Utilities Package", figure 6), as IUMagString and HyperCard's
sort use it.

The Mac Roman characters are ranked in a two-dimensional table: each row is
a class of characters (all the A's, with and without case and accents),
and the rows are ordered by the code of their first character. Comparing
two strings looks at the rows first (the primary ordering) and only when
those are equal at the order within the rows (the secondary ordering):
'Ac' > 'ab' but 'Ab' < 'ab'. A shorter string that is the start of a
longer one comes first ('a' < 'Ab'). The ligatures Æ æ Œ œ (and ﬁ ﬂ) are
the two letters they join in the primary ordering and come after them in
the secondary one.

Inside Macintosh I predates the characters $D9-$FF of Mac Roman; the
accented capitals among them go in their letters' rows after the capitals
the book lists, ı goes in the I row and the rest are rows of their own."""

import functools

# Rows with more than one character, in their secondary order (figure 6).
_ROWS = [
    "  ",                      # space, nonbreaking space
    '"«»“”',
    "'‘’",
    "AÀÄÃÅÁÂaáàâäãå",
    "CÇcç",
    "EÉÊËÈeéèêë",
    "IÍÎÏÌiíìîïı",
    "NÑnñ",
    "OÖÕØÓÔÒoóòôöõø",
    "UÜÚÛÙuúùûü",
    "YŸyÿ",
]
_LIGATURES = {"Æ": "AE", "æ": "ae", "Œ": "OE", "œ": "oe", "ﬁ": "fi", "ﬂ": "fl"}


def _build():
    table = {}
    for code in range(256):
        c = bytes([code]).decode("mac_roman")
        table[c] = ((code,), (0,))
    for row in _ROWS:
        head = row[0].encode("mac_roman")[0]
        for k, c in enumerate(row):
            table[c] = ((head,), (k,))
    for up in "BDFGHJKLMPQRSTVWXZ":      # "letters not shown are like B b"
        table[up] = ((ord(up),), (0,))
        table[up.lower()] = ((ord(up),), (1,))
    # A ligature is its two letters, then after them: AE < ae < Æ < æ.
    for k, (lig, pair) in enumerate(_LIGATURES.items()):
        prim = tuple(table[x][0][0] for x in pair)
        table[lig] = (prim, (100 + k % 2,) * 2)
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
    international): the rows, then the order within the rows."""
    return _units(text)


def compare(a, b):
    """IUMagString: -1, 0 or 1."""
    ka, kb = sort_key(a), sort_key(b)
    return (ka > kb) - (ka < kb)


def equal(a, b):
    """IUEqualString: the same but for case and accents."""
    return primary_key(a) == primary_key(b)


cmp_key = functools.cmp_to_key(compare)


def _build_base():
    """Each Mac Roman character as find sees it without international: the
    first lowercase character of its row, a ligature as its two letters."""
    base = {}
    for row in _ROWS:
        head = row[0].lower()
        for c in row:
            base[c] = head
    for lig, pair in _LIGATURES.items():
        base[lig] = pair.lower()
    return base


_BASE = _build_base()


def lexical_key(text):
    """The key of HyperTalk's lexical comparison (<, >, <=, >=): the order of
    the Mac's character table (Script Language Guide, chapter 7), but for
    case, as in "A" = "a"."""
    out = []
    for c in str(text).lower():
        try:
            out.append(c.encode("mac_roman")[0])
        except UnicodeEncodeError:
            out.append(0x10000 + ord(c))
    return tuple(out)


def search_fold(text, international=False):
    """text as find compares it, and where each of its characters came from.
    find pays no attention to case or diacritical marks (apple Cømpüter is
    aPPle cOmputer); with international it keeps the marks and the
    diphthongs (Script Language Guide, find; HyperTalk Reference)."""
    out, where = [], []
    for k, c in enumerate(str(text)):
        f = c.lower() if international else _BASE.get(c) or c.lower()
        out.append(f)
        where.extend([k] * len(f))
    return "".join(out), where
