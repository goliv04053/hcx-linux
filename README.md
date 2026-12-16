![HCX](docs/banner.png)

# HCX for Linux

**English** · [Português (Brasil)](README.pt-BR.md)

Open and explore the HyperCard stacks of the classic Macintosh on GNOME.

![The title card of the Clue Deluxe game, in color](docs/screenshots/en/main.png)

HCX is a HyperCard stack reader. This is the Linux version (GTK 4 + Libadwaita, written in Python)
of the [original HCX](https://github.com/pgostation/hcx) by pgostation, which was written in
Objective-C for macOS. It runs the stacks' HyperTalk scripts and the most used externals (XCMDs
and XFCNs), so games, books and tools from the 1980s and 1990s work again. Licensed under
GPL-3.0.

Current version: **3.4.1** (what changed in each version: [CHANGELOG.md](CHANGELOG.md)).

## Install (AppImage)

1. Get `HCX-x86_64.AppImage` from the
   [releases page](https://github.com/goliv04053/hcx-linux/releases/latest).
2. Make it executable and open it:

   ```sh
   chmod +x HCX-x86_64.AppImage
   ./HCX-x86_64.AppImage                       # opens an empty window
   ./HCX-x86_64.AppImage ~/Downloads/H2G2.img  # opens a file directly
   ```

   You can also double-click it in Files (Nautilus) after ticking "Executable as Program" in its
   Properties.

To have HCX in the app grid, with its icon and with updates, open the AppImage with
[Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) and add it to the app menu. Gear Lever
finds new versions on its own, from the releases page.

The AppImage is only about 1 MB because it uses the Python 3, GTK 4 and Libadwaita (1.5 or newer)
that come with the system. Fedora Workstation (GNOME 40 or newer) already has them. If something
is missing, HCX says so; install it with:

```sh
sudo dnf install python3-gobject gtk4 libadwaita
```

Optional:

- Stacks that talk (`speak`) use speech-dispatcher, which Fedora Workstation already ships with
  the screen reader. Without it, they run silently:
  `sudo dnf install speech-dispatcher python3-speechd espeak-ng`.
- Sounds and movies play through GStreamer (`gstreamer1-plugins-good`).
- If the AppImage complains about FUSE (rare on Fedora), run
  `./HCX-x86_64.AppImage --appimage-extract-and-run`.

## Run from source

It is plain Python, with nothing to compile:

```sh
sudo dnf install python3-gobject gtk4 libadwaita
git clone https://github.com/goliv04053/hcx-linux
cd hcx-linux
python3 -m hcx                  # or: python3 -m hcx ~/Downloads/H2G2.img
```

To build the AppImage, run the tests or work on the code, see [CONTRIBUTING.md](CONTRIBUTING.md).

## What HCX opens

- HyperCard 1.x and 2.x stacks, including the ones protected with "private access".
- Stacks in MacBinary (`.bin`), BinHex (`.hqx`), AppleSingle and AppleDouble (`._` files), or with
  the resource fork in a separate `.rsrc` file.
- StuffIt (`.sit`, `.sit.hqx`, StuffIt 1.5 to 5), Compact Pro (`.cpt`, `.cpt.hqx`) and DiskDoubler
  archives, self-extracting ones (`.sea`) included, without unpacking them first. Disk images
  inside an archive open too.
- HFS disk images (`.img`, `.dsk`, `.image`, DiskCopy 4.2, Apple partition maps). When an image
  holds several stacks, HCX lists them so you can pick one.

![Picking a stack from a disk image with more than a hundred stacks](docs/screenshots/en/choose-stack.png)

Open a file from the ☰ menu, with Ctrl+O, by dragging it into the window, or from Files. The first
time, the stack is converted into an `.hcxs` package in `~/.local/share/hcx/stacks`; after that it
opens at once. The original file is never changed.

## Using HCX

### Cards

- **Next and previous card**: ← and → (or Page Up and Page Down, Space), or the arrows at the top.
- **First and last card**: Home and End, Ctrl+Home and Ctrl+End, or HyperCard's Ctrl+1 and Ctrl+4.
- **Back and forward** through the cards you visited: Alt+← and Alt+→, as in a web browser
  (Backspace also goes back).
- **Zoom**: Ctrl++, Ctrl+− and Ctrl+0, Ctrl+scroll, or the buttons at the bottom right.
- **Find** (Ctrl+F) looks for text in every field of every card, like HyperCard's Find, and marks
  the word it found. Enter or Ctrl+G goes to the next match and Shift+Ctrl+G to the previous one.

![The Black Rockfish stack with a word found by the search bar](docs/screenshots/en/find.png)

### Buttons, fields and the inspector

- The bottom bar has the **Browse**, **Buttons** and **Fields** tools. With Buttons or Fields you
  select, drag, resize from the corners, move with the arrow keys (Shift moves 10 points) and
  delete with Delete. Deleting shows **Undo**, and Ctrl+Z undoes it too.
- **New buttons and fields** come from the + button: pick one of the 11 button styles or 5 field
  styles, then click the card where it goes (or drag the style onto the card), like the tool
  palette of the original HCX.
- **Edit Background** (Ctrl+B) shows only the background, with a banner and a **Done** button at
  the top.
- The **inspector** (F9 or Ctrl+I) shows the properties of the stack, the background, the card and
  the selected button or field, with their HyperTalk scripts (read-only). The stack options (can't
  modify, can't delete, can't abort, can't peek) can be changed there.
- A stack marked "can't modify" only allows the Browse tool; a banner at the top offers **Allow
  Changes**.

![The inspector with a card's properties and script, on a locked stack](docs/screenshots/en/inspector.png)

### Saving, printing and exporting

- **Save** (Ctrl+S) keeps your edits (field text, moved buttons and fields, inspector properties)
  in the `.hcxs` package, so they are there the next time you open the stack. Closing a window with
  unsaved changes asks first.
- **Print Card** (Ctrl+P) uses the GNOME print dialog, which can also make a PDF. **Copy Card as
  Image** (Shift+Ctrl+C) and **Export Card as PNG** are in the ☰ menu.
- **Export Package** copies the `.hcxs` package to another folder.

### Sounds and Mac fonts

- Stack sounds play through GStreamer. Compressed Mac sounds (MACE 3:1, MACE 6:1 and IMA 4:1),
  inside the stack or in AIFF-C files, are converted on the fly. The Stack tab of the inspector has
  a button to play each one.
- The Mac fonts (Chicago, Geneva, New York, Monaco…) belong to Apple and can't come with HCX, so it
  uses similar Linux fonts, which are a little wider. If you have a Mac disk image of your own (for
  example the System 7.5.3 CD, which Apple gave away), open it in HCX: it offers to **Use Them**,
  copies the fonts to `~/.local/share/hcx/fonts`, and from then on stacks show the original letters,
  pixel for pixel. If the disk has a Home stack, `go home` uses it.

## HyperTalk and externals

HCX has a **complete HyperTalk interpreter**, written from scratch in Python following Apple's
*HyperCard Script Language Guide* and checked against a real HyperCard 2.2:

- local and global variables, `if`/`else` (one line and blocks), every form of `repeat`, `exit`,
  `next`, `pass`, `return`, `send`, `do` and `value()`;
- handlers and functions, with HyperCard's message path (button → card → background → stack →
  stacks in use → HyperCard); a handler can redefine one of HyperCard's own commands;
- chunks (`char`, `word`, `item`, `line`, ranges and chunks of chunks), and the properties of
  objects, text and windows;
- `go` (also `in a new window`), every form of `find`, `mark`, `sort` (with `by`), `put`, `get`,
  `set`, arithmetic, `answer` and `ask` (as GNOME dialogs), `lock screen` with `visual effect`,
  menus made by scripts, files (`open`, `read`, `write`, `close file`), `wait`, `idle`,
  `the mouse`, `the clickLoc` and about a hundred functions. Sorting, comparing and finding text
  follow the Mac's character order and rules; dates and times are the Mac's, whatever the Linux
  language.

**XCMDs and XFCNs** are 68000 machine code for the Mac and can't run on Linux. The common ones were
rewritten in Python with the same name and parameters, so scripts call them as usual. Many were
checked case by case against the original code running in an emulator (`tools/xemu`):

- **Text and resources**: GetStr, Get1Str, SetStr, ResID, listOfResources, ResText, CopyRes, and
  the stack's CSTR, STR, TEXT and twtx resources.
- **Menus and lists**: PopUpMenu, HPopUpMenu, FullHPop and PopItUp (a menu where you click, with
  submenus), ListSelect, ShowList, StripEm, CharInStr.
- **Dialogs**: ShowDialog (types 1 to 7), DialogDisplay and Dialoger draw the DLOG and DITL
  resources the author made in ResEdit, with buttons, check boxes, text fields, lists, icons and
  pictures where they were on the Mac.
- **Choosing files**: FileName, NewFileName, StandardFile, `answer file` and `ask file` open the
  GNOME file chooser.
- **Windows**: Picture (PICT images, drawn the way QuickDraw draws them), Palette (HyperCard 2's
  button palettes, from PLTE resources), TextXWindow, Movie.
- **Color**: AddColor (colored buttons, fields, rectangles and pictures, including the colors
  already saved in the stack), colorizeHC, GetDepth.
- **Files and folders**: FileCopy, GetDir, GetFilesInDir, GetFileSize, GetPathInfo, DeleteFile,
  CreateFolder, AppendDataToFile, AppendStyleDataToFile, GetFileIndexedEntry.
- **Text and clipboard**: FullFind, FullReplace, FullSort, Substitute, Search, SelectionToClip,
  AppendToClip, ChangeFontSizes, RemoveAttribute, RemoveUB, GetCharWidth, GetClickedWord,
  FontExists.
- **Speech**: `speak` (with `with voice`), `the speech`, `the voices`, `stop speech`, and the Say,
  MacinTalkSay, SpeakString, Talk, SetRate, SetPitch, Vocalise and SpeakText externals, through
  speech-dispatcher or eSpeak NG. The Mac voices (Agnes, Fred, Victoria…) become a similar male,
  female or child voice.
- **System**: MainScreenRect, GetScreenRects, PlayAIFFFile; MaxMem, SetDepth, HideDesktop and
  SetCustomIconBit do nothing, since Linux doesn't need them.

An external that isn't on this list is skipped silently, as if it had done nothing.

**Files that scripts create** (notes, saved searches…) go to their own folder,
`~/.local/share/hcx/files`. Scripts can only read and write there, or in a file you picked
yourself in the file chooser, so an old stack never deletes or changes your files.

## The GNOME way

The window around the card follows the GNOME Human Interface Guidelines (HIG); the card itself keeps
the Mac look.

- **Languages**: English, Brazilian Portuguese, Spanish and Japanese (the original HCX was in
  English and Japanese). HCX follows the system language; ☰ > **Preferences** (Ctrl+,) >
  **Language** picks another one, used after a restart. To translate it, see
  [TRANSLATING.md](TRANSLATING.md).
- **Keyboard shortcuts** window (Ctrl+?), F9 for the inspector, F10 for the main menu.
- Errors in plain words, with the technical text behind **Details**. When a stack can't be opened,
  the reason shows in the window itself, with a button to open another one.
- Importing a big stack shows a progress bar with **Cancel**.
- Undo instead of confirmation when deleting; banners for lasting states (editing the background,
  a locked stack).
- The window remembers its size and whether it was maximized. Opening a stack that is already open
  brings its window to the front.

## Stacks that were tested

| | |
|---|---|
| ![A colorful periodic table](docs/screenshots/stacks/periodic-table.png) | ![A function plotter](docs/screenshots/stacks/hypograph.png) |
| *Periodic Table*: an educational stack colored with AddColor | *HypoGraph*: function graphs drawn in HyperTalk |
| ![The Carrot Patch game with its shareware notice](docs/screenshots/stacks/carrot-patch.png) | ![A color tarot card](docs/screenshots/stacks/colors.png) |
| *Carrot Patch*: a black-and-white game, with a dialog from its own script | *Tirada Celta*: color pictures kept outside the stack |

HCX was tested with the HyperCardVol1 and HyperCardVol2 collections, the Pantechnicon (847
stacks), the 632 HyperCard archives of the University of Michigan Mac archive, the stacks on the
HyperCard 1.x and 2.x disks, and Voyager's *Hitchhiker's Guide to the Galaxy*. Each stack belongs to
its authors and is not part of this project.

## Differences from the Mac

- **Fonts**: without your own Mac fonts (see above), text uses Linux fonts and may wrap in a
  slightly different place.
- **Edits go to the `.hcxs` package**, never to the original HyperCard file.
- HFS+ (Mac OS Extended) disk images can't be read yet; classic HFS images can.
- The parts of HyperTalk that depend on the Mac itself (AppleEvents, `the mouse` outside the
  window, report printing, the paint tools) do nothing.

What is still missing, and in what order, is in the [ROADMAP.md](ROADMAP.md).

## Frequently asked questions

### Does HCX change my stack?

No. The first time you open a stack, HCX converts it into an `.hcxs` package in
`~/.local/share/hcx/stacks`, and your edits are saved there. The original file is only read.

### A button does nothing. Why?

The stack may call an external (XCMD or XFCN) or a HyperTalk command that HCX doesn't know yet.
Run `HCX_DEBUG=1 ./HCX-x86_64.AppImage stack.img` in a terminal: each unknown command, external or
function shows up as `hcx: unhandled: …`, and script errors as `hcx: script error: …`. Paste those
lines into an issue. `HCX_TRACE=1` prints every HyperTalk step.

### A Japanese stack shows strange characters

HCX recognizes Japanese stacks by themselves, but a few are hard to tell apart. Pick ☰ > **Text
Encoding** > **Japanese (Shift-JIS)**, and the stack is imported again with that encoding.

### Can I edit scripts?

Not yet: the inspector shows them read-only. A script editor is on the [roadmap](ROADMAP.md).

### Where is my data?

- Imported stacks and your edits: `~/.local/share/hcx/stacks`.
- Mac fonts from your own disk: `~/.local/share/hcx/fonts`.
- Files created by stacks: `~/.local/share/hcx/files`.
- Language and window size: `~/.config/hcx`.

### I found a bug. Where do I report it?

In [this repository's issues](https://github.com/goliv04053/hcx-linux/issues), not to the original
HCX. Say the HCX version (About window), the stack (with a link if you can) and what happened. The
**Details** button on error messages shows the technical text.

## Credits

- Original HCX: pgostation (2013). Its code was not copied: this version follows the same idea and
  keeps its name and app ID.
- Linux port: made by Claude (Anthropic) in 2026, at Gabriel's request, who also helped by gathering
  the documentation and the test stacks.
- The licenses of the code that came from other projects (HyperCardPreview icons, FFmpeg's MACE
  decoder, The Unarchiver's StuffIt, DiskDoubler and Compact Pro readers, Musashi) are listed in
  [CREDITS.md](CREDITS.md).
