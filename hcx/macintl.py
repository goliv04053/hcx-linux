"""Dates and times as the Mac writes and reads them, without the Linux
locale: the International Utilities' IUDateString and IUTimeString (Inside
Macintosh I, the Intl0Rec and Intl1Rec tables; Inside Macintosh: Text,
appendix B, for lngDateFmt and suppressDay as bit fields) and a reader
after StringToDate and StringToTime (Inside Macintosh: Text, chapter 5).

HyperCard formats with the System's tables. HCX uses the US ones, read
from System 6.0.7's INTL 0 and INTL 1 and checked against HyperCard 2.2:
the short date has no leading zeros and no century ("1/2/3" in 2003),
the long date is "Thursday, January 2, 2003", the time "9:05 AM".

A time value here is a tuple (year, month, day, hour, minute, second,
weekday), weekday 1 for Sunday as in HyperCard's dateItems."""

import re
import time
from collections import namedtuple

MAC_EPOCH = 2082844800          # seconds from 1904 to 1970

Intl0 = namedtuple("Intl0", "date_order short_fmt date_sep time_cycle time_fmt morn eve time_sep "
                            "suffixes")
Intl1 = namedtuple("Intl1", "days months suppress_day long_fmt day_leading0 abbr_len st")

# Intl0 short_fmt bits
DAY_LEADING_Z, MONTH_LEADING_Z, CENTURY = 32, 64, 128
# Intl0 time_fmt bits
SEC_LEADING_Z, MIN_LEADING_Z, HOUR_LEADING_Z = 32, 64, 128

US0 = Intl0(date_order=0, short_fmt=0, date_sep="/", time_cycle=255, time_fmt=96,
            morn=" AM", eve=" PM", time_sep=":", suffixes=("",) * 8)
US1 = Intl1(days=("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"),
            months=("January", "February", "March", "April", "May", "June", "July", "August",
                    "September", "October", "November", "December"),
            suppress_day=0, long_fmt=255, day_leading0=0, abbr_len=3,
            st=("", ", ", " ", ", ", ""))

# the long date's elements (lngDateFmt's 2-bit fields)
_DAY, _WEEK, _MONTH, _YEAR = 0, 1, 2, 3


def _days_from_civil(y, m, d):
    """Days from 1970-01-01 of a proleptic Gregorian date (H. Hinnant)."""
    y -= m <= 2
    era = (y if y >= 0 else y - 399) // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _civil_from_days(z):
    z += 719468
    era = (z if z >= 0 else z - 146096) // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    m = mp + (3 if mp < 10 else -9)
    return y + (m <= 2), m, d


_EPOCH_DAYS = _days_from_civil(1904, 1, 1)


def mac_seconds(y, mo, d, hh=0, mi=0, ss=0):
    """Seconds from 1904 of a time on the clock (no time zone, as on a Mac);
    a month, day, hour, minute or second out of range rolls over."""
    y += (mo - 1) // 12
    mo = (mo - 1) % 12 + 1
    days = _days_from_civil(y, mo, 1) + d - 1 - _EPOCH_DAYS
    return ((days * 24 + hh) * 60 + mi) * 60 + ss


def fields(secs):
    """(year, month, day, hour, minute, second, weekday) of Mac seconds;
    weekday 1 is Sunday."""
    days, rest = divmod(int(secs), 86400)
    y, mo, d = _civil_from_days(days + _EPOCH_DAYS)
    hh, rest = divmod(rest, 3600)
    mi, ss = divmod(rest, 60)
    return (y, mo, d, hh, mi, ss, (days + 5) % 7 + 1)     # 1 Jan 1904 was a Friday


def from_unix(t):
    """Mac seconds of Unix seconds: the local clock's time."""
    lt = time.localtime(t)
    return mac_seconds(lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min, lt.tm_sec)


def to_unix(secs):
    y, mo, d, hh, mi, ss, _w = fields(secs)
    return time.mktime((y, mo, d, hh, mi, ss, 0, 0, -1))


def now():
    """Mac seconds now."""
    return from_unix(time.time())


def _num(n, lead):
    return "%02d" % n if lead else str(n)


def date_string(t, form="short", i0=US0, i1=US1):
    """IUDateString: form "short", "long" or "abbrev"."""
    y, mo, d = t[0], t[1], t[2]
    if form == "short":
        f = i0.short_fmt
        parts = {"m": _num(mo, f & MONTH_LEADING_Z), "d": _num(d, f & DAY_LEADING_Z),
                 "y": str(y) if f & CENTURY else str(y % 100)}
        order = ("mdy", "dmy", "ymd", "myd", "dym", "ydm")[i0.date_order] if i0.date_order < 6 else "mdy"
        return i0.date_sep.join(parts[c] for c in order)
    ab = form != "long"
    days, months = i1.days, i1.months
    if ab and i1.abbr_len:
        days = tuple(x[:i1.abbr_len] for x in days)
        months = tuple(x[:i1.abbr_len] for x in months)
    wd = t[6] if len(t) > 6 else fields(mac_seconds(y, mo, d))[6]
    text = {_DAY: _num(d, i1.day_leading0 == 255), _WEEK: days[wd - 1],
            _MONTH: months[mo - 1], _YEAR: str(y)}
    if i1.long_fmt == 0:
        order = (_WEEK, _DAY, _MONTH, _YEAR)
    elif i1.long_fmt == 255:
        order = (_WEEK, _MONTH, _DAY, _YEAR)
    else:
        order = tuple((i1.long_fmt >> (2 * k)) & 3 for k in range(4))
    sup = i1.suppress_day
    if sup == 0:
        hidden = set()
    elif sup == 255:
        hidden = {_WEEK}
    else:
        hidden = {e for e, bit in ((_DAY, 1), (_WEEK, 2), (_MONTH, 4), (_YEAR, 8)) if sup & bit}
    st = i1.st
    out = st[0]
    for k, e in enumerate(order):
        if e in hidden:
            continue
        out += text[e] + st[k + 1]
    return out


def time_string(t, seconds=False, i0=US0):
    """IUTimeString, with or without the seconds."""
    hh, mi, ss = t[3], t[4], t[5]
    f = i0.time_fmt
    suffix = ""
    if i0.time_cycle in (255, 1):           # 12 hours: 12:00 (255) or 0:00 (1) after midnight
        suffix = i0.morn if hh < 12 else i0.eve
        hh %= 12
        if hh == 0 and i0.time_cycle == 255:
            hh = 12
    out = _num(hh, f & HOUR_LEADING_Z) + i0.time_sep + _num(mi, f & MIN_LEADING_Z)
    if seconds:
        out += i0.time_sep + _num(ss, f & SEC_LEADING_Z)
    return out + suffix


def date_items(t):
    return ",".join(str(x) for x in t[:7])


# reading ----------------------------------------------------------------------
#
# HyperCard 2.2 reads a date and a time with the Script Manager, which this
# follows as measured there: a number alone is seconds; seven numbers with
# commas are dateItems (rolling over: month 13 is January of the next year;
# the weekday is ignored); otherwise any punctuation separates numbers, a
# month name or its first three letters or more stands for the month and
# makes the numbers day then year, a weekday name has to be the date's,
# other words are skipped. Numbers joined by the time separator, or before
# AM or PM, are the time. The other numbers make the date (month, day,
# year in the US order), and those left after it the time. A date that
# doesn't exist (2/29/2003, 13/2/03) is read as a time instead ("13:02:03"
# today). A two-digit year is in this century, but 90 and more in the last
# one in a year ending 0 to 10 and 10 and less in the next one in a year
# ending 90 to 99; a three-digit year is in this millennium.

_NUMBER = re.compile(r"^-?\s*(\d+\.?\d*|\.\d+)$")


def _tokens(v):
    """("n", digits), ("w", lowercased word) and ("s", other character),
    with spaces as ("s", " ") once each run."""
    out = []
    i = 0
    while i < len(v):
        c = v[i]
        if c.isdigit():
            j = i
            while j < len(v) and v[j].isdigit():
                j += 1
            out.append(("n", v[i:j]))
        elif c.isalpha():
            j = i
            while j < len(v) and v[j].isalpha():
                j += 1
            out.append(("w", v[i:j].lower()))
        elif c.isspace():
            j = i
            while j < len(v) and v[j].isspace():
                j += 1
            out.append(("s", " "))
        else:
            j = i + 1
            out.append(("s", c))
        i = j
    return out


def _name(word, names, abbr_len):
    """The index of a month or day name, whole or cut to abbr_len letters
    or more."""
    for k, n in enumerate(names):
        n = n.lower()
        if word == n or (len(word) >= abbr_len and n.startswith(word)):
            return k
    return None


def _year(s, cur):
    y = int(s)
    if y < 100:
        c = cur % 100
        base = cur - c
        if c >= 90 and y <= 10:
            base += 100
        elif c <= 10 and y >= 90:
            base -= 100
        return base + y
    if y < 1000:
        return cur - cur % 1000 + y
    return y


def _days_in(y, mo):
    if mo == 2:
        return 29 if (y % 4 == 0 and y % 100 != 0) or y % 400 == 0 else 28
    return 30 if mo in (4, 6, 9, 11) else 31


def _time(nums, ampm):
    """(hour, minute, second) of up to three numbers, or None."""
    hh, mi, ss = (list(map(int, nums[:3])) + [0, 0])[:3]
    if ampm == "pm" and hh < 12:
        hh += 12
    elif ampm == "am" and hh >= 12:
        hh -= 12
    if hh > 24 or mi > 59 or ss > 59:
        return None
    return hh % 24, mi, ss


def _date(nums, month, wday, today, i0):
    """(year, month, day) of the date's numbers and month name, or None."""
    y, mo, d = today[0], today[1], today[2]
    if month is not None:
        mo, d = month, 1
        if nums:
            d = int(nums[0])
        if len(nums) > 1:
            y = _year(nums[1], today[0])
    else:
        order = ("mdy", "dmy", "ymd", "myd", "dym", "ydm")[i0.date_order] if i0.date_order < 6 else "mdy"
        if len(nums) == 1:
            d = int(nums[0])
        else:
            got = dict(zip(order if len(nums) == 3 else order.replace("y", ""), nums))
            mo, d = int(got["m"]), int(got["d"])
            if "y" in got:
                y = _year(got["y"], today[0])
    if not 1 <= mo <= 12 or not 1 <= d <= _days_in(y, mo):
        return None
    if wday is not None and fields(mac_seconds(y, mo, d))[6] != wday + 1:
        return None
    return y, mo, d


def parse(v, i0=US0, i1=US1, today=None, date_only=False):
    """Mac seconds of a date, a time, both, seconds or dateItems as
    HyperCard reads them; ValueError when it isn't one. What's missing
    comes from today, and a date alone is at midnight. date_only drops
    the time ("convert x from date to ...")."""
    s = str(v).strip()
    if s == "":
        return 0
    if _NUMBER.match(s):
        f = float(s.replace(" ", ""))
        return int(f + 0.5) if f >= 0 else -int(-f + 0.5)
    items = s.split(",")
    if len(items) == 7 and all(x.strip().lstrip("-").isdigit() for x in items):
        y, mo, d, hh, mi, ss = (int(x) for x in items[:6])
        return mac_seconds(y, mo, d, hh, mi, ss)
    if len(items) in (6, 8) and all(x.strip().lstrip("-").isdigit() for x in items):
        raise ValueError(v)
    toks = _tokens(s)
    if today is None:
        today = fields(now())
    month = wday = ampm = None
    for kind, t in toks:
        if kind != "w":
            continue
        if t in ("am", "pm"):
            ampm = t
        elif month is None and _name(t, i1.months, i1.abbr_len) is not None:
            month = _name(t, i1.months, i1.abbr_len) + 1
        elif wday is None and _name(t, i1.days, i1.abbr_len) is not None:
            wday = _name(t, i1.days, i1.abbr_len)
    # the numbers, each marked when it belongs to the time
    nums = [k for k, (kind, _t) in enumerate(toks) if kind == "n"]
    timed = set()
    for a, b in zip(nums, nums[1:]):
        if b == a + 2 and toks[a + 1] == ("s", i0.time_sep):
            timed.update((a, b))
    for k, (kind, t) in enumerate(toks):
        if kind == "w" and t in ("am", "pm"):
            j = k - 1
            if j >= 0 and toks[j] == ("s", " "):
                j -= 1
            chain = []
            while j >= 0 and toks[j][0] == "n":
                chain.append(j)
                if j >= 2 and toks[j - 1] in (("s", i0.time_sep), ("s", ".")) and toks[j - 2][0] == "n":
                    j -= 2
                else:
                    break
            # "1/2/03 PM": the number ends a date, PM is left over
            if chain and not (chain[-1] >= 2 and toks[chain[-1] - 1][0] == "s" and
                              toks[chain[-1] - 1][1] not in (" ", ",") and toks[chain[-1] - 2][0] == "n"):
                timed.update(chain)
    tnums = [toks[k][1] for k in nums if k in timed]
    dnums = [toks[k][1] for k in nums if k not in timed] + tnums[3:]     # 1:2:3:4: day 4
    tnums = tnums[:3]
    if not tnums and not dnums and month is None:
        raise ValueError(v)
    date = None
    if dnums or month is not None:
        date = _date(dnums[:3] if month is None else dnums[:2], month, wday, today, i0)
        if date is not None:
            used = 3 if month is None else 2
            if not tnums:
                tnums = dnums[used:used + 3]
        elif tnums or month is not None:
            raise ValueError(v)
        else:                       # not a date: a time, then a day
            tnums, rest = dnums[:3], dnums[3:4]
            date = _date(rest, None, None, today, i0) if rest else today[:3]
            if date is None or _time(tnums, ampm) is None:
                raise ValueError(v)
    hms = _time(tnums, ampm) if tnums else (0, 0, 0)
    if hms is None:
        if date is not None and dnums:
            hms = (0, 0, 0)         # a date with a bad time: the date
        else:
            date = _date(tnums, None, wday, today, i0)     # 9:05:60 is 9/5/60
            if date is None:
                raise ValueError(v)
            hms = (0, 0, 0)
    if date is None:
        date = today[:3]
    if date_only:
        hms = (0, 0, 0)
    return mac_seconds(*date, *hms)
