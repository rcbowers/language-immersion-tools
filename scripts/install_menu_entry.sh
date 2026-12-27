#!/usr/bin/env bash
# Add Language Immersion Tools to the Linux applications menu (--remove takes it out again).
set -euo pipefail

root="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
entry="$apps/language-immersion-tools.desktop"

refresh_menu() {
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database "$apps" || true
    fi
}

case "${1:-}" in
    "") ;;
    --remove)
        rm -f "$entry"
        refresh_menu
        echo "Removed $entry"
        exit ;;
    *)
        echo "usage: $(basename "$0") [--remove]" >&2
        exit 2 ;;
esac

case "$root" in
    *[\"\`\$\\%]*)
        echo "The folder's path has a character that menu entries can't hold: $root" >&2
        exit 1 ;;
esac

if [ ! -x "$root/.venv/bin/python" ]; then
    echo "No virtual environment in $root/.venv. Follow the install steps in README.md first." >&2
    exit 1
fi

icon="$root/src/immersion_app/gui/assets/app-icon.png"
[ -f "$icon" ] || icon="$root/packaging/icon.ico"
run="\"$root/run_immersion.sh\""

mkdir -p "$apps"
# StartupWMClass is the application name set in app.py; it groups the windows under this entry.
cat > "$entry" <<EOF
[Desktop Entry]
Type=Application
Name=Language Immersion Tools
Comment=Read and watch in another language, and mine words into Anki
Exec=$run
Icon=$icon
Terminal=false
Categories=Education;Languages;
StartupWMClass=Language Immersion Tools
Actions=read;video;screen;lookup;

[Desktop Action read]
Name=Reading
Exec=$run read

[Desktop Action video]
Name=Video
Exec=$run video

[Desktop Action screen]
Name=Screen Miner
Exec=$run screen

[Desktop Action lookup]
Name=Lookup
Exec=$run lookup
EOF
refresh_menu
echo "Added Language Immersion Tools to the applications menu ($entry)"
