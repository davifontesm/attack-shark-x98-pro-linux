#!/usr/bin/env bash
# Removes the app and (with sudo) its udev rule. Your profiles/macros in ~/.config/attack-shark-x98 are kept.
set -euo pipefail
APP_ID="io.github.attacksharkx98"
rm -rf "$HOME/.local/share/attack-shark-x98" "$HOME/.local/bin/attack-shark-x98"
rm -f "$HOME/.local/share/applications/$APP_ID.desktop" \
      "$HOME/.local/share/icons/hicolor/scalable/apps/$APP_ID.svg" \
      "$HOME/.local/share/icons/hicolor/512x512/apps/$APP_ID.png"
update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
gtk-update-icon-cache -q "$HOME/.local/share/icons/hicolor" 2>/dev/null || true
if [ -e /etc/udev/rules.d/71-attack-shark-x98.rules ]; then
  sudo rm -f /etc/udev/rules.d/71-attack-shark-x98.rules && sudo udevadm control --reload-rules
fi
echo "Removed."
