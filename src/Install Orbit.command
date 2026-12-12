#!/bin/bash
# Nyvorra for Mac: installer. Double-click this file, or in Terminal type: bash "Install Orbit.command"
# Everything goes inside this folder (plus a small Nyvorra app in your Applications folder).
# Run it again any time to finish downloads that didn't complete.

cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"
APP="$ROOT/app"
RT="$ROOT/runtime"
mkdir -p "$RT" "$ROOT/installer" "$APP/data"
LOG="$ROOT/installer/install-log.txt"
exec > >(tee -a "$LOG") 2>&1
printf '\033]0;Installing Nyvorra\007'

say()  { printf '%b\n' "$1"; }
ok()   { printf '\033[32m%s\033[0m\n' "$1"; }
warn() { printf '\033[33m%s\033[0m\n' "$1"; }
step() { printf '\n\033[1;36m[%s/7] %s\033[0m\n' "$1" "$2"; }
quit() {
    printf '\n\033[31m%s\033[0m\n' "$1"
    say "The details are in installer/install-log.txt. Fix the problem, then run this installer again."
    say "Press Return to close."; read -r _; exit 1
}
fetch() {   # fetch URL FILE: download with retries and a progress bar
    local i
    for i in 1 2 3; do
        if curl -fL --retry 3 --connect-timeout 30 --progress-bar -o "$2" "$1"; then return 0; fi
        warn "  Download failed, trying again ($i)..."
        sleep 3
    done
    return 1
}

say ""
say "   ____         __    _  __"
say "  / __ \\  ____ / /_  (_)/ /_"
say " / / / / / __// __ \\/ // __/"
say "/ /_/ / / /  / /_/ / // /_"
say "\\____/ /_/  /_.___/_/ \\__/   installer for Mac"
say ""
say "Started $(date)"

# ------------------------------------------------------------------------------------------
# Use at your own risk: asked once, before anything is downloaded.
if ! grep -q '"agreed"' "$APP/data/settings.json" 2>/dev/null; then
    say ""
    warn "  BEFORE YOU INSTALL - PLEASE READ"
    say "  Nyvorra is free software provided AS IS, with NO WARRANTY. You use it at your own risk."
    say "  - AI answers can be wrong or made up. Don't rely on them for medical, legal, money or safety decisions."
    say "  - It downloads 10 to 30 GB of AI models from other websites, each with its own licence."
    say "  - Making pictures and songs works the computer hard and makes it hot."
    say "  - The authors are not responsible for any damage, data loss or other problems."
    say "  Full terms: https://h6frfm866w-web.github.io/Orbit-Local-Ai/terms.html"
    say ""
    printf "  Type I AGREE and press Return to continue (anything else stops): "
    read -r ans
    case "$(printf '%s' "$ans" | tr '[:lower:]' '[:upper:]' | tr -s ' ')" in
        "I AGREE"|"I AGREE.") ok "  Thank you." ;;
        *) say "  OK, nothing was installed."; say "Press Return to close."; read -r _; exit 0 ;;
    esac
fi

[ "$(uname -s)" = "Darwin" ] || quit "This installer is for Mac. On Windows use 'Install Nyvorra.bat'."

# ------------------------------------------------------------------------------------------
# Already installed somewhere else? Then just update that one (seconds, no downloads).
OLD=""
LAUNCHER="$HOME/Applications/Nyvorra.app/Contents/MacOS/Nyvorra"
[ -f "$LAUNCHER" ] || LAUNCHER="$HOME/Applications/Orbit.app/Contents/MacOS/Orbit"   # installed before the rename
if [ -f "$LAUNCHER" ]; then
    OLD="$(sed -n 's|^open -a Terminal "\(.*\)/Start Orbit.command"$|\1|p' "$LAUNCHER" | head -1)"
fi
if [ -n "$OLD" ] && [ "$OLD" != "$ROOT" ] && [ -x "$OLD/app/venv/bin/python" ]; then
    say "Nyvorra is already installed on this Mac, in:"
    say "  $OLD"
    printf "Update that Nyvorra to this version (takes seconds, keeps your chats)? (y/n) "
    read -r ans
    case "$ans" in
        n*|N*) say "OK, installing a second copy here instead." ;;
        *)
            while curl -fs -m 2 http://127.0.0.1:7860/api/health >/dev/null 2>&1; do
                warn "Nyvorra is open. Close its Terminal window (the one that says Nyvorra is running), then press Return."
                read -r _
            done
            xattr -dr com.apple.quarantine "$ROOT" 2>/dev/null
            REQ_BEFORE="$(cat "$OLD/app/requirements.txt" 2>/dev/null)"
            mkdir -p "$OLD/app/ui" "$OLD/app/kit" "$OLD/app/update"
            cp -f "$APP"/*.py "$APP/requirements.txt" "$OLD/app/" || quit "Couldn't copy the new files."
            cp -f "$APP"/ui/* "$OLD/app/ui/" && cp -f "$APP"/kit/* "$OLD/app/kit/"
            [ -f "$APP/update/current.zip" ] && cp -f "$APP/update/current.zip" "$OLD/app/update/current.zip"
            [ -f "$ROOT/orbit-update.json" ] && "$OLD/app/venv/bin/python" "$APP/updater.py" --pack "$ROOT" \
                "$OLD/app/update/current.zip" 2>/dev/null
            cp -f "$ROOT/Start Orbit.command" "$ROOT/Install Orbit.command" "$OLD/" && chmod +x "$OLD"/*.command
            [ -f "$ROOT/READ ME FIRST.txt" ] && cp -f "$ROOT/READ ME FIRST.txt" "$OLD/"
            if [ "$REQ_BEFORE" != "$(cat "$APP/requirements.txt")" ] && [ -x "$OLD/runtime/uv/uv" ]; then
                say "Installing new libraries..."
                "$OLD/runtime/uv/uv" pip install --python "$OLD/app/venv/bin/python" -r "$OLD/app/requirements.txt"
            fi
            # The picture engine. The picture model itself (about 3 GB) Nyvorra gets by itself once it's open:
            # copied from your PC over the Wi-Fi when the PC has it, otherwise downloaded.
            OPY="$OLD/app/venv/bin/python"
            if [ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ]; then
                if ! "$OPY" -c "import torch" >/dev/null 2>&1 && [ -x "$OLD/runtime/uv/uv" ]; then
                    say "Installing the picture engine (PyTorch)..."
                    "$OLD/runtime/uv/uv" pip install --python "$OPY" "torch==2.7.1"
                fi
                say "Pictures: Nyvorra sets them up by itself once it's open (from your PC over the Wi-Fi, or the internet)."
            fi
            ok "Nyvorra is updated. Open Nyvorra again from Launchpad or the desktop."
            say "You can delete this new folder now: $ROOT"
            say "From now on, updates install from Settings, Updates (or by themselves from your PC)."
            say "Press Return to close."; read -r _; exit 0 ;;
    esac
fi

# ------------------------------------------------------------------------------------------
step 1 "Checking this Mac"
case "$ROOT" in *" "*) warn "  Note: the folder path has spaces. That's fine, just don't rename it after installing.";; esac
MACOS="$(sw_vers -productVersion)"
MAJOR="${MACOS%%.*}"
APPLE=0
[ "$(sysctl -n hw.optional.arm64 2>/dev/null)" = "1" ] && APPLE=1
MEM_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
CHIP="$(sysctl -n machdep.cpu.brand_string 2>/dev/null)"
[ -z "$CHIP" ] && CHIP="Apple chip"
if [ "$APPLE" = "1" ]; then
    if [ "$MEM_GB" -le 8 ]; then TIER=mac8
    elif [ "$MEM_GB" -le 16 ]; then TIER=mac16
    else TIER=mac32; fi
    UVARCH=aarch64
else
    TIER=macintel
    UVARCH=x86_64
fi
say "  macOS $MACOS, $CHIP, $MEM_GB GB memory"
if [ "$MAJOR" -lt 14 ] 2>/dev/null; then
    warn "  Nyvorra's AI engine needs macOS 14 (Sonoma) or newer. Update the Mac in System Settings,"
    warn "  General, Software Update, then run this installer again."
    quit "macOS $MACOS is too old for the AI engine."
fi
case "$TIER" in
    mac8)  say "  Setup: small fast models for 8 GB, plus pictures." ;;
    mac16) say "  Setup: balanced models for 16 GB, plus pictures." ;;
    mac32) say "  Setup: bigger models and better pictures for 24 GB or more." ;;
    macintel) warn "  This Mac has an Intel processor: chat, code, games and 3D work, but pictures are skipped." ;;
esac
FREE_GB=$(df -g "$ROOT" | awk 'NR==2 {print $4}')
say "  Free space: ${FREE_GB} GB"
if [ -n "$FREE_GB" ] && [ "$FREE_GB" -lt 16 ] 2>/dev/null; then
    warn "  Nyvorra needs about 15 GB. Free up some space first (for example empty the Trash)."
    printf "  Continue anyway? (y/n) "; read -r ans
    case "$ans" in y*|Y*) ;; *) exit 1;; esac
fi
# Files from an email or a download are marked as "from the internet". Nyvorra's own files are safe to run.
xattr -dr com.apple.quarantine "$ROOT" 2>/dev/null
chmod +x "$ROOT/Start Orbit.command" "$ROOT/Install Orbit.command" 2>/dev/null

# ------------------------------------------------------------------------------------------
step 2 "Getting a private copy of Python (only Nyvorra uses it)"
UV="$RT/uv/uv"
if [ ! -x "$UV" ]; then
    mkdir -p "$RT/uv"
    fetch "https://github.com/astral-sh/uv/releases/latest/download/uv-$UVARCH-apple-darwin.tar.gz" "$RT/uv.tgz" \
        || quit "Could not download the Python setup tool. Check the internet connection."
    tar -xzf "$RT/uv.tgz" -C "$RT/uv" --strip-components 1 && rm -f "$RT/uv.tgz"
    [ -x "$UV" ] || quit "Could not unpack the Python setup tool."
fi
export UV_PYTHON_INSTALL_DIR="$RT/python"
export UV_CACHE_DIR="$RT/uv-cache"
export UV_LINK_MODE=copy
VENV="$APP/venv"
PY="$VENV/bin/python"
if [ -x "$PY" ] && ! "$PY" -c "import sys" >/dev/null 2>&1; then
    warn "  The old Python copy is broken (was the folder moved?). Making a new one."
    rm -rf "$VENV"
fi
if [ ! -x "$PY" ]; then
    "$UV" python install 3.12 --python-preference only-managed || quit "Python could not be downloaded."
    "$UV" venv "$VENV" --python 3.12 --python-preference only-managed || quit "Could not set up Python for Nyvorra."
fi
ok "  Python is ready."

# ------------------------------------------------------------------------------------------
step 3 "Installing the AI libraries (about 1 GB)"
if [ "$APPLE" = "1" ]; then
    "$UV" pip install --python "$PY" "torch==2.7.1" || quit "PyTorch could not be installed. Check the internet and try again."
fi
if [ "$APPLE" = "1" ]; then
    "$UV" pip install --python "$PY" -r "$APP/requirements.txt" || quit "The AI libraries could not be installed."
else
    # Intel Macs: no pictures, so leave out the picture libraries (they need a PyTorch Intel Macs can't get).
    grep -v -E '^(diffusers|transformers|accelerate|safetensors|huggingface_hub)' "$APP/requirements.txt" > "$RT/req-intel.txt"
    "$UV" pip install --python "$PY" -r "$RT/req-intel.txt" || quit "The AI libraries could not be installed."
fi
if [ "$APPLE" = "1" ]; then
    if [ "$("$PY" -c 'import torch; print(torch.backends.mps.is_available())' 2>/dev/null)" = "True" ]; then
        ok "  Pictures will use the Apple chip's graphics."
    else
        warn "  The Apple chip's graphics aren't available to PyTorch, so pictures will be slow."
    fi
fi
"$UV" cache clean >/dev/null 2>&1
ok "  Libraries are ready."

# ------------------------------------------------------------------------------------------
step 4 "Getting the AI engine (Ollama)"
BUNDLED=0
OLLAMA_ARG=auto
if [ -x "$RT/ollama/ollama" ]; then
    OLLAMA_ARG="runtime/ollama/ollama"; BUNDLED=1
    ok "  The AI engine is already here."
elif curl -fs -m 3 http://127.0.0.1:11434/api/version >/dev/null 2>&1 || [ -x /Applications/Ollama.app/Contents/Resources/ollama ] || command -v ollama >/dev/null 2>&1; then
    ok "  Using the Ollama that is already on this Mac."
    if [ -x /Applications/Ollama.app/Contents/Resources/ollama ]; then OLLAMA_ARG=/Applications/Ollama.app/Contents/Resources/ollama
    elif command -v ollama >/dev/null 2>&1; then OLLAMA_ARG="$(command -v ollama)"; fi
else
    say "  Downloading Ollama (about 175 MB)..."
    mkdir -p "$RT/ollama"
    fetch "https://github.com/ollama/ollama/releases/latest/download/ollama-darwin.tgz" "$RT/ollama.tgz" \
        || quit "Could not download the AI engine."
    /usr/bin/tar -xzf "$RT/ollama.tgz" -C "$RT/ollama" && rm -f "$RT/ollama.tgz"
    [ -x "$RT/ollama/ollama" ] || quit "The AI engine could not be unpacked."
    OLLAMA_ARG="runtime/ollama/ollama"; BUNDLED=1
    ok "  The AI engine is ready."
fi

# Roblox script checker (the Luau compiler). Only built for Apple chips.
if [ "$APPLE" = "1" ] && [ ! -x "$RT/luau/luau-compile" ]; then
    mkdir -p "$RT/luau"
    if fetch "https://github.com/luau-lang/luau/releases/latest/download/luau-macos.zip" "$RT/luau.zip" \
        && unzip -o -q "$RT/luau.zip" luau-compile -d "$RT/luau"; then
        chmod +x "$RT/luau/luau-compile"; ok "  Roblox script checker is ready."
    else
        warn "  Could not get the Roblox script checker. Roblox games still work, just unchecked."
    fi
    rm -f "$RT/luau.zip"
fi

# ------------------------------------------------------------------------------------------
step 5 "Downloading the AI models (the longest part)"
"$PY" "$APP/server.py" --setup --tier "$TIER" --gpu-name "$CHIP" --vram 0 --driver unknown \
    --ollama-exe "$OLLAMA_ARG" --ollama-bundled "$BUNDLED"
SETUP=$?
[ "$SETUP" = "1" ] && quit "The AI engine would not start. Look in app/data/ollama.log for the reason."
[ "$SETUP" != "0" ] && [ "$SETUP" != "2" ] && quit "Downloading the models failed (code $SETUP)."

# ------------------------------------------------------------------------------------------
step 6 "Adding Nyvorra to your Applications"
APPDIR="$HOME/Applications/Nyvorra.app"
mkdir -p "$APPDIR/Contents/MacOS" "$APPDIR/Contents/Resources"
cat > "$APPDIR/Contents/MacOS/Nyvorra" <<EOF
#!/bin/bash
open -a Terminal "$ROOT/Start Orbit.command"
EOF
chmod +x "$APPDIR/Contents/MacOS/Nyvorra"
cat > "$APPDIR/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>Nyvorra</string>
  <key>CFBundleDisplayName</key><string>Nyvorra</string>
  <key>CFBundleIdentifier</key><string>local.orbit.launcher</string>
  <key>CFBundleExecutable</key><string>Nyvorra</string>
  <key>CFBundleIconFile</key><string>orbit</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>3.5</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
</dict></plist>
EOF
# App icon from Nyvorra's own picture
ICONSET="$RT/orbit.iconset"
rm -rf "$ICONSET"; mkdir -p "$ICONSET"
for s in 16 32 128 256 512; do
    sips -z $s $s "$APP/ui/icon-512.png" --out "$ICONSET/icon_${s}x${s}.png" >/dev/null 2>&1
    d=$((s * 2)); [ $d -le 512 ] && sips -z $d $d "$APP/ui/icon-512.png" --out "$ICONSET/icon_${s}x${s}@2x.png" >/dev/null 2>&1
done
iconutil -c icns "$ICONSET" -o "$APPDIR/Contents/Resources/orbit.icns" 2>/dev/null
rm -rf "$ICONSET"
touch "$APPDIR"
[ -e "$HOME/Desktop/Nyvorra" ] || ln -s "$APPDIR" "$HOME/Desktop/Nyvorra" 2>/dev/null
ok "  Nyvorra is in your Applications folder (Launchpad and Spotlight find it) and on your desktop."

# ------------------------------------------------------------------------------------------
step 7 "Done"
SIZE="$(du -sh "$ROOT" 2>/dev/null | cut -f1)"
if [ "$SETUP" = "2" ]; then
    warn "  Nyvorra is installed, but some downloads didn't finish (see above)."
    warn "  Nyvorra finishes the pictures by itself when it's open. For anything else, run this installer again later."
else
    ok "  All done. Nyvorra is installed."
fi
say "  Nyvorra uses $SIZE in $ROOT"
say "  Tip: the first time Nyvorra starts, the Mac asks whether Python may accept incoming network"
say "  connections. Click Allow, so your phone can connect. If it asks whether Terminal may find"
say "  devices on your local network, click Allow too: that's how Nyvorra finds your PC."
say ""
printf "  Start Nyvorra now? (y/n) "; read -r ans
case "$ans" in y*|Y*|"") open -a Terminal "$ROOT/Start Orbit.command" ;; esac
exit 0
