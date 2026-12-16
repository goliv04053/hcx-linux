# Credits and licenses

- **HCX for Linux**: ported by Claude (Anthropic) in 2026, at Gabriel's request, who also helped by
  gathering the documentation (HyperTalk guides, the CompileIt manual, the stack format, Inside
  Macintosh) and the test stacks (Voyager's H2G2, the HyperCardVol collections, the HyperCard
  disks). This Python code (reader, importer, HyperTalk interpreter, native XCMDs, PICT player) was
  written from scratch. `COPYING` has the text of the GPL, version 3.
- **Original HCX** (Objective-C, macOS): pgostation, 2013. The original repository declares no
  license ("All rights reserved"), so none of its code was copied here: this version follows the
  same idea and keeps the same name. The name HCX and the ID `io.github.pgostation.HCX` remain
  the original author's: this is an unofficial Linux version of his program.
- **Default HyperCard icons** (`hcx/data/icons/`) and the way to read stacks with private access:
  the HyperCardPreview project by Pierre Lorenzi, MIT license (text in
  `hcx/data/icons/LICENSE-HyperCardPreview.txt`). MIT is compatible with the GPL; keep that
  license file next to the icons.
- The stack format follows HyperCardPreview's public documentation (StackFormat.md). The HyperTalk
  language follows Apple's *HyperCard Script Language Guide*, and its exact behavior was measured
  on a real HyperCard 2.2.
- **MACE decoder** (`hcx/macsound.py`): a Python translation of FFmpeg's `libavcodec/mace.c`
  (Copyright (c) 2002 Laszlo Torok, adapted by François Revol), with the same tables. LGPL 2.1 or
  later, compatible with GPL 3. The output matches FFmpeg sample by sample on the 30 MACE sounds of
  the test collections. The sound formats follow Apple's *Inside Macintosh: Sound*.
- **StuffIt reader** (`hcx/stuffit.py`, `hcx/stuffit13.py`): a Python translation of the StuffIt
  readers of the XADMaster library from The Unarchiver (Copyright (c) MacPaw Way Ltd. and Dag
  Ågren), with the same tables for methods 13 and Arsenic. LGPL 2.1 or later.
- **DiskDoubler reader** (`hcx/diskdoubler.py`): a Python translation of XADDiskDoublerParser
  from the same XADMaster library. LGPL 2.1 or later.
- **Compact Pro reader** (`hcx/compactpro.py`): a Python translation of XADCompactProParser,
  XADCompactProRLEHandle and XADCompactProLZHHandle from the same XADMaster library. LGPL 2.1 or
  later.
- **Development tool `tools/xemu`** (not in the AppImage): the Musashi 68000 emulator by Karl
  Stenerud (MIT license), with John R. Hauser's SoftFloat, used only to compare the original
  XCMDs with HCX's native versions. The license texts are in `tools/xemu/cpu/musashi/`. Moira
  (MIT, Dirk W. Hoffmann) can be built the same way, as a second CPU to check Musashi; it is not in
  this repository (`tools/xemu/cpu/build-moira.sh` says where to get it).

Apple's fonts, System software, ROMs, documentation and HyperCard itself are never part of this
repository or of the AppImage. The fonts can be imported by each person from a Mac disk of their
own.
