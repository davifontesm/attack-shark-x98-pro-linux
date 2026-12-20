# Attack Shark X98 PRO for Linux

An unofficial desktop configurator for the **Attack Shark X98 PRO** keyboard (the 98-key model with the little screen
and the knob) on Linux. GTK 4 / libadwaita, dark theme, English and Portuguese (BR).

There is no official Linux app; the official configurator is a web page. The protocol comes from
[**sharkfin**](https://github.com/dniminenn/sharkfin) by JR Lanteigne (GPL-3.0-or-later), an open-source configurator
for keyboards with the same ROYUAN controller, which documents it in detail. This app is a GTK front end built on that
work, made to look and behave like its sibling for the Attack Shark R1 mouse. sharkfin itself also runs on Linux and
supports the X98 PRO: try it too.

<p align="center">
  <img src="docs/screenshots/keys.png" width="49%" alt="Key remapping">
  <img src="docs/screenshots/lighting.png" width="49%" alt="Lighting">
</p>

> **Not tested on a real keyboard yet.** Every packet follows sharkfin, which has run them on other ROYUAN boards, and
> the app was tested against a simulated keyboard, but none of it has been confirmed on a real X98 PRO. The app never
> updates firmware and never sends the erase or boot commands. Not affiliated with Attack Shark; "Attack Shark" and
> "X98" are their names. Use at your own risk.

## Features

* **Reads the keyboard when it connects.** The app shows what the keyboard really holds (lighting, key functions,
  macros, debounce, sleep times) and what you change is written right after you change it. There is no Apply button.
* **Three on-board profiles:** switch the active one from the app (or with Fn+1/2/3 on the keyboard: the app notices
  and reads it again).
* **Keys:** remap any key on the normal layer and on the **Fn layer**. A key can become:
  * another key or a shortcut (up to two modifiers; capture it by pressing it, or pick it from a list);
  * a ready-made shortcut (copy, paste, lock screen, switch windows…);
  * a **media or app function** (play/pause, volume, mute, calculator, mail, browser back/forward…);
  * a **mouse function** (clicks, back/forward buttons, wheel, pointer moves);
  * a keyboard function (Fn, lock the Win key, light on/off, show the battery…);
  * a macro (repeat, toggle or hold), or nothing at all.
* **Knob:** on the revisions where it can be changed, click its right or left side on the picture to choose what each
  turn does (volume up/down by default), or its middle for what pressing it does (mute by default).
* **Macros:** record key sequences with their real timing, add mouse clicks (any button) and pointer moves, and put
  them on a key.
* **Lighting:** the 18 built-in effects with brightness, speed and direction, **any colour** or rainbow, and a
  **Custom** mode where you paint each key any colour.
  * An **animated preview** of the chosen effect plays on the keyboard picture, with the light coming out around the
    keys. The effects run in the keyboard, so the preview is a recreation, not an exact copy. It starts off: turn it
    on with the switch above the picture.
* **Screen:** the picture shows the keyboard's screen live (date, time, battery, connection and profile). The **Screen**
  page sets the keyboard's clock (automatically when the cable is plugged in, like the official app) and sends your
  own pictures to its 5 picture slots (240 × 135, cable only) and an **animated GIF** (2 to 106 frames, cable only).
  On revision 2934 it also has the official app's **screen language** switch (English/Chinese).
* **Indicator LEDs** on the picture: Num Lock and Caps Lock follow the computer's real state, W lights when game mode
  locks the Win key, and the battery LED lights while charging or when the battery is low.
* **Settings:** debounce, light-off and deep-sleep times, **game mode** (disables the Win key in the keyboard itself),
  **automatic Windows/macOS detection**, factory reset. On revision 1996 also the keyboard's own options: lock the Win
  key, swap WASD with the arrows, backlight off, and which mode (Windows/macOS) it is in.
* **Keyboard backup:** save the keyboard's three profiles (normal and Fn keys), the macros they use, the lighting and
  the settings to one file, and restore it later (only what differs is written; both by cable only). Per-key colours are not
  included: the keyboard cannot report them.
* **Profiles** saved on your computer, with import/export (JSON).

<p align="center">
  <img src="docs/screenshots/screen.png" width="49%" alt="Screen page">
  <img src="docs/screenshots/settings.png" width="49%" alt="Settings">
</p>

### Revisions

The X98 PRO has been sold with three different controllers. The app asks the keyboard which one it is and refuses to
write to anything it does not know.

| Device ID | USB ID (cable) | Command set | Knob can be changed | Pictures on the screen |
|---|---|---|---|---|
| 1996 | `3151:4015` | yc500 | no (volume) | yes |
| 2934 | `3151:5002` | gen2 | yes (turn and press) | yes |
| 4109 | `3151:5056` | gen2 | yes (turn and press) | experimental (see below) |

The three revisions wire about 20 keys (F1–F12, Del, Win, Alt and some numpad keys) and the knob to different
positions. The app knows each revision's wiring, taken from the official web app's factory key maps.

What the official app offers for this keyboard's screen is the clock, pictures, animations and (2934) the language
switch, and all of those are here. It has weather and PC-stats commands too, but does not offer them for the X98 PRO.

Pictures on 4109 are **experimental**. Its vendor record declares the same screen as the other two (240 × 135,
RGB565, 5 slots) and the official website sends pictures to every board the same way, but nobody has read this
controller's firmware or tried it yet (sharkfin refuses it for that reason). The app sends the picture only if the
keyboard answers that it is ready, and spaces the pages more. If it does not show up, please open an issue.

### What works in each connection mode

| | USB cable | 2.4 GHz receiver | Bluetooth |
|---|---|---|---|
| Keys, macros, lighting, settings, profiles | yes | yes | — |
| Battery level | — (shows "charging") | yes | — (your system's Bluetooth settings show it) |
| Clock, screen pictures, factory reset | yes | — | — |

Over Bluetooth the keyboard has no configuration channel. Configure it by cable or receiver; the settings are stored in
the keyboard and stay when you switch to Bluetooth.

Not available yet: animated (GIF) pictures and the screen's language and display options. The per-key colours of the
Custom mode cannot be read back from the keyboard, so the app keeps them on your computer.

## Install

Requirements: Python 3, GTK 4, libadwaita and PyGObject.

```bash
# Fedora
sudo dnf install python3-gobject python3-cairo gtk4 libadwaita
# Debian / Ubuntu  (package names given from memory, not tested)
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1
# Arch             (package names given from memory, not tested)
sudo pacman -S python-gobject python-cairo gtk4 libadwaita

git clone https://github.com/davifontesm/attack-shark-x98-pro-linux.git
cd attack-shark-x98-pro-linux
./install.sh
```

`install.sh` installs the app for your user: the files go to `~/.local/share/attack-shark-x98`, and you get a menu
entry and the `attack-shark-x98` command. It also installs the udev rule `data/71-attack-shark-x98.rules` once, with
`sudo`. The rule gives the logged-in user access to the hidraw nodes of vendor `3151` (the keyboard and its receiver),
like sharkfin's rule; the app itself only opens the 64-byte settings collection. Replug the keyboard or the receiver if
the app says it has no permission.

To try the app without installing, run `./attack-shark-x98` from the repository. `./uninstall.sh` removes everything
except your profiles, macros and screen pictures in `~/.config/attack-shark-x98/`.

Made on Fedora (GNOME, Wayland). It is a GTK/libadwaita app, so it keeps its own dark look on other desktops (for
example KDE); other desktops and distributions have not been tested.

### Is my keyboard this one?

```bash
lsusb | grep -i 3151
```

`3151:4015`, `3151:5002` or `3151:5056` on the cable is an X98 PRO. The receiver also shows up as `3151:…`.

The plain **X98** (no screen, `1a2c:a034`) uses a different protocol. Versions of this app up to the tag
`x98-plain-final` were written for it, from the official Windows app; they are still in the git history.

### Notes

* **Nothing changes while the keyboard is away.** Without the cable or the receiver, every control that changes the
  keyboard is locked. Nothing is kept to be written later, so connecting the keyboard never changes it by surprise: the
  app reads it and shows what it has.
* **Writes are paced** like in sharkfin (a few hundred milliseconds between key writes, 10 seconds between per-key
  colour uploads, which go to the keyboard's flash memory). The text next to the status shows "Saving…" and then
  "✓ Saved to the keyboard".
* **Fn layer.** An empty Fn slot means the key does the same as on the normal layer. The Fn key itself cannot be
  changed.
* **Keyboard picture:** `x98/keyboard.png` is an AI-generated render made from a product photo of the X98 PRO. If you
  are a rights holder and want it removed, open an issue.

## Troubleshooting

| Symptom | What to check |
|---|---|
| "● No access permission" | Run `./install.sh` again (it installs the udev rule) and unplug/replug the keyboard or receiver. The rule uses `uaccess`, so it needs a local desktop login (not SSH). |
| "● Keyboard not found" | `lsusb \| grep -i 3151` should list the keyboard or its receiver. Use the cable or the receiver: Bluetooth has no configuration channel. |
| "● Keyboard asleep" | The receiver is there but the keyboard is off or sleeping. Press a key. |
| "● Keyboard not recognised" | The keyboard answered with a device ID the app does not know. Nothing is written; please open an issue with the ID. |
| "⚠ Not saved" | The last write failed. Change anything again or replug the keyboard to retry. |
| Something looks wrong after a write | Settings → Restore factory defaults (cable). Then open an issue (see below). |

## Reporting problems

Please open an issue with:
* what you did, what the app showed and what the keyboard did;
* the connection mode, the device ID shown at the top right, and the output of `lsusb | grep -i 3151`;
* the file from menu ⋮ → **Save diagnostics…**: the keyboard's USB interfaces and report descriptors, without serial
  numbers.

## For developers

[`DEVELOPERS.md`](DEVELOPERS.md) explains how the app is built, which parts of sharkfin's protocol it uses, how it reads
and writes the keyboard, how it was tested without hardware, and what to check on a real X98 PRO.

## License

GPL-3.0-or-later — see [LICENSE](LICENSE). The protocol knowledge comes from sharkfin (GPL-3.0-or-later, © JR
Lanteigne).
