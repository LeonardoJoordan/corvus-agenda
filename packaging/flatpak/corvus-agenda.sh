#!/bin/sh
# Os dados são os da versão AppImage, nas pastas de sempre (o manifesto só libera as da agenda).
export XDG_DATA_HOME="${HOST_XDG_DATA_HOME:-$HOME/.local/share}"
export XDG_CONFIG_HOME="${HOST_XDG_CONFIG_HOME:-$HOME/.config}"
exec python3 /app/share/corvus-agenda/main.py "$@"
