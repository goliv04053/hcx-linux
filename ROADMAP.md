# Roadmap

What HCX for Linux still lacks, in order of priority. The list comes from comparing the
interpreter with the *HyperTalk Reference 2.4*, from the comparison with pgostation's original
HCX, and from testing real stacks. Want to help? See [How to help](#how-to-help) at the end.

*Português: esta é a lista do que ainda falta no HCX para Linux. Issues e pull requests em
português também são bem-vindos.*

## What already works

- HyperCard 1.x and 2.x stacks, MacBinary, BinHex, AppleSingle/AppleDouble and HFS disk images.
- StuffIt (1.5 to 5), Compact Pro and DiskDoubler archives, self-extracting ones included, and
  disk images inside archives.
- A HyperTalk interpreter, with comparisons, `sort`, `find` and dates checked against the real
  HyperCard 2.2.
- About 80 externals (XCMDs and XFCNs, about 150 names counting the aliases) rewritten in Python,
  most of them checked against the original 68000 code (list in the
  [README](README.md#hypertalk-and-externals)).
- AddColor colors, QuickDraw pictures (PICT), Mac sounds (MACE and IMA), speech.
- Mac fonts and the Home stack from a Mac disk of your own, KanjiTalk fonts for Japanese stacks.
- Interface in English, Brazilian Portuguese, Spanish and Japanese.
- Tested with the HyperCardVol1 and HyperCardVol2 collections (178 stacks), the Pantechnicon
  (847 stacks) and the HyperCard section of the University of Michigan Mac archive (869 stacks).

## Next

In this order:

- [ ] More externals rewritten natively: GetDocs, GetCreator, dayMonthName, FlashRect,
      IntersectRect, XDiskSpace, Resources, IconName and SndExists.
- [ ] HyperCard's sounds and effects: `flash`, `dial`, `drag` and `play` with notes and tempo
      (`play "harpsichord" tempo 200 "c4 d e"`), using the stack's own `snd ` resources.
- [ ] xMultiScript.

## Stacks that react to the user

Today the window sends only `mouseDown` and `mouseUp` to scripts. Many stacks depend on the other
system messages.

- [ ] Send `mouseEnter`, `mouseWithin`, `mouseLeave` and `mouseStillDown` to buttons and fields.
- [ ] Send `keyDown`, `arrowKey`, `returnKey`, `enterKey`, `tabKey`, `functionKey`, `controlKey`
      and `commandKeyDown` when the user types, so scripts can catch them. Today the arrow keys
      change cards directly, without going through the scripts.
- [ ] Send `openField`, `closeField`, `exitField`, `returnInField` and `enterInField` while a
      field is edited.
- [ ] `mouseDoubleClick`.
- [ ] A Message Box to type HyperTalk commands, as on the Mac.
- [ ] Keys in games: externals that read the key being pressed while a script runs.
- [ ] `select` (text, lines and objects) and `choose tool` from scripts.
- [ ] `move`.

## Files and editing

- [ ] HFS+ (Mac OS Extended) disk images.
- [ ] Create and delete cards, from the menu and from scripts (`doMenu "New Card"`,
      `delete this card`, `create card`).
- [ ] Cut, copy and paste cards.
- [ ] `create stack` and `save stack as`.
- [ ] `print field`, `print` of an expression and report printing (`open report printing`).
- [ ] A script editor (today scripts can only be read, in the inspector).
- [ ] A minimal Home stack, for stacks that ask Home for the user name or folders.
- [ ] Bitmap fonts stored inside the stack itself (FONT and NFNT resources).
- [ ] QuickTime: QTPict and the movie externals.

## Later

- [ ] Paint tools (pencil, brush, shapes) and the script commands that use them
      (`choose brush tool`, `drag`, `the brush`, `the pattern`...).
- [ ] `export paint` and `import paint`.
- [ ] Debugger: checkpoints, Message Watcher, Variable Watcher.
- [ ] Flatpak and other packages.
- [ ] StuffIt X (`.sitx`).

## Not planned

- AppleEvents and AppleScript (`request ... from program`, `reply`, `send ... to program`,
  `do ... as AppleScript`): they don't exist on Linux. The commands are accepted and do nothing.
- Externals that depend on old Mac hardware (dialing through the modem, for example).

## How to help

- **Test stacks:** open your stacks and tell what didn't work in an issue, with the name of the
  stack and, if you can, a link to it.
- **See what a stack is missing:** run `HCX_DEBUG=1 ./HCX-x86_64.AppImage stack.img` in a
  terminal. Each command, external or function that HCX doesn't know yet appears as
  `hcx: unhandled: ...`, and script errors as `hcx: script error: ...`. Paste those lines into
  the issue.
- **Translate:** see [TRANSLATING.md](TRANSLATING.md).
- **Program:** pick an item from this list and send a pull request. See
  [CONTRIBUTING.md](CONTRIBUTING.md).
