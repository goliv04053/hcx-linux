# Changelog

Every change that people using HCX can notice goes here, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

When releasing a version, also update `VERSION` in `hcx/app.py` and the `<releases>` list in
`packaging/io.github.pgostation.HCX.metainfo.xml` (that is what GNOME Software and AppImage
managers show). Behavior described as "checked against HyperCard 2.2" was measured on the real
HyperCard 2.2 running on System 7.5.3 in an emulator.

## [Unreleased]

### Added
- The `palette` command works natively, like the Palette XCMD of HyperCard 2: the floating
  window drawn from a PLTE resource, its buttons and messages, `openPalette` and `closePalette`,
  and the `properties`, `buttonCount`, `hilitedButton` and `commands` of the window.
- Style palette under the "+" button: 11 button styles and 5 field styles. Click a style and then
  the card, or drag the style onto the card, as in the original HCX.
- Stack options in the inspector (can't modify, can't delete, can't abort, can't peek, resizable
  window), the field options that were missing (auto tab, auto select, multiple lines, don't
  search) and the object's number.
- Japanese interface, with the terms of the Japanese HyperCard.
- Japanese stacks use the two-byte KanjiTalk fonts (Osaka, Kyoto and others) from a Mac disk of
  your own.
- GNOME shortcuts: Alt+← and Alt+→ go back and forward through the visited cards, Ctrl+Home and
  Ctrl+End go to the first and last card, Shift+Ctrl+G finds backwards, Ctrl+, opens Preferences
  and Ctrl+? lists every shortcut.
- Preferences window, where the interface language is chosen.
- Undo (and Ctrl+Z) after deleting a button or field.
- Banners at the top of the card for background editing and for stacks that can't be modified.
- Ctrl+mouse wheel changes the zoom.
- The AppImage can be updated by AppImage managers such as Gear Lever: it says where new versions
  are published, and each release also has an `HCX-x86_64.AppImage.zsync` file. Managers also
  show its version and a 256 px icon.

### Changed
- Text comparisons (`=`, `<`, `>`, `contains`, `is in`, `offset`), `sort` and `find` behave as
  in HyperCard 2.2, checked case by case: accents and case are ignored the same way, ligatures
  sort as their two letters, and `charToNum` and `numToChar` use Mac Roman codes.
- Dates and times (`the date`, `the long date`, `convert`, `sort dateTime`, `is a date`) follow
  the US Mac format whatever the Linux language is, checked against HyperCard 2.2.
- Japanese text is read with Apple's MacJapanese table instead of Windows cp932, so the minus
  sign, the dash, the copyright sign and the non-breaking space come out right. Japanese stacks
  are recognized by their kana, so French, German and Danish stacks are no longer read as
  Japanese.
- Opening a stack that is already open brings its window to the front.
- A stack that can't be opened shows why in the window itself, in plain words, with the
  technical text under Details and a button to open another stack.
- Loading shows a progress bar ("120 of 340 cards read") with a Cancel button.
- The window remembers its size and whether it was maximized, and only grows to fit the card.
- The main menu was reorganized; Preferences, Keyboard Shortcuts and About are at the end.
  About shows the license and the project's address.
- New symbolic icon.
- Documentation reviewed: README organized by topic, with new screenshots and frequently asked
  questions, in English with a Brazilian Portuguese copy (`README.pt-BR.md`), a banner in the
  style of a HyperCard window, and new CONTRIBUTING.md and CHANGELOG.md. CREDITOS.md is now
  CREDITS.md and the roadmap is in English.
- App metadata (metainfo) with the project's links, brand colors, new screenshots and what the
  app supports.

### Fixed
- `word 1 to number of words in bg field X of bg field X` no longer stops with
  "Expected of after chunk".
- A field can name an object without parentheses: `set hilite of bkgnd btn field X to true`.
- `set name of last menuItem of menu "X"` works.
- Scrolling the Picture window to INF no longer causes an internal error.

## [3.4.1] - 2026-12-05

### Changed
- Pictures (PICT) are drawn the way QuickDraw draws them: text, patterns, rounded rectangles,
  arcs, polygons, regions, transfer modes, high-resolution pictures and QuickTime JPEG images.
- Sorting follows the Mac's alphabetical order, and text comparisons follow the Mac's character
  order. `find` ignores accents unless asked for `international`.
- The externals' emulator was checked against Inside Macintosh I and IV and More Macintosh
  Toolbox.

### Fixed
- CreateFolder with long names.

## [3.4] - 2026-11-29

### Added
- Many more externals (XCMDs and XFCNs) work natively, checked case by case against the original
  68000 code: the file, folder and resource externals by Frederic Rinaldi, Apple and others
  (FileCopy, GetDir, CopyRes, ResText, FileName, CreateFolder, DeleteFile and more), the text
  externals (FullReplace, FullFind, FullSort, Substitute, Search), the pop-up menus (PopUpMenu,
  HPopUpMenu, FullHPop), ListSelect and ShowList, AppendToClip, and HyperCard 2's own Picture
  window.

## [3.3.1] - 2026-11-22

### Added
- Opens DiskDoubler archives and disk images that come inside an archive, such as the Voyager
  Expanded Books.

## [3.3] - 2026-11-22

### Added
- Opens Compact Pro archives, self-extracting archives and more StuffIt methods.
- Shows the dialogs of dialog externals (ShowDialog, Dialoger, ShowList) and the file dialogs
  of `answer file`, `ask file` and the file externals.
- Speaks with speech-dispatcher or eSpeak NG (`speak`, `the voices` and the speech externals).
- Can use the Mac fonts and the Home stack from a Mac disk of your own.

## [3.2] - 2026-11-21

### Added
- Opens StuffIt archives (.sit, .sit.hqx) directly.

### Changed
- Much faster BinHex.

### Fixed
- HyperTalk fixes found by testing the 847 stacks of the Pantechnicon collection.

## [3.1] - 2026-11-21

### Added
- AddColor colors.
- MACE and IMA compressed sounds.

### Changed
- Scripts no longer freeze the window; Esc stops one.

### Fixed
- Many HyperTalk fixes found by testing 178 stacks.

## [3.0] - 2026-11-21

### Added
- First release for Linux, with a HyperTalk interpreter and native versions of common XCMDs.

[Unreleased]: https://github.com/goliv04053/hcx-linux/compare/v3.4.1...HEAD
[3.4.1]: https://github.com/goliv04053/hcx-linux/releases/tag/v3.4.1
[3.4]: https://github.com/goliv04053/hcx-linux/releases/tag/v3.4
[3.3.1]: https://github.com/goliv04053/hcx-linux/releases/tag/v3.3.1
[3.3]: https://github.com/goliv04053/hcx-linux/releases/tag/v3.3
[3.2]: https://github.com/goliv04053/hcx-linux/releases/tag/v3.2
[3.1]: https://github.com/goliv04053/hcx-linux/releases/tag/v3.1
[3.0]: https://github.com/goliv04053/hcx-linux/releases/tag/v3.0
