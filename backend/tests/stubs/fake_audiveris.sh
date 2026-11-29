#!/usr/bin/env bash
# TEST STUB — not Audiveris. It only exercises the subprocess/MusicXML plumbing of AudiverisEngine:
# it copies a fixed MusicXML file to the -output directory like `Audiveris -batch -export` would.
out=""
while [ $# -gt 0 ]; do
  if [ "$1" = "-output" ]; then out="$2"; shift; fi
  shift
done
echo "Sheet #1 loading"
echo "GRID step"
cp "$(dirname "$0")/sample.xml" "$out/score.xml"
