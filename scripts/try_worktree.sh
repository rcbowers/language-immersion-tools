#!/usr/bin/env bash
# Try the app from this checkout without touching your real data.
#
#   scripts/try_worktree.sh                 run on a copy of your data folder
#   scripts/try_worktree.sh --fresh         run as a brand-new user (empty profile)
#   scripts/try_worktree.sh --no-offline    also hide the offline translation models
#   scripts/try_worktree.sh --keep          reuse the copy or profile of the last run
#
# Anything else is passed to the app, e.g. scripts/try_worktree.sh --fresh read book.epub
#
# Only the app's data is separate. Anki is your real Anki: cards you add, and a deck
# you create, end up in your collection. Anki is not started for you. The copy starts
# with an empty card queue, so cards waiting in your real one are not sent twice.
set -euo pipefail

usage() { sed -n '2,/^set -/{/^set -/d;s/^# \{0,1\}//;p}' "$0"; }

profile=copy keep= hide_offline=
while [ $# -gt 0 ]; do
    case "$1" in
        --fresh) profile=fresh ;;
        --keep) keep=1 ;;
        --no-offline) hide_offline=1 ;;
        -h|--help) usage; exit 0 ;;
        *) break ;;
    esac
    shift
done

root="$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)"
main="$(dirname "$(git -C "$root" rev-parse --path-format=absolute --git-common-dir)")"

# --- environment: this checkout's own, else the main one if it has the same requirements ---
venv="$root/.venv"
if [ ! -x "$venv/bin/python" ]; then
    if [ -x "$main/.venv/bin/python" ] && (
        cd "$root" && for file in requirements*.txt; do cmp -s "$file" "$main/$file" || exit 1; done
    ); then
        venv="$main/.venv"
    else
        echo "Setting up an environment in $venv (once)..."
        python3 -m venv "$venv"
        "$venv/bin/python" -m pip install -q -r "$root/requirements-dev.txt" -r "$root/requirements-screen.txt"
    fi
fi
export PYTHONPATH="$root/src"

# --- data: always inside this checkout, in a folder git ignores ---
real="$("$venv/bin/python" -c 'from immersion_app.core.paths import DATA_ROOT; print(DATA_ROOT)')"
trial="$root/.try-data/$profile"
case "$real/" in
    "$root/.try-data/"*) echo "IMMERSION_DATA_DIR already points at a trial folder; unset it first." >&2; exit 1 ;;
esac
if [ -z "$keep" ] || [ ! -d "$trial" ]; then
    rm -rf "$trial"
    mkdir -p "$trial"
    if [ "$profile" = copy ] && [ -d "$real" ]; then
        cp -a --reflink=auto "$real/." "$trial/" 2>/dev/null || cp -a "$real/." "$trial/"
        # Queued cards go to Anki by themselves; sent from the copy, the real queue would send them again.
        rm -f "$trial/queue/queued_cards.json"
    fi
fi
if [ -n "$hide_offline" ]; then
    rm -rf "$trial/models"
    mkdir -p "$trial/no-models"
    # An empty model cache that may not download: offline translation fails, online is used.
    export HF_HOME="$trial/no-models" HF_HUB_CACHE="$trial/no-models" HF_HUB_OFFLINE=1
fi

export IMMERSION_DATA_DIR="$trial" QT_MEDIA_BACKEND=ffmpeg
echo "Code:      $root ($(git -C "$root" branch --show-current))"
echo "Data:      $trial"
echo "Real data: $real (not used)"
echo "Anki:      your real Anki; cards you add are kept there"
exec "$venv/bin/python" -m immersion_app.app "$@"
