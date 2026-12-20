#!/usr/bin/env bash
# Installs the app for your user and (once, with sudo) the udev rule that lets you talk to the keyboard.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/share/attack-shark-x98"
APP_ID="io.github.attacksharkx98"
RULE=/etc/udev/rules.d/71-attack-shark-x98.rules

command -v python3 >/dev/null || { echo "python3 not found"; exit 1; }
python3 -c "import gi; gi.require_version('Adw','1'); gi.require_version('Gtk','4.0'); import cairo" 2>/dev/null || {
  echo "Missing dependencies (PyGObject, GTK 4, libadwaita, pycairo)."
  echo "  Fedora:        sudo dnf install python3-gobject python3-cairo gtk4 libadwaita"
  echo "  Debian/Ubuntu: sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-4.0 gir1.2-adw-1"
  echo "  Arch:          sudo pacman -S python-gobject python-cairo gtk4 libadwaita"
  exit 1; }

mkdir -p "$DEST" "$HOME/.local/bin" "$HOME/.local/share/applications" \
         "$HOME/.local/share/icons/hicolor/scalable/apps" "$HOME/.local/share/icons/hicolor/512x512/apps"
rm -rf "$DEST/x98"
cp -r "$HERE/x98" "$HERE/attack-shark-x98" "$DEST/"
find "$DEST" -name __pycache__ -prune -exec rm -rf {} +
ln -sf "$DEST/attack-shark-x98" "$HOME/.local/bin/attack-shark-x98"
cp "$HERE/data/$APP_ID.svg" "$HOME/.local/share/icons/hicolor/scalable/apps/"
cp "$HERE/data/$APP_ID.png" "$HOME/.local/share/icons/hicolor/512x512/apps/"
cp "$HERE/data/$APP_ID.desktop" "$HOME/.local/share/applications/"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
# Without an index.theme the cache update above does nothing, and GNOME only rescans icons when the
# theme folder itself changes: touch it so the new icon shows up without logging out.
touch "$HOME/.local/share/icons/hicolor"

if ! cmp -s "$HERE/data/71-attack-shark-x98.rules" "$RULE" 2>/dev/null; then
  echo "Installing the udev rule (asks for your password)…"
  sudo install -m 0644 "$HERE/data/71-attack-shark-x98.rules" "$RULE"
  sudo udevadm control --reload-rules
  sudo udevadm trigger --subsystem-match=hidraw --action=change
  echo "If the app says 'no permission', unplug and replug the keyboard or its receiver."
fi
echo "Done! Open 'Attack Shark X98 PRO' from your app menu, or run: attack-shark-x98"
