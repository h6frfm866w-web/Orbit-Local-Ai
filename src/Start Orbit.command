#!/bin/bash
# Starts Orbit on a Mac. Keep this window open while you use Orbit; close it (or press Control-C) to quit.
cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"
PY="$ROOT/app/venv/bin/python"
printf '\033]0;Orbit\007'
if [ ! -x "$PY" ]; then
    echo "Orbit isn't installed yet. Double-click 'Install Orbit.command' first."
    echo "Press Return to close."; read -r _; exit 1
fi
exec "$PY" "$ROOT/app/server.py" --open
