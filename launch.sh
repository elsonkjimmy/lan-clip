#!/usr/bin/env bash
set -u

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CMD="python3 '$APP_DIR/server.py'; status=\$?; if [ \$status -ne 0 ]; then echo; echo 'Erreur (code '\$status'). Appuyez sur Entrée pour fermer.'; read -r _; fi"

if command -v kitty >/dev/null 2>&1; then
  exec kitty --title "LAN Clip" sh -c "$CMD"
elif command -v alacritty >/dev/null 2>&1; then
  exec alacritty --title "LAN Clip" -e sh -c "$CMD"
else
  exec sh -c "$CMD"
fi
