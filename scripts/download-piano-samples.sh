#!/usr/bin/env bash
# Optional: cache the Salamander Grand Piano samples (Tone.js hosting) for offline use.
# Without this the app streams them from https://tonejs.github.io/audio/salamander/ on first use,
# and falls back to a built-in synthesizer if they cannot be loaded.
set -euo pipefail
cd "$(dirname "$0")/.."
DEST=public/samples/salamander
BASE=https://tonejs.github.io/audio/salamander
mkdir -p "$DEST"
files=(A0 C8)
for o in 1 2 3 4 5 6 7; do files+=("A$o" "C$o" "Ds$o" "Fs$o"); done
for f in "${files[@]}"; do
  [ -s "$DEST/$f.mp3" ] && continue
  echo "downloading $f.mp3"
  curl -fsSL "$BASE/$f.mp3" -o "$DEST/$f.mp3"
done
echo "done: $(ls "$DEST" | wc -l) files in $DEST"
