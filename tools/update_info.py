"""Write or read the update information of an AppImage.

The AppImage type 2 runtime has an ELF section, .upd_info, that tells AppImage managers
such as Gear Lever where newer versions are published
(https://github.com/AppImage/AppImageSpec/blob/master/draft.md#update-information).

    python3 tools/update_info.py HCX-x86_64.AppImage "gh-releases-zsync|user|repo|latest|HCX-*x86_64.AppImage.zsync"
    python3 tools/update_info.py HCX-x86_64.AppImage           # prints what is there
"""
import struct
import sys


def find_section(f, wanted):
    """Return (offset, size) of an ELF64 little-endian section, by name."""
    f.seek(0)
    ident = f.read(16)
    if ident[:4] != b"\x7fELF" or ident[4] != 2 or ident[5] != 1:
        raise SystemExit("not a 64-bit little-endian ELF file")
    f.seek(0x28)
    (shoff,) = struct.unpack("<Q", f.read(8))
    f.seek(0x3A)
    shentsize, shnum, shstrndx = struct.unpack("<HHH", f.read(6))

    def header(i):
        f.seek(shoff + i * shentsize)
        name, _type, _flags, _addr, offset, size = struct.unpack("<IIQQQQ", f.read(40))
        return name, offset, size

    _, str_off, str_size = header(shstrndx)
    f.seek(str_off)
    names = f.read(str_size)
    for i in range(shnum):
        name, offset, size = header(i)
        if names[name:names.index(b"\0", name)].decode() == wanted:
            return offset, size
    raise SystemExit(f"section {wanted} not found")


def main():
    if len(sys.argv) not in (2, 3):
        raise SystemExit(__doc__)
    path = sys.argv[1]
    with open(path, "r+b") as f:
        offset, size = find_section(f, ".upd_info")
        if len(sys.argv) == 2:
            f.seek(offset)
            print(f.read(size).split(b"\0", 1)[0].decode())
            return
        data = sys.argv[2].encode()
        if len(data) >= size:
            raise SystemExit(f"update information too long ({len(data)} of {size - 1} bytes)")
        f.seek(offset)
        f.write(data + b"\0" * (size - len(data)))


if __name__ == "__main__":
    main()
