#!/usr/bin/env bash
# Linux/macOS twin of run_immersion.bat.
dir="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
export QT_MEDIA_BACKEND=ffmpeg
export PYTHONPATH="$dir/src${PYTHONPATH:+:$PYTHONPATH}"

# Asking for help shouldn't launch anything.
case " $* " in
    " help "|*" -h "*|*" --help "*) wants_help=1 ;;
    *) wants_help= ;;
esac

# On Linux, start Anki from the terminal (detached) unless it is already running.
if [ -z "$wants_help" ] && [ "$(uname -s)" = "Linux" ] && command -v anki >/dev/null 2>&1; then
    if ! pgrep -x anki >/dev/null 2>&1; then
        nohup anki >/dev/null 2>&1 &
        disown
    fi
fi

# Let go of the terminal (see core/detach.py) unless asked to stay attached to it.
case " $* " in
    *" --terminal "*) unset IMMERSION_DETACH ;;
    *) export IMMERSION_DETACH=1 ;;
esac

exec "$dir/.venv/bin/python" -m immersion_app.app "$@"
