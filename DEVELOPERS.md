# Attack Shark X98 PRO — notes for developers

This app is a GTK front end for the X98 PRO. **The protocol is not ours:** it comes from
[sharkfin](https://github.com/dniminenn/sharkfin) by JR Lanteigne (GPL-3.0-or-later), whose
[`docs/PROTOCOL.md`](https://github.com/dniminenn/sharkfin/blob/main/docs/PROTOCOL.md) documents the ROYUAN controller
family in depth, with firmware addresses. Read that document for the full picture. This file lists what this app uses,
how it uses it, and what is still unconfirmed. **Nothing here has been tested on a real X98 PRO yet.**

Versions up to the git tag `x98-plain-final` were a different app, for the plain X98 (`1a2c:a034`, no screen), built
from static analysis of the official Windows app. That protocol (`AA 55 CC 33` packets) has nothing in common with
this one.

## 1. Identifying the keyboard

* USB vendor `3151` (ROYUAN). Cable product IDs: `4015`, `5002`, `5056`. The 2.4 GHz receiver is also `3151:…`.
* The app opens only hidraw nodes whose report descriptor has a vendor collection (usage page `0xFFFF`, usage 1 or 2)
  **and** 64 bytes of feature data without a report ID (`hid.has_settings_report`, the same check as sharkfin's).
* Identify: `0x8F` → `[0x8F, id (u32 LE)…]`. A reply equal to the request with byte 3 = `0xFF` is a refusal. The ID
  decides everything (sharkfin `devices.json`):

| id | name in the vendor table | family | key layout | knob | screen pictures |
|---|---|---|---|---|---|
| 1996 | `yc3121_sg9012_3m_soc` | yc500 | `Common98_SG9012` | volume, fixed | yes (u16 length) |
| 2934 | `yc3123_sg_sg9012_3m_1k` | gen2 | `Common98_SG9012` | slots 109 right, 108 left, 102 press | yes (u32 length) |
| 4109 | `ry6602_sg_9012_3m_1k` | gen2 | `Common98_SG9012_V2` | slots 115 right, 114 left, 116 press | experimental (u16 length) |

  An unknown ID is shown as "not recognised" and nothing is written.

## 2. Transport

* 64-byte feature reports, report ID 0 (hidraw `HIDIOCSFEATURE`/`HIDIOCGFEATURE` with `00` + 64 bytes).
* At least 12 ms between writes (faster stalls the endpoint).
* Checksum: `0xFF − (sum & 0xFF)`. Most commands: byte 7 over bytes 0..6. `SET_LEDPARAM` (`0x07`): byte 8 over 0..7.
  Data and clock fields sit after the checksum.
* Round trip: send, then read up to 5 times (sleeping 10, 20, 30… ms) until byte 0 echoes the opcode. Bulk reads
  (key maps, macros) return raw 64-byte pages with no echo.
* **Receiver relay:** the receiver answers `0xF7` (status: [0] reply ready, [1] keyboard battery %, [3]==0 keyboard
  online, [5]==1 can send, [6] kind 1/2/3), `0xF6 [10]` (select the keyboard) and `0xFC` (release the reply). An
  exchange polls `F7` until "can send" (500 ms), selects once, sends, polls `F7` until "reply ready" (1 s), sends `FC`
  and reads. The battery level only exists there; by cable the app shows "charging".
* Bluetooth has no configuration channel.

## 3. Commands the app sends

The two families reuse opcodes for different things, so every opcode comes from a per-family table
(`protocol.FAMILY`), never from a guess.

| what | yc500 (1996) | gen2 (2934, 4109) |
|---|---|---|
| profile set/get | `05` / `85` (reply[1]) | `04` / `84` |
| key map read (8 pages) | `89 [profile, page]` | `8A [profile, FF, page, 0]` |
| Fn layer read | `90 [profile, page]` | `90 [0, profile, FF, page]` |
| one key | `13 [profile, slot]` + entry at 8 (Fn: `15`) | `0A [profile, slot, 0, 0, 1, 0]` + entry at 8 (Fn: `10 [0, profile, slot]`) |
| whole layer | `09`/`10 [profile, F8, 1, page]` + 56 bytes, 9 pages | `0A [profile, FF, page, len, last]` + data, 10 pages |
| debounce (1..10) | `11 [0, v]` / `91` (value at 2) | `06 [v]` / `86` (value at 1) |
| sleep times | `12` / `92` (reply at 1) | `11` / `91` (reply at 8) |
| macro write | `16 [slot, page, 56, last]` | `0B [slot, page, 56, last]` |
| factory reset | `02` | `01` |

Shared: `07`/`87` lighting, `8B [slot, page]` macro read, `0C` per-key colours, `28` clock, `A5`/`25` screen picture.

**Never sent:** `0xAC` and `0x2C` (flash / display erase), `0x7F`, `0x30`, `0x31` (boot and firmware update). The
transport refuses them (`protocol.FORBIDDEN`). Factory reset, clock and pictures are sent by cable only.

### 3.1 Lighting — `07`

`[07, mode, speed, brightness, option<<4 | flag, R, G, B, ck8]`.
* flag 7 = the colour in R, G, B; 8 = rainbow. White goes as `FA FA FA`; anything darker than 8 is raised to 8 (black
  would turn the light off; "off" is a separate bit).
* speed 0..4 in the app is inverted on the wire: yc500 sends `5 − s`, gen2 `4 − s`. Brightness 0..4.
* Effects: 1 static, 2 breathing, 3 spectrum (no colour), 4 wave (right/left/down/up), 5 ripple, 6 star dots, 7 flow
  (zigzag/spiral), 8 key trail, 9 layers, 10 sine, 11 spring (outward/inward), 12 neon (right/left), 13 custom,
  14 radiant, 15 loop (CCW/CW), 16 colour grid, 17 snowfall, 18 meteor, 19 silent snow.
* Reading back (`87`): a nibble 0..6 means one of the preset colours (red, orange, yellow, green, cyan, blue, magenta).

### 3.2 Per-key colours — `0C`, then mode 13

* yc500: `[0C, 0, 0x80, 0x01, page, 0]` + 56 bytes, 7 pages, 384 bytes (128 slots × RGB).
* gen2: `[0C, 0, FF, page, len, last]` + data, 7 pages, 378 bytes (126 slots).
* Then `07` with mode 13 and RGB `(0, 200, 200)`. This goes to flash: 100 ms between pages, 2 s settle, 10 s between
  uploads. Reading them back is not reliable, so the app keeps the colours on the computer, per on-board profile.

### 3.3 Keys

* 128 slots × 4 bytes per layer. The app numbers keys by revision 1996's slots (`KEYS`, `DEFAULT_ENTRY` in
  `x98/layout.py`, from sharkfin's `Common98_SG9012`). The same picture does **not** mean the same wiring: in the
  official web app's driver each revision has its own factory key map (`defaultMatrix`), and 2934 moves 20 keys
  (F1–F12, Del, Win, Alt, numpad 0 . - + Enter) and 4109 moves 19. `BOARD_SLOTS` maps the app's slot to the board
  slot per revision, and `KNOB_BOARD` does the same for the knob (logical 102 right, 108 left, 120 press). Every
  read and write goes through that map (`Worker.slot_map`). The vendor offers knob settings on 2934 and 4109 only.
* Entries (`keycodes.to_entry` / `from_entry`):
  * `[0, mod, usage, mod2]` key or shortcut (modifiers as usages `E0..E3`);
  * `[3, 0, lo, hi]` consumer usage (Vol+ `E9`, Vol− `EA`, mute `E2`, play `CD`…);
  * `[1, 0, b, c]` mouse (`F0..F4` buttons, `F5` wheel, `F6`/`F7` moves);
  * `[9, mode, macro, 0]` macro (0 repeat, 1 toggle, 2 hold);
  * `[10, id, 0, 0]` keyboard function (1 Fn, 3 Win lock, 9 light on/off, 8 battery…);
  * all zero: dead key on the normal layer, "same as normal" on the Fn layer.
* Writing: the app compares with what it read and writes only changed slots, one by one (400 ms apart), then reads the
  layer back. If a slot did not land (some yc500 firmware lacks single writes), or more than 10 slots changed, it
  sends the whole layer instead. Through the receiver, single writes only reach the active profile, which is the only
  one the app edits.
* Inferring slots from the factory entries a board reports (as sharkfin does for layouts without slot numbers) is
  still in `device.py` behind `infer_slots`, but no revision needs it now that the vendor's maps are known.

### 3.4 Macros

50 slots × 256 bytes: u16 LE repeat count, then events: `[code, pressed<<7 | delay]` when the delay is 1..127 ms,
otherwise `[code, pressed?0x80:0, delay u16 LE]`; four zero bytes end it. Codes are HID usages `04..EF` and mouse
buttons `F0..F4` (left, right, middle, back, forward); a pointer move is `[F9, delay, dx i8, dy i8]` (delay ≤ 255 ms). Written page by page (56 bytes), up to the
last non-empty page. On connect the app reads every macro a key uses and puts it in its list (names stay local).

### 3.5 Screen

* Clock: `28` with year (big-endian) at bytes 8–9, then month, day, hour, minute, second.
* Picture (cable only, 1996 and 2934): 240 × 135, RGB565 big-endian, **column by column**. Announce
  `[A5, slot, 1 frame, 0, len lo, len hi, 0, ck]` with the box (0, 0, w, h) low bytes at 8..11, high bytes at 12..15,
  length bytes 2–3 at 16–17; poll it until reply[1] == 1 (10 × 100 ms); then pages `[25, slot, 1, 0, page lo, page hi,
  len, ck]` + 56 bytes, 5 ms apart (1158 pages); then 2 s to settle. Still pictures only.
* No page is sent unless the announce is answered with reply[1] == 1.
* The announce fields, from the vendor driver: [1] frame, [2] frame count, [3] delay in ms, [4..5] and [16..17]
  length, [8..15] box (left, top, right, bottom; right/bottom exclusive), [18] layer. A still picture is frame = its
  slot, count 1, delay 0.
* Animated GIF (cable only), as the vendor's site sends it: every frame is cropped to the union of the non-black
  pixels' boxes over all frames; one announce with frame 0, the count, the delay (average, ms, ≤ 255), the length
  of one frame, that box and layer 0; then each frame's pages with byte 1 = frame number, 2 = count, 3 = delay, the
  page index restarting at 0. 2 frames minimum; the vendor's maximum for a 240 × 135 screen without a `memorySize`
  is (7 MiB − 4 KiB) / 64 KiB − 5 = 106. GIFs are decoded with GdkPixbuf (`x98/pictures.py`, which counts frames by
  walking the GIF blocks).
* Screen language: `27 [1]`, offered by the vendor on 2934 only (`canSwitchLanguage`); its button always sends 1,
  so it is a switch, not a setting.
* Not offered by the vendor for any X98 PRO revision, so not here: weather (`2A`, three days of temperature and
  condition, unit at byte 14; only the yc500 driver implements it) and PC stats (`22`: disk, memory, CPU use and
  temperature, network). The "screen effect" and picture-index opcodes listed for older yc500 boards are not in the
  X98 PRO drivers.
* 4109 (`ry6602`) is **experimental here, refused by sharkfin**: no ry6602 firmware image has been read. What
  supports trying: its vendor record declares the same screen (240 × 135, mode 16, 5 layers); the vendor's web
  uploader builds these packets from the record for every board; and the frame this app sends satisfies every parser
  sharkfin documents at once (length ≤ 65535 in bytes 4–5 and again as u32 with 16–17, box < 256 in the low bytes).
  The announce erases nothing on the parsers that were read. On ry5088, the gen2 lineage that forwards frames to a
  display chip, busy pages are dropped silently, so the app spaces pages 15 ms apart on 4109 and treats it as u16.

### 3.6 Settings

Debounce 1..10. Sleep: four u16 LE seconds (sleep BT, sleep 2.4G, deep BT, deep 2.4G), written at bytes 8..15; the app
sets BT and 2.4G to the same values. Game mode is the Win key's slot set to zero.

* Host-OS auto-detect, both families: `17 [0|1]`, read `97` → reply[1] == 1.
* Keyboard options, **yc500 (1996) only**: read `86 [0]`, write `06 [0, flags, fn, power]`. Flags (reply[2]): bit 0
  Win lock, bit 1 macOS mode (read-only, switched on the keyboard), bit 3 WASD swap, bit 4 backlight off, bit 5 side
  light; the app re-reads before writing and keeps the high bits, bytes 3–4 and the side-light bit. gen2 has a
  `09`/`89` pair whose bits nobody has decoded: not used (as in sharkfin).

### 3.7 Backup

A JSON file (`app: attack-shark-x98-pro`, `device_id`) with the raw 512-byte base and Fn layers of the 3 profiles,
the raw blobs of the macros they use, lighting, debounce, sleep, auto-detect and (1996) options. Saving and restoring
need the cable (whether the receiver relays reads of the other profiles is not evidenced); restoring checks the whole
file first and refuses another revision's file; it writes changed macros, then per layer the changed slots one by one
(checked by reading back) or the whole layer when more than 10 changed, then the profile, lighting and settings. A
yc500 whole-layer write carries 9 × 56 = 504 bytes, so slots 126–127 are never written that way.

## 4. How the app works

* `x98/device.py` — a worker thread. Finds the keyboard (cable before receiver), identifies it, reads the active
  profile (lighting, both key layers, debounce, sleep, used macros) and hands it to the UI (`on_sync`). It polls every
  5 s: battery and "asleep" through the receiver, and the active profile, so Fn+1/2/3 on the keyboard makes the app
  read again. Writes are paced like sharkfin (`KEY_GAP` 0.4 s, `LIGHT_GAP`/`SETTING_GAP` 1 s, flash 0.1 s / 2 s / 10 s).
* `x98/ui.py` — the window. Controls are locked unless the state is "connected". What the keyboard holds is kept as a
  snapshot; edits are compared with it and the differences are written 450 ms after the last change.
* `x98/protocol.py` — packet builders and parsers, no I/O. `x98/hid.py` — hidraw discovery and feature reports.
* `x98/layout.py` — keys (HID usage, label, slot, rectangle on `keyboard.png`, locked), factory entries, knob slots,
  screen/LED/knob positions on the picture, effect list, revisions.
* `x98/keyboard_widget.py` — draws the picture, the selection, marks, the indicator LEDs, the live screen and the
  lighting preview. `x98/effects.py` — the preview animations.
* `x98/keycodes.py` — the function catalogue and the entry conversion. `x98/model.py` — the data the UI edits.
* `x98/profiles.py`, `x98/i18n.py` + `x98/lang_en.py` (source strings are Portuguese; every `tr()` string needs an
  English entry).

## 5. Testing without a keyboard

The worker was run against a simulated keyboard that answers the commands above the way sharkfin describes the
firmware (both families, plus a simulated receiver), and the window was driven against it:
* sync reads back profile, lighting, layers, Fn layer, macros (with mouse events), debounce, sleep, auto-detect and
  (1996) keyboard options;
* a backup is saved, the simulated keyboard is changed in every profile, and restoring makes it equal again; another
  revision's file, a bad file and the receiver are refused;
* single-slot writes, the whole-layer fallback, Fn writes, macros, lighting and settings land and read back the same;
* profile switching re-reads; the receiver path reports battery and "asleep"; factory reset is refused over the air;
* no forbidden opcode is ever sent; with no keyboard every control is locked.

This proves the app follows the documented protocol, not that the documentation matches every X98 PRO.

## 6. Checklist on a real X98 PRO

1. `lsusb | grep -i 3151` and menu ⋮ → Save diagnostics: which hidraw nodes have the settings collection.
2. Connect by cable: the device ID at the top right; the clock on the keyboard's screen should be set.
3. The app should show the keyboard's current effect, colour, brightness and speed. Change them and watch.
4. Remap one key, then a Fn-layer key; Fn+1/2/3 on the keyboard should switch the app's profile buttons.
5. Custom mode: paint a few keys (wait for the 10 s pacing).
6. A macro on a key (one with a mouse click and a pointer move too); game mode; debounce; sleep; auto-detect.
   On 1996: Win lock, WASD swap and backlight off.
7. Receiver: the battery percentage; let it sleep and wake it.
8. Screen page (cable): send a picture to slot 1, then a GIF. On 4109 this is the experimental path: report whether
   it shows. On 2934 press the language switch.
   Remap F1 and the knob press, and check that they are the keys that change.
9. Save a backup, change something, restore it.
10. Factory reset (cable).

## 7. Credits

* Protocol, device table, layouts and timing: [sharkfin](https://github.com/dniminenn/sharkfin), © JR Lanteigne,
  GPL-3.0-or-later.
* Per-revision key and knob wiring, the animation and screen-language commands, and which screen features the
  official app offers for the X98 PRO: read from the official web app's driver code (December 2026); only facts are
  taken, no code.
* Keyboard picture: AI-generated render made from a product photo.
