"""The part of the Mac Toolbox that externals call, for mac68k.

Each trap is a Python function. OS traps (A0xx) take and return values in
registers; Toolbox traps (A8xx-ABxx) use the Pascal convention: space for
the result first, then the arguments left to right, all on the stack. The
Resource Manager reads the stack's resource chain; drawing traps do
nothing.
Anything else stops the external with Unimplemented, so the log says
exactly what's missing."""

import collections
import os
import struct
import time

from . import sane
from .mac68k import Unimplemented, noErr, memFullErr, nilHandleErr, resNotFound

MAC_EPOCH = 2082844800      # seconds from 1904 to 1970

_OS = {}        # trap number (low byte) -> function(tb, op)
_TB = {}        # trap number (low 10 bits) -> function(tb, op)


def os_trap(*nums):
    def deco(f):
        for n in nums:
            _OS[n & 0xFF] = f
        return f
    return deco


def tb_trap(*nums):
    def deco(f):
        for n in nums:
            _TB[n & 0x3FF] = f
        return f
    return deco


def _ostype(v):
    return v.to_bytes(4, "big").decode("mac_roman")


def _ostype_int(s):
    return int.from_bytes(s.encode("mac_roman", "replace")[:4].ljust(4, b" "), "big")


class Toolbox:
    def __init__(self, m, it):
        self.m = m
        self.it = it
        self.heap = m.heap
        self.res_err = 0
        self.res_changed = set()        # handles of resources with resChanged set
        self.used = collections.Counter()   # trap word -> calls, for tools/xemu/compare.py
        self.res_load = True
        self.cur_res = 1
        self.res_handles = {}       # (file, type, id) -> handle
        self.handle_res = {}        # handle -> (file, type, id, name)
        self.files = self._res_files()
        self.order = sorted(f for f in self.files if f) + [0]     # search order, newest first
        self.t0 = time.monotonic()
        self.log = it.host.log if it is not None else (lambda *_a: None)
        self._screen()
        self._drive_queue()

    def _drive_queue(self):
        """One hard disk in the drive queue (DrvQHdr): drive 1, the drive
        every volume of the File Manager is on. The 4 bytes before an
        element are its flags: not locked, a disk that can't be ejected."""
        m = self.m
        p = self.heap.deref(self.heap.new_handle(4 + 16, clear=True))
        m.wbytes(p, bytes([0, 8, 0, 0]))
        q = p + 4
        m.w16(q + 4, 0)                     # qType
        m.w16(q + 6, 1)                     # dQDrive
        m.w16(q + 8, -33 & 0xFFFF)          # dQRefNum: the SCSI disk driver
        m.w16(q + 10, 0)                    # dQFSID: HFS
        m.w16(0x308, 0)
        m.w32(0x30A, q)                     # qHead
        m.w32(0x30E, q)                     # qTail

    def _screen(self):
        """The main screen: QuickDraw's screenBits and a GDevice, sized
        like the screen HCX reports in `the screenRect`."""
        m = self.m
        try:
            l, t, r, b = (int(v) for v in str(self.it.host.screen_rect()).split(","))
        except Exception:  # noqa: BLE001
            l, t, r, b = 0, 0, 640, 480
        qd = m.r32(m.a(5))
        for i, v in enumerate((t, l, b, r)):
            m.w16(qd - 116 + 2 * i, v)
        pm = self.heap.new_handle(50, clear=True)
        p = self.heap.deref(pm)
        m.w32(p, 0x00E80000)                # baseAddr
        m.w16(p + 4, 0x8000 | ((r - l) & 0x3FFF))
        for i, v in enumerate((t, l, b, r)):
            m.w16(p + 6 + 2 * i, v)         # bounds
        m.w16(p + 32, 16)                   # pixelSize: thousands of colours, the depth
        m.w16(p + 30, 16)                   # pixelType: RGBDirect   HCX's GetDepth gives
        m.w16(p + 34, 3)                    # cmpCount
        m.w16(p + 36, 5)                    # cmpSize
        gd = self.heap.new_handle(62, clear=True)
        g = self.heap.deref(gd)
        m.w16(g + 4, 2)                     # gdType: directType
        m.w32(g + 42, 132)                  # gdMode (a long): the 16-bit mode
        m.w32(g + 22, pm)                   # gdPMap
        for i, v in enumerate((t, l, b, r)):
            m.w16(g + 34 + 2 * i, v)        # gdRect
        m.w16(g + 20, 0x3C00 | 0x8000 | 1)  # gdFlags: main screen, active, screen device, colour
        m.w32(g + 30, 0)                    # gdNextGD
        self.gdevice = gd
        rgn = self.heap.new_handle(10, clear=True)
        r_p = self.heap.deref(rgn)
        m.w16(r_p, 10)                      # the desktop: the screen below the menu bar
        for i, v in enumerate((t + 20, l, b, r)):
            m.w16(r_p + 2 + 2 * i, v)
        m.w32(0x9EE, rgn)                   # GrayRgn
        m.w16(0xBAA, 20)                    # MBarHeight
        m.w32(0x8A4, gd)                    # MainDevice
        m.w32(0x8A8, gd)                    # DeviceList
        m.w32(0xCC8, gd)                    # TheGDevice

    def _res_files(self):
        """refNum -> list of (type, id, name, data): 1 = the stack, then the
        stacks in use; 0 = System (empty)."""
        files = {0: []}
        try:
            chain = self.it.host.resource_chain() if self.it is not None else []
        except Exception:  # noqa: BLE001
            chain = []
        for i, res in enumerate(chain):
            files[i + 1] = list(res)
        if 1 not in files:
            files[1] = []
        return files

    def register_code(self, h, kind, name):
        self.handle_res[h] = (1, kind, 0, name)

    # -- dispatch ---------------------------------------------------------------------------------
    def trap(self, m, op):
        self.used[op & 0xFBFF if op & 0x0800 else op] += 1
        if op & 0x0800:
            f = _TB.get(op & 0x3FF)
        else:
            f = _OS.get(op & 0xFF)
        if f is None:
            raise Unimplemented("trap %04X" % op)
        f(self, op)

    # -- Pascal helpers -------------------------------------------------------------------------
    def ret16(self, v):
        self.m.w16(self.m.sp, v & 0xFFFF)

    def ret32(self, v):
        self.m.w32(self.m.sp, v & 0xFFFFFFFF)

    def ret_bool(self, b):
        self.m.w16(self.m.sp, 0x0100 if b else 0)

    def ticks(self):
        return int((time.monotonic() - self.t0) * 60)

    # -- resources ------------------------------------------------------------------------------
    def search_files(self, one):
        if one:
            return [self.cur_res]
        if self.cur_res not in self.order:
            return [0]
        return self.order[self.order.index(self.cur_res):]

    def open_res_file(self, res):
        """Adds an opened file's resources in front of the chain; its refNum."""
        ref = max(self.files) + 1
        while ref in (2, 3):        # keep clear of the stacks HyperCard has in use
            ref += 1
        ref = max(ref, 100)
        self.files[ref] = list(res)
        self.order.insert(0, ref)
        self.cur_res = ref
        return ref

    def find_res(self, rtype, rid=None, name=None, one=False):
        for f in self.search_files(one):
            for r in self.files.get(f, []):
                if r[0] == rtype and ((rid is not None and r[1] == rid) or
                                      (name is not None and r[2].lower() == name.lower())):
                    return f, r
        return None, None

    def res_handle(self, f, r):
        key = (f, r[0], r[1])
        h = self.res_handles.get(key)
        if h and self.heap.is_handle(h):
            return h
        if self.res_load:
            h = self.heap.new_handle(len(r[3]), data=r[3])
        else:
            h = self.heap.new_empty_handle()
        if not h:
            self.res_err = memFullErr
            return 0
        self.heap.set_flags(h, 0x20)
        self.res_handles[key] = h
        self.handle_res[h] = (f, r[0], r[1], r[2])
        return h

    def get_resource(self, rtype, rid=None, name=None, one=False):
        f, r = self.find_res(rtype, rid, name, one)
        if r is None:
            # a type that no open file has: NIL, but noErr (Inside Macintosh I, GetResource)
            known = any(x[0] == rtype for fs in self.files.values() for x in fs)
            self.res_err = resNotFound if known else noErr
            return 0
        self.res_err = noErr
        return self.res_handle(f, r)

    def all_files(self):
        """Every open resource file, newest first: what GetIndResource and
        CountResources look at, whatever UseResFile chose."""
        return [f for f in self.order if f in self.files] + [f for f in self.files if f not in self.order]

    def indexed(self, rtype, index, one):
        n = 0
        for f in (self.search_files(True) if one else self.all_files()):
            for r in self.files.get(f, []):
                if r[0] == rtype:
                    n += 1
                    if n == index:
                        return f, r
        return None, None


# -- Memory Manager (OS traps) ----------------------------------------------------------------------

def _clear(op):
    return bool(op & 0x0200)


@os_trap(0xA11E)
def _new_ptr(tb, op):
    p = tb.heap.new_ptr(tb.m.d(0), clear=_clear(op))
    tb.m.set_a(0, p)
    err = noErr if p else memFullErr
    tb.m.set_d(0, err)
    tb.m.set_mem_err(err)


@os_trap(0xA01F)
def _dispose_ptr(tb, op):
    tb.heap.dispose_ptr(tb.m.a(0))
    tb.m.set_d(0, 0)
    tb.m.set_mem_err(0)


@os_trap(0xA020)
def _set_ptr_size(tb, op):
    err = tb.heap.set_ptr_size(tb.m.a(0), tb.m.d(0))
    tb.m.set_d(0, err)
    tb.m.set_mem_err(err)


@os_trap(0xA021)
def _get_ptr_size(tb, op):
    n = tb.heap.ptr_size.get(tb.m.a(0) & 0xFFFFFF)
    tb.m.set_d(0, n if n is not None else nilHandleErr)
    tb.m.set_mem_err(0 if n is not None else nilHandleErr)


@os_trap(0xA122)
def _new_handle(tb, op):
    h = tb.heap.new_handle(tb.m.d(0), clear=_clear(op))
    tb.m.set_a(0, h)
    err = noErr if h else memFullErr
    tb.m.set_d(0, err)
    tb.m.set_mem_err(err)


@os_trap(0xA166)
def _new_empty_handle(tb, op):
    h = tb.heap.new_empty_handle()
    tb.m.set_a(0, h)
    tb.m.set_d(0, 0 if h else memFullErr)
    tb.m.set_mem_err(0 if h else memFullErr)


@os_trap(0xA023)
def _dispose_handle(tb, op):
    h = tb.m.a(0)
    tb.handle_res.pop(h & 0xFFFFFF, None)
    err = tb.heap.dispose(h)
    tb.m.set_d(0, err)
    tb.m.set_mem_err(err)


@os_trap(0xA024)
def _set_handle_size(tb, op):
    err = tb.heap.set_size(tb.m.a(0), tb.m.d(0))
    tb.m.set_d(0, err)
    tb.m.set_mem_err(err)


@os_trap(0xA025)
def _get_handle_size(tb, op):
    n = tb.heap.size(tb.m.a(0))
    tb.m.set_d(0, n if n >= 0 else nilHandleErr)
    tb.m.set_mem_err(0 if n >= 0 else nilHandleErr)


@os_trap(0xA027)
def _realloc_handle(tb, op):
    h = tb.m.a(0)
    err = tb.heap.set_size(h, tb.m.d(0))
    tb.m.set_d(0, err)
    tb.m.set_mem_err(err)


@os_trap(0xA02B)
def _empty_handle(tb, op):
    h = tb.m.a(0) & 0xFFFFFF
    if tb.heap.is_handle(h):
        a = tb.heap.deref(h)
        if a:
            tb.heap._release(a)
        tb.m.w32(h, 0)
        tb.heap.handles[h][0] = 0
    tb.m.set_d(0, 0)
    tb.m.set_mem_err(0)


@os_trap(0xA128)
def _recover_handle(tb, op):
    h = tb.heap.recover(tb.m.a(0))
    tb.m.set_a(0, h)
    tb.m.set_mem_err(0 if h else nilHandleErr)


def _set_flag(tb, mask, on):
    h = tb.m.a(0)
    if tb.heap.is_handle(h):
        f = tb.heap.flags(h)
        tb.heap.set_flags(h, (f | mask) if on else (f & ~mask))
        err = 0
    else:
        err = nilHandleErr
    tb.m.set_d(0, err)
    tb.m.set_mem_err(err)


@os_trap(0xA029)
def _hlock(tb, op):
    _set_flag(tb, 0x80, True)


@os_trap(0xA02A)
def _hunlock(tb, op):
    _set_flag(tb, 0x80, False)


@os_trap(0xA049)
def _hpurge(tb, op):
    _set_flag(tb, 0x40, True)


@os_trap(0xA04A)
def _hnopurge(tb, op):
    _set_flag(tb, 0x40, False)


@os_trap(0xA067)
def _hset_rbit(tb, op):
    _set_flag(tb, 0x20, True)


@os_trap(0xA068)
def _hclr_rbit(tb, op):
    _set_flag(tb, 0x20, False)


@os_trap(0xA069)
def _hget_state(tb, op):
    h = tb.m.a(0)
    tb.m.set_d(0, tb.heap.flags(h) if tb.heap.is_handle(h) else nilHandleErr)
    tb.m.set_mem_err(0)


@os_trap(0xA06A)
def _hset_state(tb, op):
    h = tb.m.a(0)
    if tb.heap.is_handle(h):
        tb.heap.set_flags(h, tb.m.d(0))
    tb.m.set_d(0, 0)
    tb.m.set_mem_err(0)


@os_trap(0xA064, 0xA04C, 0xA04D, 0xA04E, 0xA036, 0xA063, 0xA02C, 0xA02D, 0xA057, 0xA04B, 0xA040)
def _mem_noop(tb, op):
    """MoveHHi, CompactMem, ResrvMem, PurgeMem, MoreMasters, MaxApplZone and
    friends: nothing to do in this heap."""
    if op & 0xFF == 0x4C:       # CompactMem returns the largest free block
        tb.m.set_d(0, tb.heap.max_block())
    else:
        tb.m.set_d(0, 0)
    tb.m.set_mem_err(0)


@os_trap(0xA01C)
def _free_mem(tb, op):
    tb.m.set_d(0, tb.heap.free_bytes())


@os_trap(0xA032)
def _flush_events(tb, op):
    tb.m.set_d(0, 0)


@os_trap(0xA061)
def _max_block(tb, op):
    tb.m.set_d(0, tb.heap.max_block())


@os_trap(0xA01D)
def _max_mem(tb, op):
    tb.m.set_d(0, tb.heap.max_block())
    tb.m.set_a(0, 0)


@os_trap(0xA062)
def _purge_space(tb, op):
    tb.m.set_d(0, tb.heap.free_bytes())
    tb.m.set_a(0, tb.heap.max_block())


@os_trap(0xA065)
def _stack_space(tb, op):
    tb.m.set_d(0, 0x8000)


@os_trap(0xA01A)
def _get_zone(tb, op):
    tb.m.set_a(0, tb.m.r32(0x118))
    tb.m.set_d(0, 0)


@os_trap(0xA01B)
def _set_zone(tb, op):
    tb.m.set_d(0, 0)


@os_trap(0xA126, 0xA048)
def _handle_zone(tb, op):
    tb.m.set_a(0, tb.m.r32(0x118))
    tb.m.set_d(0, 0)


@os_trap(0xA02E)
def _block_move(tb, op):
    src, dst, n = tb.m.a(0), tb.m.a(1), tb.m.d(0)
    if 0 < n < 1 << 24:
        tb.m.wbytes(dst, tb.m.rbytes(src, n))
    tb.m.set_d(0, 0)


@os_trap(0xA055)
def _strip_address(tb, op):
    tb.m.set_d(0, tb.m.d(0) & 0xFFFFFF)


# Memory Manager utilities with Toolbox numbers but register arguments

@tb_trap(0xA9E1)
def _hand_to_hand(tb, op):
    h = tb.m.a(0)
    if not tb.heap.is_handle(h):
        tb.m.set_d(0, nilHandleErr)
        return
    data = tb.heap.handle_data(h)
    n = tb.heap.new_handle(len(data), data=data)
    tb.m.set_a(0, n)
    tb.m.set_d(0, 0 if n else memFullErr)


@tb_trap(0xA9E3)
def _ptr_to_hand(tb, op):
    data = tb.m.rbytes(tb.m.a(0), tb.m.d(0))
    n = tb.heap.new_handle(len(data), data=data)
    tb.m.set_a(0, n)
    tb.m.set_d(0, 0 if n else memFullErr)


@tb_trap(0xA9E2)
def _ptr_to_xhand(tb, op):
    data = tb.m.rbytes(tb.m.a(0), tb.m.d(0))
    h = tb.m.a(1)
    err = tb.heap.set_size(h, len(data))
    if not err:
        tb.m.wbytes(tb.heap.deref(h), data)
    tb.m.set_a(0, h)
    tb.m.set_d(0, err)


@tb_trap(0xA9E4)
def _hand_and_hand(tb, op):
    src, dst = tb.m.a(0), tb.m.a(1)
    data = tb.heap.handle_data(src)
    n = tb.heap.size(dst)
    err = tb.heap.set_size(dst, n + len(data))
    if not err:
        tb.m.wbytes(tb.heap.deref(dst) + n, data)
    tb.m.set_a(0, dst)
    tb.m.set_d(0, err)


@tb_trap(0xA9EF)
def _ptr_and_hand(tb, op):
    data = tb.m.rbytes(tb.m.a(0), tb.m.d(0))
    dst = tb.m.a(1)
    n = tb.heap.size(dst)
    err = tb.heap.set_size(dst, n + len(data))
    if not err:
        tb.m.wbytes(tb.heap.deref(dst) + n, data)
    tb.m.set_a(0, dst)
    tb.m.set_d(0, err)


@tb_trap(0xA9E0)
def _munger(tb, op):
    """Munger(h, offset, ptr1, len1, ptr2, len2): find ptr1 in the handle
    from offset and replace it by ptr2 (or just find, if ptr2 is nil)."""
    m = tb.m
    len2, ptr2, len1, ptr1, offset, h = (m.pops32(), m.pop32(), m.pops32(), m.pop32(), m.pop32(), m.pop32())
    data = tb.heap.handle_data(h)
    if ptr1 == 0:
        start = offset
        end = len(data) if len1 < 0 else min(len(data), offset + len1)
    else:
        pat = m.rbytes(ptr1, len1)
        i = data.find(pat, offset)
        if i < 0:
            tb.ret32(-1)
            return
        start, end = i, i + len1
    if ptr2 == 0:
        tb.ret32(start)
        return
    new = data[:start] + m.rbytes(ptr2, max(0, len2)) + data[end:]
    if tb.heap.set_size(h, len(new)):
        tb.ret32(-1)
        return
    m.wbytes(tb.heap.deref(h), new)
    tb.ret32(start + max(0, len2))


# -- strings, dates, time -------------------------------------------------------------------------

def _fold(b, case, marks):
    s = b.decode("mac_roman", "replace")
    if not case:
        s = s.upper()
    if not marks:
        import unicodedata
        s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    return s


@os_trap(0xA03C)
def _cmp_string(tb, op):
    m = tb.m
    d0 = m.d(0)
    a = m.rbytes(m.a(0), d0 >> 16)
    b = m.rbytes(m.a(1), d0 & 0xFFFF)
    case, marks = bool(op & 0x0400), not (op & 0x0200)
    m.set_d(0, 0 if _fold(a, case, marks) == _fold(b, case, marks) else 1)


@os_trap(0xA050)
def _rel_string(tb, op):
    m = tb.m
    d0 = m.d(0)
    a = _fold(m.rbytes(m.a(0), d0 >> 16), bool(op & 0x0400), not (op & 0x0200))
    b = _fold(m.rbytes(m.a(1), d0 & 0xFFFF), bool(op & 0x0400), not (op & 0x0200))
    m.set_d(0, (a > b) - (a < b))


@os_trap(0xA054)
def _upr_string(tb, op):
    m = tb.m
    p, n = m.a(0), m.d(0) & 0xFFFF
    s = _fold(m.rbytes(p, n), False, not (op & 0x0200))
    m.wbytes(p, s.encode("mac_roman", "replace")[:n].ljust(n))


@os_trap(0xA039)
def _read_date_time(tb, op):
    secs = int(time.time() - time.timezone + (3600 if time.localtime().tm_isdst else 0)) + MAC_EPOCH
    tb.m.w32(tb.m.a(0), secs)
    tb.m.w32(0x20C, secs)
    tb.m.set_d(0, 0)


@tb_trap(0xA9C6)
def _secs2date(tb, op):
    m = tb.m
    t = time.gmtime(m.d(0) - MAC_EPOCH)
    p = m.a(0)
    for i, v in enumerate((t.tm_year, t.tm_mon, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec, (t.tm_wday + 1) % 7 + 1)):
        m.w16(p + 2 * i, v)


@tb_trap(0xA9C7)
def _date2secs(tb, op):
    import calendar
    m = tb.m
    p = m.a(0)
    y, mo, d, h, mi, s = (m.r16(p + 2 * i) for i in range(6))
    try:
        secs = calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0)) + MAC_EPOCH
    except (ValueError, OverflowError):
        secs = 0
    m.set_d(0, secs)


@tb_trap(0xA975)
def _tick_count(tb, op):
    tb.ret32(tb.ticks())


@os_trap(0xA03B)
def _delay(tb, op):
    n = tb.m.a(0)
    time.sleep(min(n, 600) / 60.0)
    tb.m.set_d(0, tb.ticks())


@tb_trap(0xA9C8)
def _sys_beep(tb, op):
    tb.m.pop16()
    try:
        tb.it.host.beep()
    except Exception:  # noqa: BLE001
        pass


@tb_trap(0xA9EE)
def _pack7(tb, op):
    m = tb.m
    sel = m.pop16()
    if sel == 0:            # NumToString(D0, A0)
        v = m.d(0)
        m.wpstr(m.a(0), str(v - (1 << 32) if v & 0x80000000 else v).encode())
    elif sel == 1:          # StringToNum(A0) -> D0
        s = m.pstr(m.a(0)).decode("mac_roman", "replace").strip()
        neg = s.startswith("-")
        s = s.lstrip("+-")
        n = 0
        for c in s:
            if c.isdigit():
                n = n * 10 + int(c)
        m.set_d(0, -n if neg else n)
    elif sel in (2, 4):     # PStr2Dec / CStr2Dec
        sane.pack7(tb, sel)
    else:
        raise Unimplemented("Pack7 selector %d" % sel)


# -- environment ------------------------------------------------------------------------------------

def _implemented(tool, n):
    return n in (_TB if tool else _OS)


@os_trap(0xA146, 0xA346, 0xA746)
def _get_trap_address(tb, op):
    """GetTrapAddress / GetOSTrapAddress / GetToolTrapAddress: the address of
    a small glue (trap word, RTS), or of _Unimplemented for traps HCX
    doesn't have, so the external's own "is this trap there?" test works."""
    from .mac68k import TOOL_GLUE, OS_GLUE
    n = tb.m.d(0) & 0xFFFF
    if op & 0x0200:
        tool = bool(op & 0x0400)
    else:
        tool = bool(n & 0x0800) or not ((n & 0x1FF) < 0x50 or (n & 0x1FF) in (0x54, 0x57))
    num = n & (0x3FF if tool else 0xFF)
    if not _implemented(tool, num):
        tool, num = True, 0x09F
    tb.m.set_a(0, (TOOL_GLUE + 4 * num) if tool else (OS_GLUE + 4 * num))
    tb.m.set_d(0, 0)


@os_trap(0xA047, 0xA247, 0xA647)
def _set_trap_address(tb, op):
    tb.log("XCMD tried to patch trap %04X; ignored" % (tb.m.d(0) & 0xFFFF))
    tb.m.set_d(0, 0)


@tb_trap(0xA89F)
def _unimplemented_trap(tb, op):
    raise Unimplemented("_Unimplemented")


@os_trap(0xA090)
def _sys_environs(tb, op):
    m = tb.m
    p = m.a(0)
    m.w16(p, 2)                 # environsVersion
    m.w16(p + 2, 9)             # machineType: Mac IIx
    m.w16(p + 4, 0x0755)        # systemVersion
    m.w16(p + 6, 3)             # processor: 68020
    m.w8(p + 8, 1)              # hasFPU
    m.w8(p + 9, 1)              # hasColorQD
    m.w16(p + 10, 2)            # keyBoardType
    m.w16(p + 12, 1)            # atDrvrVersNum
    m.w16(p + 14, 0)            # sysVRefNum
    m.set_d(0, 0)


# -- bit operations: bit 0 is the high bit of the first byte -------------------------------------

@tb_trap(0xA85D, 0xA85E, 0xA85F)
def _bit_tst_set_clr(tb, op):
    m = tb.m
    n = m.pops32()
    p = m.pop32() + (n >> 3)
    mask = 0x80 >> (n & 7)
    if op & 0x3FF == 0x05D:
        tb.ret_bool(m.r8(p) & mask)
    elif op & 0x3FF == 0x05E:
        m.w8(p, m.r8(p) | mask)
    else:
        m.w8(p, m.r8(p) & ~mask & 0xFF)


@tb_trap(0xA858, 0xA859, 0xA85B)
def _bit_and_xor_or(tb, op):
    m = tb.m
    b, a = m.pop32(), m.pop32()
    k = op & 0x3FF
    tb.ret32(a & b if k == 0x058 else a ^ b if k == 0x059 else a | b)


@tb_trap(0xA85A)
def _bit_not(tb, op):
    tb.ret32(~tb.m.pop32())


@tb_trap(0xA85C)
def _bit_shift(tb, op):
    m = tb.m
    count = m.pops16()
    v = m.pop32()
    tb.ret32((v << count) if count >= 0 else (v >> -count))


def _sf_choose(tb, kind, prompt, default, types):
    """Asks HCX's host for a file, as the natives do (host.choose_file);
    returns (path on disk, vRefNum, dirID, name) or None if cancelled."""
    from hcx import xcmds
    from hcx.hthost import mac_to_local
    from . import filemgr
    host = tb.it.host if tb.it is not None else None
    if host is None:
        return None
    pats = None if types is None else xcmds._patterns(types)
    r = host.choose_file(kind, prompt, default, pats)
    if not r:
        return None
    fm = filemgr._fm(tb)
    path = os.path.realpath(mac_to_local(r))
    if not fm.inside(path):
        return None
    vref = fm.vol_of(path)
    folder = os.path.dirname(path)
    return path, vref, fm.dir_id(vref, folder), os.path.basename(path)


def _sf_pstr(m, p):
    from .xcmdrun import from_mac
    return from_mac(m.pstr(p)) if p else ""


def _sf_types(m, num, p):
    if num < 0:
        return None
    return [m.rbytes(p + 4 * i, 4).decode("latin-1") for i in range(num)]


@tb_trap(0xA9EA)
def _pack3(tb, op):
    """Standard File, through HCX's own file dialog (host.choose_file,
    which in tools/xemu/compare.py takes the case's replies). A folder
    becomes a working directory in the old SFReply, as on the Mac."""
    from . import filemgr
    from .xcmdrun import to_mac
    m = tb.m
    sel = m.pop16()
    if sel in (1, 2, 3, 4):     # SFPutFile, SFGetFile, SFPPutFile, SFPGetFile
        if sel in (3, 4):
            m.pop32()           # dlgHook / filterProc
            m.pop16()           # dlgID
        reply = m.pop32()
        m.pop32()               # dlgHook (put) / dlgHook (get)
        if sel in (2, 4):
            types = _sf_types(m, *reversed((m.pop32(), m.pops16())))
            m.pop32()           # fileFilter
            prompt = _sf_pstr(m, m.pop32())
            default = ""
        else:
            orig = m.pop32()
            prompt = _sf_pstr(m, m.pop32())
            default, types = _sf_pstr(m, orig), None
        m.pop32()               # where
        got = _sf_choose(tb, "file" if sel in (2, 4) else "save", prompt, default, types)
        m.wbytes(reply, bytes(74))
        if got:
            path, vref, dirid, name = got
            fm = filemgr._fm(tb)
            m.w8(reply, 1)
            if sel in (2, 4) and os.path.exists(path):
                m.wbytes(reply + 2, fm.get_finfo(path)[0])
            m.w16(reply + 6, filemgr._new_wd(fm, vref, dirid))
            raw = to_mac(name)[:63]
            m.w8(reply + 10, len(raw))
            m.wbytes(reply + 11, raw)
            m.w16(0x214, -vref & 0xFFFF)        # SFSaveDisk
            m.w32(0x398, dirid)                 # CurDirStore
        return
    if sel in (5, 6):           # StandardPutFile, StandardGetFile
        reply = m.pop32()
        if sel == 6:
            types = _sf_types(m, *reversed((m.pop32(), m.pops16())))
            m.pop32()           # fileFilter
            prompt = default = ""
        else:
            dflt = m.pop32()
            prompt = _sf_pstr(m, m.pop32())
            default, types = _sf_pstr(m, dflt), None
        got = _sf_choose(tb, "file" if sel == 6 else "save", prompt, default, types)
        m.wbytes(reply, bytes(88))
        if got:
            path, vref, dirid, name = got
            fm = filemgr._fm(tb)
            m.w8(reply, 1)
            m.w8(reply + 1, 1 if sel == 5 and os.path.exists(path) else 0)
            if os.path.exists(path):
                m.wbytes(reply + 2, fm.get_finfo(path)[0])
            m.w16(reply + 6, vref)
            m.w32(reply + 8, dirid)
            raw = to_mac(name)[:63]
            m.w8(reply + 12, len(raw))
            m.wbytes(reply + 13, raw)
            m.w16(0x214, -vref & 0xFFFF)
            m.w32(0x398, dirid)
        return
    raise Unimplemented("Pack3 selector %d" % sel)


@tb_trap(0xA815)
def _scsi_dispatch(tb, op):
    """The SCSI Manager of a Mac with nothing on its SCSI bus: selecting
    any device fails with scCommErr."""
    m = tb.m
    sel = m.pop16()
    if sel in (0, 1):           # SCSIReset, SCSIGet
        tb.ret16(0)
    elif sel in (2, 11):        # SCSISelect / SCSISelAtn(targetID)
        m.pop16()
        tb.ret16(2)
    elif sel == 10:             # SCSIStat
        tb.ret16(0)
    else:
        raise Unimplemented("SCSIDispatch selector %d" % sel)


@tb_trap(0xAAA2)
def _palette_dispatch(tb, op):
    """HasDepth(gd, depth, whichFlags, flags): the screen takes every depth
    from 1 to 32 bits, colour or grey; the answer is the mode's number."""
    m = tb.m
    sel = m.d(0) & 0xFFFF
    if sel & 0xFF == 0x14:     # HasDepth (0x0A14; early glue passes 0x0014)
        m.pop16()
        m.pop16()
        depth = m.pop16()
        m.pop32()
        modes = {1: 128, 2: 129, 4: 130, 8: 131, 16: 132, 32: 133}
        tb.ret16(modes.get(depth, 0))
    else:
        raise Unimplemented("PaletteDispatch selector %04X" % sel)


_GESTALT = {
    "sysv": 0x0755, "qd  ": 0x0230, "proc": 3, "fpu ": 1, "mmu ": 2, "ram ": 64 << 20,
    "lram": 64 << 20, "vm  ": 0, "addr": 0, "tabl": 0, "font": 0, "fs  ": 3, "hfs ": 1,
    "evnt": 0, "sysa": 1, "cput": 2, "mach": 9, "kbd ": 2, "ppc ": 0, "alis": 1, "fold": 1,
    "drag": 0, "appr": 0, "dict": 0, "edtn": 0, "help": 1, "icmp": 0, "qtim": 0,
}


@os_trap(0xA1AD)
def _gestalt(tb, op):
    m = tb.m
    sel = _ostype(m.d(0))
    if sel in _GESTALT:
        m.set_a(0, _GESTALT[sel])
        m.set_d(0, 0)
    else:
        m.set_a(0, 0)
        m.set_d(0, -5551 & 0xFFFFFFFF)      # gestaltUndefSelectorErr


@os_trap(0xA198)
def _hw_priv(tb, op):
    tb.m.set_d(0, 0)


# -- Resource Manager -------------------------------------------------------------------------------

@tb_trap(0xA9A0)
def _get_resource(tb, op):
    m = tb.m
    rid = m.pops16()
    rtype = _ostype(m.pop32())
    tb.ret32(tb.get_resource(rtype, rid=rid))


@tb_trap(0xA9BC)
def _get_picture(tb, op):
    rid = tb.m.pops16()
    tb.ret32(tb.get_resource("PICT", rid=rid))


@tb_trap(0xA81F)
def _get1_resource(tb, op):
    m = tb.m
    rid = m.pops16()
    rtype = _ostype(m.pop32())
    tb.ret32(tb.get_resource(rtype, rid=rid, one=True))


@tb_trap(0xA9A1)
def _get_named_resource(tb, op):
    m = tb.m
    name = m.pstr(m.pop32()).decode("mac_roman", "replace")
    rtype = _ostype(m.pop32())
    tb.ret32(tb.get_resource(rtype, name=name))


@tb_trap(0xA820)
def _get1_named_resource(tb, op):
    m = tb.m
    name = m.pstr(m.pop32()).decode("mac_roman", "replace")
    rtype = _ostype(m.pop32())
    tb.ret32(tb.get_resource(rtype, name=name, one=True))


@tb_trap(0xA80C)
def _rget_resource(tb, op):
    _get_resource(tb, op)


@tb_trap(0xA99D)
def _get_ind_resource(tb, op):
    m = tb.m
    idx = m.pops16()
    rtype = _ostype(m.pop32())
    f, r = tb.indexed(rtype, idx, False)
    tb.res_err = noErr if r else resNotFound     # also for an index <= 0 (More Macintosh Toolbox)
    tb.ret32(tb.res_handle(f, r) if r else 0)


@tb_trap(0xA80E)
def _get1_ind_resource(tb, op):
    m = tb.m
    idx = m.pops16()
    rtype = _ostype(m.pop32())
    f, r = tb.indexed(rtype, idx, True)
    tb.res_err = noErr if r else resNotFound
    tb.ret32(tb.res_handle(f, r) if r else 0)


@tb_trap(0xA99C)
def _count_resources(tb, op):
    rtype = _ostype(tb.m.pop32())
    tb.ret16(sum(1 for f in tb.all_files() for r in tb.files.get(f, []) if r[0] == rtype))


@tb_trap(0xA80D)
def _count1_resources(tb, op):
    rtype = _ostype(tb.m.pop32())
    tb.ret16(sum(1 for r in tb.files.get(tb.cur_res, []) if r[0] == rtype))


def _types(tb, one):
    out = []
    for f in (tb.search_files(True) if one else tb.all_files()):
        for r in tb.files.get(f, []):
            if r[0] not in out:
                out.append(r[0])
    return out


@tb_trap(0xA99E)
def _count_types(tb, op):
    tb.ret16(len(_types(tb, False)))


@tb_trap(0xA81C)
def _count1_types(tb, op):
    tb.ret16(len(_types(tb, True)))


@tb_trap(0xA99F)
def _get_ind_type(tb, op):
    m = tb.m
    idx = m.pops16()
    p = m.pop32()
    t = _types(tb, False)
    m.w32(p, _ostype_int(t[idx - 1]) if 0 < idx <= len(t) else 0)


@tb_trap(0xA80F)
def _get1_ind_type(tb, op):
    m = tb.m
    idx = m.pops16()
    p = m.pop32()
    t = _types(tb, True)
    m.w32(p, _ostype_int(t[idx - 1]) if 0 < idx <= len(t) else 0)


@tb_trap(0xA9A3)
def _release_resource(tb, op):
    h = tb.m.pop32() & 0xFFFFFF
    info = tb.handle_res.get(h)
    if info and h not in tb.res_changed:    # a changed resource stays (noErr all the same)
        del tb.handle_res[h]
        tb.res_handles.pop(info[:3], None)
        tb.heap.dispose(h)
    tb.res_err = noErr if info else resNotFound


@tb_trap(0xA992)
def _detach_resource(tb, op):
    h = tb.m.pop32() & 0xFFFFFF
    info = tb.handle_res.get(h)
    if info and h not in tb.res_changed:
        del tb.handle_res[h]
        tb.res_handles.pop(info[:3], None)
        tb.heap.set_flags(h, tb.heap.flags(h) & ~0x20)
    tb.res_err = noErr if info else resNotFound


@tb_trap(0xA9A2)
def _load_resource(tb, op):
    h = tb.m.pop32() & 0xFFFFFF
    info = tb.handle_res.get(h)
    if info and not tb.heap.deref(h):
        f, rtype, rid, _n = info
        for r in tb.files.get(f, []):
            if r[0] == rtype and r[1] == rid:
                tb.heap.set_size(h, len(r[3]))
                tb.m.wbytes(tb.heap.deref(h), r[3])
    tb.res_err = noErr if info else resNotFound


@tb_trap(0xA997, 0xA9C4, 0xA81A)
def _open_res_file(tb, op):
    """OpenResFile, OpenRFPerm and HOpenResFile. A file of the sandbox has
    the resource fork HCX reads for it (a "name.rsrc" file next to it, see
    hcx.macfiles); without one, opening fails like for an empty fork
    (eofErr), or with fnfErr when there is no such file."""
    from . import filemgr
    m = tb.m
    k = op & 0x3FF
    dirid, vref = 0, 0
    if k == 0x1C4:          # OpenRFPerm(name, vRefNum, permission)
        m.pop16()
        vref = m.pops16()
        name_p = m.pop32()
    elif k == 0x01A:        # HOpenResFile(vRefNum, dirID, name, permission)
        m.pop16()
        name_p = m.pop32()
        dirid = m.pop32()
        vref = m.pops16()
    else:
        name_p = m.pop32()
    fm = filemgr._fm(tb)
    err, path, _v = fm.resolve(vref, dirid, m.pstr(name_p))
    if not err and os.path.isfile(path):
        from hcx.macfiles import _sidecar_rsrc
        from hcx.resources import parse_resource_fork
        fork = _sidecar_rsrc(path)
        res = parse_resource_fork(fork)
        if res or len(fork) >= 256:     # an empty map (CreateResFile) opens too
            for ref, entries in tb.files.items():       # already open: the same refNum
                if ref >= 100 and getattr(tb, "res_paths", {}).get(ref) == path:
                    tb.res_err = noErr      # its refNum, but it doesn't become the current file
                    return tb.ret16(ref)
            ref = tb.open_res_file(res)
            tb.res_paths = getattr(tb, "res_paths", {})
            tb.res_paths[ref] = path
            tb.res_err = noErr
            return tb.ret16(ref)
    tb.res_err = err or (-39 if os.path.isfile(path) else filemgr.fnfErr)
    tb.ret16(-1)


@tb_trap(0xA9B1, 0xA81B)
def _create_res_file(tb, op):
    """CreateResFile(name) and HCreateResFile(vRefNum, dirID, name): an
    empty resource fork, creating the file when there's none."""
    from . import filemgr
    from hcx.macfiles import _sidecar_rsrc
    from hcx.resources import build_resource_fork
    m = tb.m
    dirid, vref = 0, 0
    name_p = m.pop32()
    if op & 0x3FF == 0x01B:
        dirid = m.pop32()
        vref = m.pops16()
    fm = filemgr._fm(tb)
    err, path, _v = fm.resolve(vref, dirid, m.pstr(name_p))
    if err:
        tb.res_err = err
        return
    if os.path.isdir(path):
        tb.res_err = -48            # dupFNErr
        return
    if _sidecar_rsrc(path):
        tb.res_err = -48
        return
    try:
        if not os.path.exists(path):
            open(path, "wb").close()
            fm.set_finfo(path, b"\0\0\0\0", b"\0\0\0\0")
        with open(path + ".rsrc", "wb") as fh:
            fh.write(build_resource_fork([]))
    except OSError:
        tb.res_err = -36
        return
    tb.res_err = noErr


@tb_trap(0xA99A)
def _close_res_file(tb, op):
    ref = tb.m.pops16()
    found = ref in tb.files or ref == 0
    if ref >= 100 and ref in tb.files:
        _write_res_file(tb, ref)
        del tb.files[ref]
        tb.order.remove(ref)
        for h, info in list(tb.handle_res.items()):     # its resources are released
            if info[0] == ref:
                del tb.handle_res[h]
                tb.res_handles.pop(info[:3], None)
                tb.res_changed.discard(h)
                tb.heap.dispose(h)
        if tb.cur_res == ref:
            tb.cur_res = tb.order[0]
    tb.res_err = noErr if found else -193     # resFNotFound


@tb_trap(0xA9AF)
def _res_error(tb, op):
    tb.ret16(tb.res_err)


@tb_trap(0xA99B)
def _set_res_load(tb, op):
    tb.res_load = bool(tb.m.pop16() & 0xFF00)


@tb_trap(0xA994)
def _cur_res_file(tb, op):
    tb.ret16(tb.cur_res)


@tb_trap(0xA998)
def _use_res_file(tb, op):
    f = tb.m.pops16()
    if f in tb.files:
        tb.cur_res = f
        tb.res_err = noErr
    else:
        tb.res_err = -193       # resFNotFound


@tb_trap(0xA9A4)
def _home_res_file(tb, op):
    info = tb.handle_res.get(tb.m.pop32() & 0xFFFFFF)
    tb.res_err = noErr if info else -192
    tb.ret16(info[0] if info else -1)


@tb_trap(0xA9A8)
def _get_res_info(tb, op):
    m = tb.m
    name_p, type_p, id_p, h = m.pop32(), m.pop32(), m.pop32(), m.pop32()
    info = tb.handle_res.get(h & 0xFFFFFF)
    if not info:
        tb.res_err = -192
        return
    _f, rtype, rid, name = info
    if id_p:
        m.w16(id_p, rid)
    if type_p:
        m.w32(type_p, _ostype_int(rtype))
    if name_p:
        m.wpstr(name_p, name.encode("mac_roman", "replace"))
    tb.res_err = noErr


@tb_trap(0xA9A6)
def _get_res_attrs(tb, op):
    h = tb.m.pop32() & 0xFFFFFF
    known = h in tb.handle_res
    tb.res_err = noErr if known else resNotFound
    tb.ret16(0x02 if h in tb.res_changed else 0)      # resChanged


@tb_trap(0xA9A5, 0xA821)
def _size_resource(tb, op):
    h = tb.m.pop32() & 0xFFFFFF
    info = tb.handle_res.get(h)
    n = -1
    if info:
        for r in tb.files.get(info[0], []):
            if r[0] == info[1] and r[1] == info[2]:
                n = len(r[3])
    tb.res_err = noErr if info else resNotFound
    tb.ret32(n)


# writing resources: a file opened from the sandbox gets its resource fork ("name.rsrc") written back
# by UpdateResFile and CloseResFile; the stack's own resources change in memory only

def _mark(tb, ref):
    if ref >= 100:
        tb.res_dirty = getattr(tb, "res_dirty", set())
        tb.res_dirty.add(ref)


def _write_res_file(tb, ref):
    """Writes an opened sandbox file's resources back to its "name.rsrc"."""
    from hcx.resources import build_resource_fork
    if ref not in getattr(tb, "res_dirty", set()) or ref not in getattr(tb, "res_paths", {}):
        return
    out = []
    for rtype, rid, name, data in tb.files.get(ref, []):
        h = tb.res_handles.get((ref, rtype, rid))
        if h and tb.heap.is_handle(h) and tb.heap.deref(h):
            data = bytes(tb.heap.handle_data(h))
        out.append((rtype, rid, name, bytes(data)))
    with open(tb.res_paths[ref] + ".rsrc", "wb") as fh:
        fh.write(build_resource_fork(out))
    tb.res_dirty.discard(ref)


@tb_trap(0xA9AB)
def _add_resource(tb, op):
    m = tb.m
    name = m.pstr(m.pop32()).decode("mac_roman", "replace")
    rid = m.pops16()
    rtype = _ostype(m.pop32())
    h = m.pop32() & 0xFFFFFF
    if not h or h in tb.handle_res or not tb.heap.is_handle(h):
        tb.res_err = -194           # addResFailed: NIL, or already a resource
        return
    entry = (rtype, rid, name, tb.heap.handle_data(h))
    tb.files.setdefault(tb.cur_res, []).insert(0, entry)
    tb.res_handles[(tb.cur_res, rtype, rid)] = h
    tb.handle_res[h] = (tb.cur_res, rtype, rid, name)
    tb.res_changed.add(h)
    _mark(tb, tb.cur_res)
    tb.res_err = noErr


@tb_trap(0xA9AA, 0xA9B0, 0xA999, 0xA9A9, 0xA9A7)
def _res_write(tb, op):
    """ChangedResource, WriteResource, UpdateResFile, SetResInfo, SetResAttrs."""
    m = tb.m
    n = op & 0x3FF
    tb.res_err = noErr
    if n in (0x1AA, 0x1B0):
        h = m.pop32() & 0xFFFFFF
        info = tb.handle_res.get(h)
        if not info:
            tb.res_err = resNotFound
        elif n == 0x1AA:                    # ChangedResource
            tb.res_changed.add(h)
            _mark(tb, info[0])
        elif h in tb.res_changed:           # WriteResource: only a changed one
            tb.res_changed.discard(h)
            _write_res_file(tb, info[0])
    elif n == 0x199:                        # UpdateResFile
        ref = m.pops16()
        if ref not in tb.files and ref != 0:
            tb.res_err = -193               # resFNotFound
        else:
            _write_res_file(tb, ref)
            tb.res_changed -= {h for h, i in tb.handle_res.items() if i[0] == ref}
    elif n == 0x1A9:            # SetResInfo(h, id, name)
        name_p, rid, h = m.pop32(), m.pops16(), m.pop32() & 0xFFFFFF
        info = tb.handle_res.get(h)
        if not info:
            tb.res_err = -192
            return
        f, rtype, old_id, old_name = info
        name = m.pstr(name_p).decode("mac_roman", "replace") if name_p else old_name
        entries = tb.files.get(f, [])
        for i, r in enumerate(entries):
            if r[0] == rtype and r[1] == old_id:
                entries[i] = (rtype, rid, name, r[3])
        tb.res_handles.pop((f, rtype, old_id), None)
        tb.res_handles[(f, rtype, rid)] = h
        tb.handle_res[h] = (f, rtype, rid, name)
        _mark(tb, f)
    elif n == 0x1A7:                        # SetResAttrs(h, attrs)
        m.pop16()
        if (m.pop32() & 0xFFFFFF) not in tb.handle_res:
            tb.res_err = resNotFound


@tb_trap(0xA9AD)
def _rmve_resource(tb, op):
    h = tb.m.pop32() & 0xFFFFFF
    info = tb.handle_res.get(h)
    if info and info[0] != tb.cur_res:      # only from the current resource file
        info = None
    if info:
        del tb.handle_res[h]
        tb.res_changed.discard(h)
        f, rtype, rid, _n = info
        tb.files[f] = [r for r in tb.files.get(f, []) if not (r[0] == rtype and r[1] == rid)]
        tb.res_handles.pop((f, rtype, rid), None)
        _mark(tb, f)
    tb.res_err = noErr if info else -196


@tb_trap(0xA810, 0xA9C1)
def _unique_id(tb, op):
    """UniqueID and Get1UniqueID: like the Mac's, a random unused ID (from a
    fixed seed, so runs repeat), which callers loop on until it suits them."""
    import random
    rtype = _ostype(tb.m.pop32())
    files = [tb.cur_res] if op & 0x3FF == 0x010 else list(tb.files)
    used = {r[1] for f in files for r in tb.files.get(f, []) if r[0] == rtype}
    tb.rng = getattr(tb, "rng", None) or random.Random(1)
    n = tb.rng.randint(128, 32767)          # System 7: never below 128 (More Macintosh Toolbox)
    while n in used:
        n = tb.rng.randint(128, 32767)
    tb.ret16(n)


@tb_trap(0xA906)
def _new_string(tb, op):
    """NewString(s): StringHandle"""
    m = tb.m
    p = m.pop32()
    raw = m.rbytes(p, m.r8(p) + 1)
    tb.ret32(tb.heap.new_handle(len(raw), data=raw))


@tb_trap(0xA907)
def _set_string(tb, op):
    """SetString(h, s)"""
    m = tb.m
    p, h = m.pop32(), m.pop32()
    raw = m.rbytes(p, m.r8(p) + 1)
    tb.heap.set_size(h, len(raw))
    m.wbytes(tb.heap.deref(h), raw)


@tb_trap(0xA9BA)
def _get_string(tb, op):
    rid = tb.m.pops16()
    tb.ret32(tb.get_resource("STR ", rid=rid))


# -- QuickDraw text and the cursor --------------------------------------------------------------------

def _port(tb):
    return tb.m.r32(tb.m.r32(tb.m.a(5)))


def _font_ids():
    try:
        from hcx.render import MAC_FONT_IDS
        return MAC_FONT_IDS
    except Exception:  # noqa: BLE001
        return {0: "Chicago", 1: "Geneva", 2: "New York", 3: "Geneva", 4: "Monaco", 20: "Times",
                21: "Helvetica", 22: "Courier", 16: "Palatino"}


def _port_font(tb):
    MAC_FONT_IDS = _font_ids()
    p = _port(tb)
    fid = tb.m.s16(p + 68)
    size = tb.m.s16(p + 74) or 12
    return MAC_FONT_IDS.get(fid, "Geneva"), size


def _width(tb, raw):
    font, size = _port_font(tb)
    text = raw.decode("mac_roman", "replace")
    try:
        return int(tb.it.host.text_width(text, font, size))
    except Exception:  # noqa: BLE001
        return int(len(text) * size * 0.55)


@tb_trap(0xA887)
def _text_font(tb, op):
    tb.m.w16(_port(tb) + 68, tb.m.pop16())


@tb_trap(0xA888)
def _text_face(tb, op):
    tb.m.w8(_port(tb) + 70, tb.m.pop16() >> 8)


@tb_trap(0xA889)
def _text_mode(tb, op):
    tb.m.w16(_port(tb) + 72, tb.m.pop16())


@tb_trap(0xA88A)
def _text_size(tb, op):
    tb.m.w16(_port(tb) + 74, tb.m.pop16())


@tb_trap(0xA88C)
def _string_width(tb, op):
    tb.ret16(_width(tb, tb.m.pstr(tb.m.pop32())))


@tb_trap(0xA88D)
def _char_width(tb, op):
    tb.ret16(_width(tb, bytes([tb.m.pop16() & 0xFF])))


@tb_trap(0xA886)
def _text_width(tb, op):
    m = tb.m
    count, first, p = m.pops16(), m.pops16(), m.pop32()
    tb.ret16(_width(tb, m.rbytes(p + first, max(0, count))))


@tb_trap(0xA88B)
def _get_font_info(tb, op):
    p = tb.m.pop32()
    _font, size = _port_font(tb)
    asc = max(1, round(size * 0.8))
    for i, v in enumerate((asc, max(1, size - asc), size, max(1, size // 6))):
        tb.m.w16(p + 2 * i, v)


@tb_trap(0xA870, 0xA871)
def _local_global(tb, op):
    """LocalToGlobal and GlobalToLocal, from the port's bounds."""
    m = tb.m
    p = m.pop32()
    port = _port(tb)
    top, left = m.s16(port + 8), m.s16(port + 10)
    sign = 1 if op & 0x3FF == 0x71 else -1
    m.w16(p, (m.s16(p) + sign * top) & 0xFFFF)
    m.w16(p + 2, (m.s16(p + 2) + sign * left) & 0xFFFF)


# -- windows and dialogs: just enough for progress windows -----------------------------------------

def _new_window_record(tb, storage, bounds, visible, refcon, kind, items=0):
    """A WindowRecord (or DialogRecord) whose port maps local to global
    coordinates; nothing is drawn."""
    m = tb.m
    w = storage or m.heap.new_ptr(200, clear=True)
    m._init_port(w)
    top, left, bottom, right = bounds
    for i, v in enumerate((-top, -left, 480 - top, 640 - left)):
        m.w16(w + 8 + 2 * i, v & 0xFFFF)            # portBits.bounds
    for i, v in enumerate((0, 0, bottom - top, right - left)):
        m.w16(w + 16 + 2 * i, v & 0xFFFF)           # portRect
    m.w16(w + 108, kind)                            # windowKind
    m.w8(w + 110, 1 if visible else 0)              # visible
    m.w32(w + 152, refcon)                          # refCon
    if kind == 2:
        m.w32(w + 156, items)                       # items
    return w


def _pop_window_args(tb):
    m = tb.m
    refcon = m.pop32()
    m.pop16()                   # goAwayFlag
    m.pop32()                   # behind
    m.pop16()                   # procID
    visible = m.pop16() >> 8
    m.pop32()                   # title
    bounds = _rd_rect(m, m.pop32())
    storage = m.pop32()
    return storage, bounds, visible, refcon


@tb_trap(0xA913, 0xAA45)
def _new_window(tb, op):
    """NewWindow and NewCWindow."""
    storage, bounds, visible, refcon = _pop_window_args(tb)
    tb.ret32(_new_window_record(tb, storage, bounds, visible, refcon, 8))


@tb_trap(0xA917)
def _get_wrefcon(tb, op):
    w = tb.m.pop32()
    tb.ret32(tb.m.r32(w + 152) if w else 0)


@tb_trap(0xA918)
def _set_wrefcon(tb, op):
    v = tb.m.pop32()
    w = tb.m.pop32()
    if w:
        tb.m.w32(w + 152, v)


@tb_trap(0xA924)
def _front_window(tb, op):
    tb.ret32(0)


@tb_trap(0xA874)
def _get_port(tb, op):
    p = tb.m.pop32()
    tb.m.w32(p, _port(tb))


@tb_trap(0xA910)
@tb_trap(0xAA48)
def _get_wmgr_port(tb, op):
    """GetWMgrPort and GetCWMgrPort: the Window Manager's port is the whole
    screen; the current port (the card window's) stands in for it."""
    p = tb.m.pop32()
    tb.m.w32(p, _port(tb))


@tb_trap(0xA873)
def _set_port(tb, op):
    port = tb.m.pop32()
    if port:
        tb.m.w32(tb.m.r32(tb.m.a(5)), port)


# -- offscreen graphics worlds (QDExtensions) ---------------------------------------------------------

def _new_gworld(tb, depth, rect):
    """A CGrafPort with its own PixMap; nothing is ever drawn in it."""
    m = tb.m
    top, left, bottom, right = rect
    pm = tb.heap.new_handle(50, clear=True)
    p = tb.heap.deref(pm)
    rb = (((right - left) * max(depth, 1) + 31) // 32) * 4
    m.w16(p + 4, 0x8000 | (rb & 0x3FFF))
    for i, v in enumerate(rect):
        m.w16(p + 6 + 2 * i, v)
    m.w16(p + 32, depth or 8)
    gw = tb.heap.new_ptr(108, clear=True)
    m.w32(gw + 2, pm)
    m.w16(gw + 6, 0xC000)                   # portVersion: a color port
    for i, v in enumerate(rect):
        m.w16(gw + 16 + 2 * i, v)
    return gw


@tb_trap(0xAB1D)
def _qd_extensions(tb, op):
    """NewGWorld, LockPixels, UnlockPixels, UpdateGWorld, DisposeGWorld,
    GetGWorld, SetGWorld, GetGWorldPixMap, GetPixelsState, SetPixelsState."""
    m = tb.m
    sel = m.d(0) & 0xFFFF
    if sel == 0x00:                         # NewGWorld(VAR gw, depth, rect, cTable, gDevice, flags): QDErr
        m.pop32()
        m.pop32()
        m.pop32()
        rp = m.pop32()
        depth = m.pops16()
        out = m.pop32()
        rect = tuple(m.s16(rp + 2 * i) for i in range(4))
        m.w32(out, _new_gworld(tb, depth, rect))
        tb.ret16(0)
    elif sel == 0x01:                       # LockPixels(pm): Boolean
        m.pop32()
        tb.ret_bool(True)
    elif sel in (0x02, 0x04):               # UnlockPixels(pm), DisposeGWorld(gw)
        m.pop32()
    elif sel == 0x03:                       # UpdateGWorld(VAR gw, depth, rect, cTable, gDevice, flags): flags
        for _ in range(4):
            m.pop32()
        m.pop16()
        m.pop32()
        tb.ret32(0)
    elif sel == 0x05:                       # GetGWorld(VAR port, VAR gdh)
        gdp = m.pop32()
        pp = m.pop32()
        m.w32(pp, _port(tb))
        m.w32(gdp, tb.gdevice)
    elif sel == 0x06:                       # SetGWorld(port, gdh)
        m.pop32()
        port = m.pop32()
        if port:
            m.w32(m.r32(m.a(5)), port)
    elif sel == 0x0D:                       # GetPixelsState(pm): GWorldFlags
        m.pop32()
        tb.ret32(0)
    elif sel == 0x0E:                       # SetPixelsState(pm, state)
        m.pop32()
        m.pop32()
    elif sel in (0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C):
        # CTabChanged, PixPatChanged, PortChanged, GDeviceChanged, AllowPurgePixels, NoPurgePixels
        m.pop32()
    elif sel == 0x0F:                       # GetPixBaseAddr(pm): Ptr
        m.pop32()
        tb.ret32(0x00E80000)
    elif sel == 0x12:                       # GetGWorldDevice(gw): GDHandle
        m.pop32()
        tb.ret32(tb.gdevice)
    elif sel == 0x13:                       # QDDone(port): Boolean
        m.pop32()
        tb.ret_bool(True)
    elif sel == 0x14:                       # OffscreenVersion: long
        tb.ret32(0x130)
    elif sel == 0x16:                       # PixMap32Bit(pm): Boolean
        m.pop32()
        tb.ret_bool(False)
    elif sel == 0x17:                       # GetGWorldPixMap(gw): PixMapHandle
        gw = m.pop32()
        tb.ret32(m.r32(gw + 2))
    else:
        raise Unimplemented("QDExtensions selector %02X" % sel)


@tb_trap(0xA900)
def _get_fnum(tb, op):
    MAC_FONT_IDS = _font_ids()
    m = tb.m
    p = m.pop32()
    name = m.pstr(m.pop32()).decode("mac_roman", "replace").lower()
    num = 0
    for fid, n in MAC_FONT_IDS.items():
        if n.lower() == name:
            num = fid
    m.w16(p, num)


@tb_trap(0xA8FF)
def _get_font_name(tb, op):
    MAC_FONT_IDS = _font_ids()
    m = tb.m
    p = m.pop32()
    fid = m.pops16()
    m.wpstr(p, MAC_FONT_IDS.get(fid, "").encode("mac_roman"))


@tb_trap(0xA902)
def _real_font(tb, op):
    tb.m.pop16()
    tb.m.pop16()
    tb.ret_bool(True)


# no-op QuickDraw and cursor calls: (trap, argument bytes)
_NOOPS = {
    0xA850: 0, 0xA851: 4, 0xA852: 0, 0xA853: 0, 0xA856: 0, 0xA86E: 4,     # cursor, InitGraf
    0xA893: 4, 0xA894: 4, 0xA891: 4, 0xA892: 4,                         # MoveTo Move LineTo Line
    0xA8A1: 4, 0xA8A2: 4, 0xA8A3: 4, 0xA8A4: 4, 0xA8A5: 8,               # Frame/Paint/Erase/Invert/FillRect
    0xA884: 4, 0xA885: 8, 0xA883: 2,                                     # DrawString DrawText DrawChar
    0xA89B: 4, 0xA89C: 2, 0xA89D: 4, 0xA89E: 0,                         # PenSize PenMode PenPat PenNormal
    0xA9B4: 0, 0xA9F1: 4, 0xA9F0: 0,                                     # SystemTask UnloadSeg
    0xA903: 2, 0xA8FE: 0,                                                # SetFontLock InitFonts
    0xA862: 4, 0xA863: 4,                                                # ForeColor BackColor
    0xAA31: 4, 0xA8F6: 8, 0xA8F5: 4, 0xA8EC: 22, 0xA87B: 4,             # SetGDevice DrawPicture KillPicture CopyBits ClipRect
    0xAA14: 4, 0xAA15: 4,                                                # RGBForeColor RGBBackColor
}


def _noop_factory(nbytes):
    def f(tb, op):
        tb.m.sp = tb.m.sp + nbytes
    return f


for _t, _n in _NOOPS.items():
    _TB[_t & 0x3FF] = _noop_factory(_n)


for _t, _n in {0xA914: 4, 0xA92D: 4, 0xA915: 4, 0xA916: 4, 0xA91F: 4, 0xA920: 4, 0xA91A: 8,
               0xA922: 4, 0xA923: 4, 0xA928: 4, 0xA92A: 4, 0xA969: 4, 0xA981: 4, 0xA982: 4,
               0xA983: 4, 0xA98E: 16, 0xA98F: 8, 0xA9CE: 14, 0xA904: 4, 0xA927: 4,
               0xA91B: 10}.items():
    # DisposeWindow CloseWindow ShowWindow HideWindow SelectWindow BringToFront SetWTitle
    # BeginUpdate EndUpdate InvalRect ValidRect DrawControls DrawDialog CloseDialog
    # DisposeDialog SetDItem SetIText TextBox DrawGrowIcon InvalRgn MoveWindow
    _TB[_t & 0x3FF] = _noop_factory(_n)


@tb_trap(0xA86F, 0xAA00)
def _open_port(tb, op):
    """OpenPort and OpenCPort: a fresh port, made the current one."""
    p = tb.m.pop32()
    tb.m._init_port(p)
    tb.m.w32(tb.m.r32(tb.m.a(5)), p)


@tb_trap(0xA8D0)
def _unpack_bits(tb, op):
    """UnpackBits(VAR srcPtr, VAR dstPtr, dstBytes): PackBits runs, both
    pointers moved past what was read and written."""
    m = tb.m
    n = m.pop16()
    dpp = m.pop32()
    spp = m.pop32()
    src, dst = m.r32(spp), m.r32(dpp)
    out = 0
    while out < n:
        c = m.r8(src)
        src += 1
        if c < 128:
            k = min(c + 1, n - out)
            m.wbytes(dst + out, m.rbytes(src, k))
            src += c + 1
            out += k
        elif c > 128:
            k = min(257 - c, n - out)
            m.wbytes(dst + out, bytes([m.r8(src)]) * k)
            src += 1
            out += k
    m.w32(spp, src)
    m.w32(dpp, dst + out)


def xwindow_visible(tb, w, visible):
    """An external window's visibility goes to what compare.py lists for it."""
    entry = getattr(tb, "xwindows", {}).get(w)
    if entry is not None:
        entry[2] = bool(visible)


@tb_trap(0xA8E2)
def _empty_rgn(tb, op):
    rh = tb.m.pop32()
    if not tb.heap.is_handle(rh):
        tb.ret_bool(True)
        return
    p = tb.heap.deref(rh)
    t, l, b, r = (tb.m.s16(p + 2 + 2 * i) for i in range(4))
    tb.ret_bool(b <= t or r <= l)


@tb_trap(0xAA2A, 0xAA29, 0xAA32)
def _get_main_device(tb, op):
    """GetMainDevice, GetDeviceList, GetGDevice."""
    tb.ret32(tb.gdevice)


@tb_trap(0xAA2B)
def _get_next_device(tb, op):
    tb.m.pop32()
    tb.ret32(0)


@tb_trap(0xAA2C)
def _test_device_attribute(tb, op):
    m = tb.m
    attr = m.pops16()
    gd = m.pop32()
    flags = m.r16(tb.heap.deref(gd) + 20) if tb.heap.is_handle(gd) else 0
    tb.ret_bool(bool(flags & (1 << attr)))


# -- QuickDraw rectangles and points ---------------------------------------------------------------

def _rd_rect(m, p):
    return [m.s16(p + 2 * i) for i in range(4)]        # top, left, bottom, right


def _wr_rect(m, p, r):
    for i, v in enumerate(r):
        m.w16(p + 2 * i, v)


def _empty(r):
    return r[2] <= r[0] or r[3] <= r[1]


def _pt(v):
    return ((v >> 16) & 0xFFFF) - (0x10000 if v & 0x80000000 else 0), (v & 0xFFFF) - (0x10000 if v & 0x8000 else 0)


@tb_trap(0xA8A7)
def _set_rect(tb, op):
    m = tb.m
    b, r, t, l = m.pops16(), m.pops16(), m.pops16(), m.pops16()
    _wr_rect(m, m.pop32(), (t, l, b, r))


@tb_trap(0xA8A8, 0xA8A9)
def _offset_inset_rect(tb, op):
    m = tb.m
    dv, dh = m.pops16(), m.pops16()
    p = m.pop32()
    t, l, b, r = _rd_rect(m, p)
    if op & 0x3FF == 0x0A8:
        _wr_rect(m, p, (t + dv, l + dh, b + dv, r + dh))
    else:
        n = (t + dv, l + dh, b - dv, r - dh)
        _wr_rect(m, p, (0, 0, 0, 0) if _empty(n) else n)


@tb_trap(0xA8AA, 0xA8AB)
def _sect_union_rect(tb, op):
    m = tb.m
    dst, b, a = m.pop32(), m.pop32(), m.pop32()
    ra, rb = _rd_rect(m, a), _rd_rect(m, b)
    if op & 0x3FF == 0x0AA:
        n = (max(ra[0], rb[0]), max(ra[1], rb[1]), min(ra[2], rb[2]), min(ra[3], rb[3]))
        ok = not _empty(n)
        _wr_rect(m, dst, n if ok else (0, 0, 0, 0))
        tb.ret_bool(ok)
    else:
        _wr_rect(m, dst, (min(ra[0], rb[0]), min(ra[1], rb[1]), max(ra[2], rb[2]), max(ra[3], rb[3])))


@tb_trap(0xA8AC)
def _pt2rect(tb, op):
    m = tb.m
    dst = m.pop32()
    v2, h2 = _pt(m.pop32())
    v1, h1 = _pt(m.pop32())
    _wr_rect(m, dst, (min(v1, v2), min(h1, h2), max(v1, v2), max(h1, h2)))


@tb_trap(0xA8AD)
def _pt_in_rect(tb, op):
    m = tb.m
    r = _rd_rect(m, m.pop32())
    v, h = _pt(m.pop32())
    tb.ret_bool(r[0] <= v < r[2] and r[1] <= h < r[3])


@tb_trap(0xA8A6)
def _equal_rect(tb, op):
    m = tb.m
    b, a = m.pop32(), m.pop32()
    tb.ret_bool(_rd_rect(m, a) == _rd_rect(m, b))


@tb_trap(0xA8AE)
def _empty_rect(tb, op):
    m = tb.m
    tb.ret_bool(_empty(_rd_rect(m, m.pop32())))


@tb_trap(0xA880)
def _set_pt(tb, op):
    m = tb.m
    v, h = m.pops16(), m.pops16()
    p = m.pop32()
    m.w16(p, v)
    m.w16(p + 2, h)


@tb_trap(0xA87E, 0xA87F)
def _add_sub_pt(tb, op):
    m = tb.m
    dst = m.pop32()
    v, h = _pt(m.pop32())
    sign = 1 if op & 0x3FF == 0x07E else -1
    m.w16(dst, m.s16(dst) + sign * v)
    m.w16(dst + 2, m.s16(dst + 2) + sign * h)


@tb_trap(0xA881)
def _equal_pt(tb, op):
    m = tb.m
    b, a = m.pop32(), m.pop32()
    tb.ret_bool(a == b)


# -- TextEdit (the records that HyperCard's GetFieldTE makes) -------------------------------------

def _te_style(tb, hte):
    m = tb.m
    t = tb.heap.deref(hte)
    return m.r32(t + 74) if m.s16(t + 80) == -1 else 0


def _te_read(tb, hte):
    """Per-character styles of a styled TE record: a list of 12-byte
    TextStyle-like tuples (font, face, size, color bytes) plus the 18-byte
    STElement heights to keep."""
    m, heap = tb.m, tb.heap
    t = heap.deref(hte)
    n = m.r16(t + 60)
    hs = _te_style(tb, hte)
    if not hs:
        return n, [(m.s16(t + 74), m.r8(t + 76), m.s16(t + 80), bytes(6), 0, 0)] * n
    sp = heap.deref(hs)
    nruns, nstyles = m.r16(sp), m.r16(sp + 2)
    tab = heap.deref(m.r32(sp + 4))
    styles = []
    for k in range(nstyles):
        e = tab + 18 * k
        styles.append((m.s16(e + 6), m.r8(e + 8), m.s16(e + 10), m.rbytes(e + 12, 6), m.s16(e + 2), m.s16(e + 4)))
    out = [styles[0] if styles else (0, 0, 12, bytes(6), 16, 12)] * n
    for i in range(nruns):
        start, k = m.r16(sp + 20 + 4 * i), m.r16(sp + 20 + 4 * i + 4 - 2)
        end = m.r16(sp + 20 + 4 * (i + 1))
        if k < len(styles):
            for c in range(start, min(end, n)):
                out[c] = styles[k]
    return n, out


def _te_write(tb, hte, n, chars):
    m, heap = tb.m, tb.heap
    hs = _te_style(tb, hte)
    if not hs:
        return
    styles, index, runs = [], {}, []
    prev = None
    for i, st in enumerate(chars or [None]):
        if st is None or st == prev:
            continue
        prev = st
        key = st[:4]
        if key not in index:
            index[key] = len(styles)
            styles.append([0, st])
        styles[index[key]][0] += 1
        runs.append((i, index[key]))
    if not runs:
        runs = [(0, 0)]
        styles = [[1, _te_first_style(tb, hte)]]
    heap.set_size(hs, 20 + 4 * (len(runs) + 1))
    sp = heap.deref(hs)
    m.w16(sp, len(runs))
    m.w16(sp + 2, len(styles))
    for i, (start, k) in enumerate(runs + [(n + 1, 0)]):
        m.w16(sp + 20 + 4 * i, start)
        m.w16(sp + 22 + 4 * i, k)
    th = m.r32(sp + 4)
    heap.set_size(th, 18 * len(styles))
    tab = heap.deref(th)
    for k, (count, (font, face, size, color, height, ascent)) in enumerate(styles):
        e = tab + 18 * k
        m.w16(e, count)
        m.w16(e + 2, height or size + max(2, size // 4) + 1)
        m.w16(e + 4, ascent or size)
        m.w16(e + 6, font)
        m.w8(e + 8, face)
        m.w8(e + 9, 0)
        m.w16(e + 10, size)
        m.wbytes(e + 12, color)


def _te_first_style(tb, hte):
    """The style of an empty styled TE record: its first style entry."""
    m, heap = tb.m, tb.heap
    hs = _te_style(tb, hte)
    if hs:
        sp = heap.deref(hs)
        if m.r16(sp + 2):
            e = heap.deref(m.r32(sp + 4))
            return (m.s16(e + 6), m.r8(e + 8), m.s16(e + 10), m.rbytes(e + 12, 6), m.s16(e + 2), m.s16(e + 4))
    return (0, 0, 12, bytes(6), 16, 12)


def new_te(tb, dest, view, styled=True):
    """An empty TextEdit record with the current port's font, as TENew and
    TEStyleNew make it (nothing is drawn)."""
    m, heap = tb.m, tb.heap
    port = m.r32(m.r32(m.a(5)))
    font, face, size = (m.s16(port + 68), m.r8(port + 70), m.s16(port + 74)) if port else (0, 0, 12)
    hte = heap.new_handle(104, clear=True)
    htext = heap.new_handle(0)
    t = heap.deref(hte)
    for base, r in ((0, dest), (8, view)):
        m.wbytes(t + base, r)
    m.w16(t + 60, 0)                    # teLength
    m.w32(t + 62, htext)
    m.w32(t + 82, port)                 # inPort
    m.w16(t + 78, 1)                    # txMode
    if not styled:
        m.w16(t + 24, size + max(2, size // 4) + 1)
        m.w16(t + 26, size)
        m.w16(t + 74, font)
        m.w8(t + 76, face)
        m.w16(t + 80, size)
        return hte
    table = heap.new_handle(18, clear=True)
    e = heap.deref(table)
    m.w16(e, 0)
    m.w16(e + 2, size + max(2, size // 4) + 1)
    m.w16(e + 4, size)
    m.w16(e + 6, font)
    m.w8(e + 8, face)
    m.w16(e + 10, size)
    hst = heap.new_handle(28, clear=True)
    sp = heap.deref(hst)
    m.w16(sp, 1)                        # nRuns
    m.w16(sp + 2, 1)                    # nStyles
    m.w32(sp + 4, table)
    m.w32(sp + 8, heap.new_handle(4, clear=True))   # lhTab
    m.w32(sp + 16, heap.new_handle(8, clear=True))  # nullStyle
    m.w16(sp + 20, 0)
    m.w16(sp + 22, 0)
    m.w16(sp + 24, 1)                   # the run after the end
    m.w16(sp + 26, 0)
    t = heap.deref(hte)
    m.w16(t + 24, 0xFFFF)               # lineHeight, fontAscent -1: styled
    m.w16(t + 26, 0xFFFF)
    m.w32(t + 74, hst)
    m.w16(t + 80, 0xFFFF)               # txSize -1: styled
    return hte


@tb_trap(0xA83E, 0xA9D2)
def _te_new(tb, op):
    """TEStyleNew / TENew(destRect, viewRect): TEHandle."""
    m = tb.m
    view, dest = m.pop32(), m.pop32()
    tb.ret32(new_te(tb, m.rbytes(dest, 8), m.rbytes(view, 8), op == 0xA83E))


def _te_replace(tb, hte, start, end, data, styles=None):
    """Puts data in place of [start, end) of a TE record, the new
    characters taking `styles` (one per character) or the style of the
    character before; the selection ends after the new text."""
    m, heap = tb.m, tb.heap
    t = heap.deref(hte)
    n, chars = _te_read(tb, hte)
    start, end = max(0, min(start, n)), max(0, min(end, n))
    h = m.r32(t + 62)
    old = m.rbytes(heap.deref(h), n)
    if styles is None:
        st = chars[start - 1] if start > 0 else (chars[end] if end < n else _te_first_style(tb, hte))
        styles = [st] * len(data)
    text = old[:start] + bytes(data) + old[end:]
    chars = chars[:start] + list(styles) + chars[end:]
    heap.set_size(h, len(text))
    m.wbytes(heap.deref(h), text)
    t = heap.deref(hte)
    m.w16(t + 60, len(text))
    m.w16(t + 32, start + len(data))
    m.w16(t + 34, start + len(data))
    _te_write(tb, hte, len(text), chars)


@tb_trap(0xA9DE)
def _te_insert(tb, op):
    """TEInsert(text, length, hTE): before the selection, which stays."""
    m = tb.m
    hte, n, p = m.pop32(), m.pop32(), m.pop32()
    t = tb.heap.deref(hte)
    s0, s1 = m.r16(t + 32), m.r16(t + 34)
    _te_replace(tb, hte, s0, s0, m.rbytes(p, n))
    t = tb.heap.deref(hte)
    m.w16(t + 32, s0 + n)
    m.w16(t + 34, s1 + n)


@tb_trap(0xA9D7)
def _te_delete(tb, op):
    hte = tb.m.pop32()
    t = tb.heap.deref(hte)
    _te_replace(tb, hte, tb.m.r16(t + 32), tb.m.r16(t + 34), b"")


def _styl_of(chars):
    """A 'styl' scrap (StScrpRec) for per-character styles."""
    runs, prev = [], None
    for i, st in enumerate(chars):
        if st[:4] != prev:
            prev = st[:4]
            runs.append((i, st))
    out = struct.pack(">H", len(runs))
    for i, (font, face, size, color, height, ascent) in runs:
        out += struct.pack(">lhhhBBh", i, height or size + max(2, size // 4) + 1, ascent or size,
                           font, face, 0, size) + bytes(color)
    return out


def _styl_chars(styl, n, default):
    """Per-character styles from a 'styl' scrap."""
    out = [default] * n
    if len(styl) < 2:
        return out
    k = struct.unpack(">H", styl[:2])[0]
    ent = []
    for i in range(k):
        e = styl[2 + 20 * i:22 + 20 * i]
        if len(e) < 20:
            break
        start, height, ascent, font, face, _f, size = struct.unpack(">lhhhBBh", e[:14])
        ent.append((start, (font, face, size, e[14:20], height, ascent)))
    for j, (start, st) in enumerate(ent):
        end = ent[j + 1][0] if j + 1 < len(ent) else n
        for c in range(max(0, start), min(end, n)):
            out[c] = st
    return out


@tb_trap(0xA9D5, 0xA9D6)
def _te_copy(tb, op):
    """TECopy / TECut: a styled record's selection goes to the desk scrap
    too (TEXT and styl), as in Inside Macintosh V."""
    m = tb.m
    hte = m.pop32()
    t = tb.heap.deref(hte)
    s0, s1 = m.r16(t + 32), m.r16(t + 34)
    n, chars = _te_read(tb, hte)
    data = m.rbytes(tb.heap.deref(m.r32(t + 62)), n)[s0:s1]
    if _te_style(tb, hte):
        tb.scrap_put("TEXT", data, replace=True)
        tb.scrap_put("styl", _styl_of(chars[s0:s1]), replace=True)
    else:
        tb.te_scrap = data
    if op == 0xA9D6:
        _te_replace(tb, hte, s0, s1, b"")


@tb_trap(0xA9DB)
def _te_paste(tb, op):
    m = tb.m
    hte = m.pop32()
    t = tb.heap.deref(hte)
    data = tb.scrap().get("TEXT", b"") if _te_style(tb, hte) else getattr(tb, "te_scrap", b"")
    _te_replace(tb, hte, m.r16(t + 32), m.r16(t + 34), data)


@tb_trap(0xA83D)
def _te_dispatch(tb, op):
    m = tb.m
    sel = m.pop16()
    if sel == 0:                # TEStylePaste(hTE): the desk scrap's text and styles
        hte = m.pop32()
        t = tb.heap.deref(hte)
        s0, s1 = m.r16(t + 32), m.r16(t + 34)
        sc = tb.scrap()
        data = sc.get("TEXT", b"")
        styles = None
        if "styl" in sc and _te_style(tb, hte):
            n, chars = _te_read(tb, hte)
            st = chars[s0 - 1] if s0 > 0 else _te_first_style(tb, hte)
            styles = _styl_chars(sc["styl"], len(data), st)
        _te_replace(tb, hte, s0, s1, data, styles)
        return
    if sel == 1:                # TESetStyle(mode, newStyle, redraw, hTE)
        hte = m.pop32()
        m.pop16()
        p = m.pop32()
        mode = m.pop16()
        font, face, size, color = m.s16(p), m.r8(p + 2), m.s16(p + 4), m.rbytes(p + 6, 6)
        t = tb.heap.deref(hte)
        start, end = m.r16(t + 32), m.r16(t + 34)
        n, chars = _te_read(tb, hte)
        for i in range(start, min(end, n)):
            f0, fa0, s0, c0, h0, a0 = chars[i]
            if mode & 1:
                f0 = font
            if mode & 2:
                fa0 = (fa0 ^ face) if mode & 32 and face and fa0 & face == face else (fa0 | face if face and mode & 32 else face)
            if mode & 16:
                s0 = s0 + size
            elif mode & 4:
                s0 = size
            if mode & 8:
                c0 = color
            chars[i] = (f0, fa0, s0, c0, 0 if (mode & 20) else h0, 0 if (mode & 20) else a0)
        _te_write(tb, hte, n, chars)
        return
    if sel == 3:                # TEGetStyle(offset, VAR theStyle, VAR lineHeight, VAR fontAscent, hTE)
        hte, pa, ph, ps = m.pop32(), m.pop32(), m.pop32(), m.pop32()
        off = m.pop16()
        n, chars = _te_read(tb, hte)
        f0, fa0, s0, c0, h0, a0 = chars[min(off, n - 1)] if n else (0, 0, 12, bytes(6), 16, 12)
        m.w16(ps, f0)
        m.w8(ps + 2, fa0)
        m.w8(ps + 3, 0)
        m.w16(ps + 4, s0)
        m.wbytes(ps + 6, c0)
        m.w16(ph, h0 or s0 + 4)
        m.w16(pa, a0 or s0)
        return
    if sel == 4:                # TEGetStyleHandle(hTE): TEStyleHandle
        hte = m.pop32()
        tb.ret32(_te_style(tb, hte))
    elif sel == 5:              # TESetStyleHandle(theHandle, hTE)
        hte, h = m.pop32(), m.pop32()
        t = tb.heap.deref(hte)
        if m.s16(t + 80) == -1:
            m.w32(t + 74, h)
    elif sel == 13:             # TENumStyles(rangeStart, rangeEnd, hTE): LONGINT
        hte = m.pop32()
        end, start = m.s32(m.sp), m.s32(m.sp + 4)
        m.sp = m.sp + 8
        hs = _te_style(tb, hte)
        n = 1
        if hs:
            sp = tb.heap.deref(hs)
            starts = [m.r16(sp + 20 + 4 * i) for i in range(m.r16(sp))]
            n = max(1, sum(1 for x in starts if start <= x < end) + (0 if start in starts else 1))
        tb.ret32(n)
    else:
        raise Unimplemented("TEDispatch selector %d" % sel)


# -- Scrap Manager: the desk scrap is HCX's clipboard (its text) ------------------------------

def _scrap(tb):
    if getattr(tb, "_scrap", None) is None:
        from .xcmdrun import to_mac
        text = tb.it.host.clipboard_text() if tb.it is not None else ""
        tb._scrap = [("TEXT", to_mac(text))] if text else []
    return dict(tb._scrap)


def _scrap_put(tb, kind, data, replace=False):
    from .xcmdrun import from_mac
    tb.scrap()
    if replace:
        tb._scrap = [(k, d) for k, d in tb._scrap if k != kind]
    tb._scrap.append((kind, bytes(data)))
    if kind == "TEXT" and tb.it is not None:
        tb.it.host.set_clipboard(from_mac(dict(tb._scrap)["TEXT"]))


Toolbox.scrap = _scrap
Toolbox.scrap_put = _scrap_put


def _scrap_globals(tb):
    m = tb.m
    sc = tb._scrap
    m.w32(0x960, sum(8 + len(d) + (len(d) & 1) for _k, d in sc))      # ScrapSize
    m.w16(0x96A, 1)                                                     # ScrapState: in memory


@tb_trap(0xA9FC)
def _zero_scrap(tb, op):
    m = tb.m
    tb.scrap()
    tb._scrap = []
    if tb.it is not None:
        tb.it.host.set_clipboard("")
    m.w16(0x968, (m.r16(0x968) + 1) & 0xFFFF)                           # ScrapCount
    _scrap_globals(tb)
    tb.ret32(0)


@tb_trap(0xA9FA, 0xA9FB)
def _unload_scrap(tb, op):
    """UnloadScrap / LoadScrap: the scrap stays in memory."""
    tb.scrap()
    _scrap_globals(tb)
    tb.ret32(0)


@tb_trap(0xA9F9)
def _info_scrap(tb, op):
    tb.scrap()
    _scrap_globals(tb)
    tb.ret32(0x960)


@tb_trap(0xA9FE)
def _put_scrap(tb, op):
    """PutScrap(length, theType, source): LONGINT"""
    m = tb.m
    p, kind, n = m.pop32(), m.pop32(), m.pop32()
    tb.scrap_put(kind.to_bytes(4, "big").decode("latin-1"), m.rbytes(p, n))
    _scrap_globals(tb)
    tb.ret32(0)


@tb_trap(0xA9FD)
def _get_scrap(tb, op):
    """GetScrap(hDest, theType, VAR offset): LONGINT, the length or noTypeErr"""
    m = tb.m
    poff, kind, h = m.pop32(), m.pop32(), m.pop32()
    key = kind.to_bytes(4, "big").decode("latin-1")
    off = 0
    for k, d in tb._scrap if tb.scrap() is not None else []:
        if k == key:
            if h:
                tb.heap.set_size(h, len(d))
                m.wbytes(tb.heap.deref(h), d)
            m.w32(poff, off + 8)
            tb.ret32(len(d))
            return
        off += 8 + len(d) + (len(d) & 1)
    tb.ret32(-102 & 0xFFFFFFFF)                                         # noTypeErr


@tb_trap(0xA9D1)
def _te_set_select(tb, op):
    m = tb.m
    hte, end, start = m.pop32(), m.pop32(), m.pop32()
    t = tb.heap.deref(hte)
    n = m.r16(t + 60)
    m.w16(t + 32, max(0, min(start, n)))
    m.w16(t + 34, max(0, min(end, n)))


@tb_trap(0xA9D0, 0xA9D8, 0xA9D9, 0xA9DA)
def _te_one_handle_noop(tb, op):
    """TECalText, TEActivate, TEDeactivate, TEIdle: nothing to draw."""
    tb.m.pop32()


@tb_trap(0xA9D3)
def _te_update(tb, op):
    tb.m.pop32()
    tb.m.pop32()


@tb_trap(0xA9CB)
def _te_get_text(tb, op):
    hte = tb.m.pop32()
    tb.ret32(tb.m.r32(tb.heap.deref(hte) + 62))


@tb_trap(0xA9CF)
def _te_set_text(tb, op):
    m, heap = tb.m, tb.heap
    hte, n, p = m.pop32(), m.pop32(), m.pop32()
    t = heap.deref(hte)
    h = m.r32(t + 62)
    heap.set_size(h, n)
    m.wbytes(heap.deref(h), m.rbytes(p, n))
    m.w16(t + 60, n)


@tb_trap(0xA9CD)
def _te_dispose(tb, op):
    heap = tb.heap
    hte = tb.m.pop32()
    if not heap.is_handle(hte):
        return
    t = heap.deref(hte)
    hs = _te_style(tb, hte)
    if hs and heap.is_handle(hs):
        sp = heap.deref(hs)
        for off in (4, 8, 16):
            h = tb.m.r32(sp + off)
            if heap.is_handle(h):
                heap.dispose(h)
        heap.dispose(hs)
    h = tb.m.r32(t + 62)
    if heap.is_handle(h):
        heap.dispose(h)
    heap.dispose(hte)


@tb_trap(0xA861)
def _random(tb, op):
    """Random: QuickDraw's Park-Miller generator on randSeed."""
    m = tb.m
    seed_at = m.r32(m.r32(0x904)) - 126       # (CurrentA5) -> thePort; randSeed before it
    seed = m.r32(seed_at) or 1
    seed = seed * 16807 % 0x7FFFFFFF
    m.w32(seed_at, seed)
    v = seed & 0xFFFF
    tb.ret16(0 if v == 0x8000 else v)


@tb_trap(0xA9B9)
def _get_cursor(tb, op):
    rid = tb.m.pops16()
    tb.ret32(tb.get_resource("CURS", rid=rid))


@tb_trap(0xA974, 0xA973, 0xA977)
def _button(tb, op):
    """Button, StillDown and WaitMouseUp: the mouse as HCX's host has it
    (`the mouse`)."""
    host = tb.it.host if tb.it is not None else None
    tb.ret_bool(bool(host is not None and host.mouse_is_down()))


@tb_trap(0xA972)
def _get_mouse(tb, op):
    p = tb.m.pop32()
    tb.m.w32(p, 0)


@tb_trap(0xA971, 0xA970, 0xA860)
def _event_avail(tb, op):
    """EventAvail / GetNextEvent(mask, VAR event) and WaitNextEvent(mask,
    VAR event, sleep, mouseRgn): no events (a null event)."""
    m = tb.m
    if op & 0x3FF == 0x60:
        m.pop32()
        m.pop32()
    p = m.pop32()
    m.pop16()
    m.wbytes(p, bytes(16))
    m.w32(p + 2, 0)
    m.w32(p + 6, tb.ticks())
    tb.ret_bool(False)


@tb_trap(0xA866)
def _stuff_hex(tb, op):
    m = tb.m
    s = m.pstr(m.pop32())
    p = m.pop32()
    try:
        m.wbytes(p, bytes.fromhex(s.decode("latin-1")))
    except ValueError:
        pass


@tb_trap(0xA86A, 0xA86B)
def _hi_lo_word(tb, op):
    """HiWord and LoWord."""
    m = tb.m
    x = m.pop32()
    m.w16(m.sp, (x >> 16 if op & 0x3FF == 0x6A else x) & 0xFFFF)


@tb_trap(0xA976)
def _get_keys(tb, op):
    p = tb.m.pop32()
    tb.m.wbytes(p, bytes(16))


@tb_trap(0xA9FF)
def _debugger(tb, op):
    pass


@tb_trap(0xABFF)
def _debug_str(tb, op):
    s = tb.m.pstr(tb.m.pop32()).decode("mac_roman", "replace")
    tb.log("XCMD DebugStr: " + s)


# -- International Utilities and Script Manager --------------------------------------------------------

def _mag_compare(a, b):
    """IUMagString: the Mac's international order (hcx.intlsort, from
    Inside Macintosh I)."""
    from hcx import intlsort
    return intlsort.compare(a.decode("mac_roman", "replace"), b.decode("mac_roman", "replace"))


@tb_trap(0xA9EB)
def _pack4(tb, op):
    sane.pack4(tb)


def _identical(a, b):
    """IUMagIDString (IUEqualString): 0 when the strings are equal "without
    regard for secondary ordering" (Inside Macintosh I), that is but for
    case and diacritical marks ('Rose' and 'rose'; Æ is AE), else 1.
    Rinaldi's GetDir relies on the case: it upper-cases its "n=" pattern
    and compares it with the names as they are."""
    from hcx import intlsort
    return 0 if intlsort.equal(bytes(a).decode("mac_roman"), bytes(b).decode("mac_roman")) else 1


@tb_trap(0xA9ED)
def _pack6(tb, op):
    m = tb.m
    sel = m.pop16()
    if sel in (0, 2, 14, 16):   # IUDate/TimeString(dateTime, form, VAR s[, intlHandle])
        if sel >= 14:
            m.pop32()
        out = m.pop32()
        form = m.pop16() >> 8
        t = time.gmtime(m.pop32() - MAC_EPOCH)
        if sel in (0, 14):
            fmt = ("%-m/%-d/%y", "%A, %B %-d, %Y", "%a, %b %-d, %Y")[min(form, 2)]
        else:
            fmt = "%-I:%M:%S %p" if form else "%-I:%M %p"
        m.wpstr(out, time.strftime(fmt, t).encode("mac_roman"), 255)
    elif sel == 6:          # IUGetIntl(theID): the US international resources
        n = m.pops16()
        if n == 0:
            data = b".,;$\0\0" + bytes([0xD0, 0, 0, ord("/"), 0xFF, 0x60]) + b" AM\0 PM\0:" + \
                b"\0" * 8 + bytes([0, 0, 0])     # Intl0Rec: metricSys false, intl0Vers 0 (US)
        elif n == 1:
            days = b"".join(bytes([len(d)]) + d.ljust(15, b"\0") for d in
                            (b"Sunday", b"Monday", b"Tuesday", b"Wednesday", b"Thursday", b"Friday", b"Saturday"))
            months = b"".join(bytes([len(x)]) + x.ljust(15, b"\0") for x in
                              (b"January", b"February", b"March", b"April", b"May", b"June", b"July",
                               b"August", b"September", b"October", b"November", b"December"))
            data = days + months + bytes([0, 0, 0]) + b", , ,\0\0".ljust(20, b"\0") + bytes([0, 3, 0, 0, 0, 0x4E, 0x71])
        else:
            raise Unimplemented("IUGetIntl(%d)" % n)
        tb.ret32(m.heap.new_handle(len(data), data=data))
    elif sel in (26, 28):     # IUMagPString / IUMagIDPString(..., intlParam)
        m.pop32()
        blen, alen = m.pops16(), m.pops16()
        bp, ap = m.pop32(), m.pop32()
        a, b = m.rbytes(ap, max(alen, 0)), m.rbytes(bp, max(blen, 0))
        tb.ret16(_identical(a, b) if sel == 28 else _mag_compare(a, b) & 0xFFFF)
    elif sel in (10, 12):     # IUMagString / IUMagIDString(aPtr, bPtr, aLen, bLen)
        blen, alen = m.pops16(), m.pops16()
        bp, ap = m.pop32(), m.pop32()
        a, b = m.rbytes(ap, max(alen, 0)), m.rbytes(bp, max(blen, 0))
        tb.ret16(_identical(a, b) if sel == 12 else _mag_compare(a, b) & 0xFFFF)
    else:
        raise Unimplemented("Pack6 selector %d" % sel)


def _char_type(c):
    ch = bytes([c]).decode("mac_roman")
    if ch.isalpha():
        return (1 if c < 0x80 else 7) | (0x4000 if ch.isupper() else 0)
    if ch.isdigit():
        return 0x0100                   # smPunctNumber
    if ch.isspace() or c < 0x20:
        return 0x0300                   # smPunctBlank
    return 0x0200 if c >= 0x80 else 0   # smPunctSymbol / smPunctNormal


def _is_word_char(c):
    t = _char_type(c)
    return t & 0x0F != 0 or t == 0x0100


@tb_trap(0xA8B5)
def _script_util(tb, op):
    """ScriptUtil for the Roman script only. The selector says how many
    bytes of arguments and of result there are; with bit 30 set (the System
    7 calls such as FindWordBreaks) a script code comes first."""
    m = tb.m
    sel = m.pop32()
    routine, nargs, nres = sel & 0xFFFF, (sel >> 16) & 0xFF, (sel >> 24) & 0x0F
    if sel & 0x40000000:        # the System 7 forms take a script code on top
        m.sp += 2
    args = m.rbytes(m.sp, nargs)
    m.sp += nargs

    def arg16(off):
        v = int.from_bytes(args[off:off + 2], "big")
        return v - 0x10000 if v & 0x8000 else v

    def arg32(off):
        return int.from_bytes(args[off:off + 4], "big")

    res = 0
    if routine in (0, 2, 4, 6, 14, 16, 10):    # FontScript, IntlScript, KybdScript, Font2Script,
        res = 0                                # SetScript, CharByte, SetEnvirons: Roman, one byte
    elif routine == 8:                         # GetEnvirons(verb)
        res = {0: 0x0710, 4: 1}.get(arg16(0), 0)
    elif routine == 12:                        # GetScript(script, verb)
        res = 0
    elif routine == 18:                        # CharType(textBuf, textOffset)
        res = _char_type(m.rbytes(arg32(2) + arg16(0), 1)[0])
    elif routine == 26:                        # FindWord(text, length, offset, leadingEdge, breaks, offsets)
        offsets, text, n = arg32(0), arg32(14), arg16(12)
        off, lead = arg16(10), args[8] != 0
        buf = m.rbytes(text, max(n, 0))
        i = off if lead else off - 1
        i = min(max(i, 0), max(n - 1, 0))
        a = b = i
        if n and _is_word_char(buf[i]):
            while a > 0 and _is_word_char(buf[a - 1]):
                a -= 1
            while b < n and _is_word_char(buf[b]):
                b += 1
        else:
            b = min(i + 1, n)
        m.wbytes(offsets, a.to_bytes(2, "big") + b.to_bytes(2, "big") + bytes(8))
    elif routine == 0xFFF8:                    # InitDateCache(cache)
        res = 0
    else:
        raise Unimplemented("ScriptUtil selector %08X" % sel)
    if nres == 4:
        m.w32(m.sp, res & 0xFFFFFFFF)
    elif nres == 2:
        m.w16(m.sp, res & 0xFFFF)


# -- File Manager -----------------------------------------------------------------------------------

from . import filemgr  # noqa: E402

filemgr.install(os_trap, tb_trap)


# -- Dialog Manager, Control Manager and List Manager --------------------------------------------

from . import dialogs  # noqa: E402

dialogs.install(tb_trap, os_trap, _TB, _OS)

from . import menus  # noqa: E402

menus.install(tb_trap)
