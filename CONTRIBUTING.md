# Contributing

This guide is for people working on the code: running it, testing it, building the AppImage and
sending changes. To translate the interface, see [TRANSLATING.md](TRANSLATING.md). To see what is
still missing, see [ROADMAP.md](ROADMAP.md).

## Set up

On Fedora:

```sh
sudo dnf install python3-gobject gtk4 libadwaita squashfs-tools zsync appstream desktop-file-utils
git clone https://github.com/goliv04053/hcx-linux
cd hcx-linux
python3 -m hcx                  # or: python3 -m hcx path/to/stack
```

HCX is plain Python: there is nothing to compile. It needs Python 3.10 or newer, GTK 4 and
Libadwaita 1.5 or newer. Features from newer Libadwaita versions (such as `Adw.ShortcutsDialog`
and `Adw.InlineViewSwitcher`) are only used when they exist, checked with `hasattr`, so the app
keeps running on 1.5.

## How the code is organized

| File or folder | What it holds |
|---|---|
| `hcx/app.py` | the `Adw.Application`: actions, global shortcuts, About window, `VERSION` |
| `hcx/window.py` | the stack window: header bar, menu, banners, loading and error pages, find, navigation |
| `hcx/cardview.py` | draws the card and handles clicks, selection and editing of buttons and fields |
| `hcx/inspector.py` | the object inspector (stack, background, card, button and field) |
| `hcx/prefs.py` | Preferences, the window state and the keyboard shortcuts window |
| `hcx/stackimport.py` | reads the stack file format (HyperCard 1.x and 2.x) into `hcx/model.py` |
| `hcx/macfiles.py` | MacBinary, BinHex, AppleSingle/AppleDouble and HFS disk images |
| `hcx/stuffit*.py`, `compactpro.py`, `diskdoubler.py` | the Mac archive formats |
| `hcx/hypertalk.py` | the HyperTalk interpreter |
| `hcx/hthost.py` | what the interpreter asks the window to do (go, find, answer, sounds...) |
| `hcx/xcmds.py` | the externals (XCMDs and XFCNs), rewritten in Python |
| `hcx/pict.py`, `woba.py`, `render.py` | QuickDraw pictures, card paint and the card renderer |
| `hcx/macfonts.py`, `macsound.py`, `speech.py` | Mac fonts from a disk of your own, sounds, speech |
| `hcx/macintl.py`, `intlsort.py`, `macjapanese.py` | Mac dates, Mac sort order and Japanese text |
| `hcx/i18n.py`, `hcx/locale/` | translations (see TRANSLATING.md) |
| `packaging/`, `build-appimage.sh` | `.desktop`, metainfo, icons, AppRun and the AppImage |
| `tools/xemu/` | development only: a 68000 emulator that runs an original external next to the native one |
| `tools/ghidra/` | development only: scripts to decompile externals with Ghidra |
| `tools/banner.py` | draws the README banner (`docs/banner.svg`) |
| `tests/` | the interpreter tests |

The tools in `tools/xemu` and `tools/ghidra` are never part of the AppImage, and neither are the
programs they use (Ghidra, Moira, Mini vMac). Their READMEs explain how to set them up.

## How behavior is decided

HCX should do what HyperCard does on a Mac, not what seems reasonable. When in doubt:

1. Look it up in the *HyperTalk Reference* and *Inside Macintosh*.
2. For an external, read the original 68000 code with `tools/ghidra` and compare both versions
   with `tools/xemu` (`python3 -m tools.xemu.compare FILE STACK NAME [PARAMETER ...]`).
3. When the books don't say, measure it on the real HyperCard 2.2 in an emulator and note in
   the commit what was measured.

The original HCX by pgostation has no license, so its code is only read for comparison and never
copied. The same goes for any code without a license that allows it.

## Testing

```sh
python3 tests/test_hypertalk.py
```

It ends with `0 failures` when everything passed. It needs no window and no network.

To find what a stack uses that HCX doesn't know yet, run it from a terminal with
`HCX_DEBUG=1 python3 -m hcx stack.img`: each unknown command, external or function appears as
`hcx: unhandled: ...`, and script errors as `hcx: script error: ...`. `HCX_TRACE=1` also prints
each line of script as it runs.

Before sending a change to the interpreter or to an external, open a few real stacks that use it.
Don't add stacks, Mac software or Apple documents to the repository.

## Interface texts

- Every text shown on screen goes through `_()` or `ngettext()`, in English.
- After changing texts, run `python3 tools/i18n.py update` and translate the new ones in
  `hcx/locale/pt_BR.po`, `es.po` and `ja.po`. `python3 tools/i18n.py stats` shows what is still
  missing.
- Write the way the [GNOME HIG](https://developer.gnome.org/hig/guidelines/writing-style.html)
  asks: short sentences, in the user's words, without technical jargon. Button and menu labels
  use *Header Capitalization*; everything else uses *sentence case*.
- The card keeps the look of the Mac. GNOME's guidelines apply to the window around it.

## Building the AppImage

```sh
# once: download "runtime-x86_64" from https://github.com/AppImage/type2-runtime/releases
./build-appimage.sh runtime-x86_64
```

The result is `HCX-x86_64.AppImage`, about 1 MB, which uses the system's Python, GTK and
Libadwaita, and `HCX-x86_64.AppImage.zsync`, used for updates.

The AppImage carries what AppImage managers such as [Gear Lever](https://github.com/mijorus/gearlever)
need: the `.desktop` file with the app ID and `X-AppImage-Version`, the icon (`.DirIcon` and the
SVG), the metainfo in `usr/share/metainfo`, and the update information in the runtime's
`.upd_info` section:

```
gh-releases-zsync|goliv04053|hcx-linux|latest|HCX-*x86_64.AppImage.zsync
```

That tells Gear Lever to look for the `.zsync` file in the latest GitHub release of this
repository. `python3 tools/update_info.py HCX-x86_64.AppImage` shows what an AppImage carries. A
fork sets `UPDATE_INFORMATION` to its own repository when building, or to `""` to leave it out.

## Releasing a version

1. Bump `VERSION` in `hcx/app.py`.
2. Move the "Unreleased" entries of [CHANGELOG.md](CHANGELOG.md) to the new version, with the
   date.
3. Add the version to `<releases>` in `packaging/io.github.pgostation.HCX.metainfo.xml`, with a
   summary of what changed for users.
4. Check the metadata:
   `appstreamcli validate --no-net packaging/io.github.pgostation.HCX.metainfo.xml` and
   `desktop-file-validate packaging/io.github.pgostation.HCX.desktop`.
5. Build the AppImage.
6. Create a GitHub release with the tag `vX.Y.Z` (a normal release, not a pre-release) and attach
   both `HCX-x86_64.AppImage` and `HCX-x86_64.AppImage.zsync`, without renaming them: the
   `.zsync` file points to the AppImage by that name.

## Sending changes

- One topic per pull request, with a description of what changes for users and how it was
  tested.
- Commit messages short on the first line; details, and what was measured or compared, on the
  following lines.
- Changes someone can see in the app go into CHANGELOG.md, under "Unreleased".
- Changed a behavior described in the README? Update both READMEs (English and Portuguese) in the
  same pull request.
- Changed the look? Replace the screenshots in `docs/screenshots/en/` and
  `docs/screenshots/pt_BR/` (same file names in both).

## Credits and license

The code is GPL-3.0-or-later. HCX for Linux is a port of pgostation's HCX, made by Claude
(Anthropic) at Gabriel's request. [CREDITS.md](CREDITS.md) lists the code and the documents it
builds on. Don't copy code or art from other projects without checking that the license allows
it, and add the source to CREDITS.md.
