# Smart Piano

Upload sheet music (PDF / JPG / PNG), recognize the notation, convert it to MIDI and hear it played by a
virtual piano whose keys light up in sync. Built with React + TypeScript + Vite (frontend) and
Python + FastAPI + OpenCV (recognition backend).

> **Honesty note.** Optical music recognition (OMR) is hard. Smart Piano never invents notes: if a file cannot be
> read, you get an explicit error. See [Recognition: what works and what doesn't](#recognition-what-works-and-what-doesnt).

## Features

| Area | What you get |
| --- | --- |
| Upload | Drag & drop or browse; PDF, JPG, JPEG, PNG; type/size/content validation; preview; remove/replace |
| Recognition | Two engines behind one interface: **Audiveris** (Java, best accuracy) and a **built-in OpenCV recognizer** (no Java needed) |
| Playback | Play / pause / stop / restart, seek bar, current + total time, speed 0.5×–2×, volume, metronome |
| Piano | 88 keys (5 octaves visible on desktop, scrollable), note labels, mouse / multi-touch / glissando, computer keyboard (A–L, W–P), keys animate during playback |
| Sheet viewer | Zoom, multi-page PDFs, live measure + note highlighting (built-in engine) that follows playback and turns pages |
| MIDI | Import `.mid`, export recognized music or any loaded song, play MIDI through the piano |
| Library | "My Music" (recognized scores + sheet files) and "MIDI Library" persisted in your browser (IndexedDB) |
| Sound | Salamander Grand Piano samples (streamed, optionally cached offline) with a built-in synth fallback |

## Requirements (Ubuntu)

* Node.js 20+ and npm (developed with Node 24)
* Python 3.10+ with `venv` (`sudo apt install python3-venv`)
* Optional, for the Audiveris engine: Java 21+ and Audiveris (see below)

## Install and run

```bash
cd ~/Hobby/smart-piano
./scripts/setup.sh          # npm install + backend virtualenv + pip install
./scripts/dev.sh            # backend on :8000, frontend on :5173
```

Open <http://localhost:5173>.

Or run the two halves yourself in two terminals:

```bash
# terminal 1 – backend
cd backend
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# terminal 2 – frontend
npm run dev
```

The Vite dev server proxies `/api` to `http://127.0.0.1:8000`, so the browser (including a phone) only talks to
one origin. Use `SMART_PIANO_BACKEND=http://host:port npm run dev` to point it elsewhere.

Without the backend the piano, MIDI import/export, playback, demos and the library all still work; only sheet
recognition reports "backend not reachable" with the command to start it.

### Production-style single process

```bash
npm run build                       # creates dist/
cd backend && source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000   # serves the API and dist/
```

### Offline piano samples (optional)

By default the Salamander Grand Piano samples are streamed from `tonejs.github.io` on first use. To cache them
locally (~30 MP3 files):

```bash
./scripts/download-piano-samples.sh
```

If samples cannot be loaded the app automatically uses a built-in synthesizer (the header badge tells you which
voice is active).

## Audiveris (optional, recommended for best accuracy)

Audiveris is a Java application that is **not** installed by `setup.sh`.

```bash
sudo apt install openjdk-21-jre
# download the .deb from https://github.com/Audiveris/audiveris/releases , then:
sudo apt install ./Audiveris-*.deb          # installs /opt/audiveris/bin/Audiveris
# optional, improves text recognition (titles) – harmless to skip:
sudo apt install tesseract-ocr
```

The backend finds the launcher on `PATH` (`audiveris`/`Audiveris`), in `/opt/audiveris/bin/Audiveris`, via
`AUDIVERIS_HOME`, or via `AUDIVERIS_CMD` (e.g. `AUDIVERIS_CMD="/path/to/Audiveris"`). `AUDIVERIS_TIMEOUT`
(seconds, default 600) limits one run. Check **Settings → Recognition** (or `GET /api/health`) to see whether it
was detected. In "Automatic" mode Audiveris is preferred and the built-in recognizer is used if Audiveris is
missing or cannot read the file (the result then carries a warning that says so).

Audiveris is invoked as `Audiveris -batch -transcribe -export -output <dir> <file>`; its MusicXML output is parsed
(ties, chords, multiple staves, tempo marks, dynamics, key/time signatures) and converted to MIDI.
Audiveris does not report note positions, so the sheet is **not** highlighted during playback with this engine.

> This repository was developed on a machine without Java/Audiveris. The Audiveris adapter and MusicXML parser are
> unit-tested (including with a stub launcher that only exercises the subprocess/MusicXML plumbing), but
> **Audiveris itself has not been run end-to-end here.**

## Recognition: what works and what doesn't

The **built-in OpenCV recognizer** reads *clean, printed (engraved) piano or single-staff scores* at roughly
150 dpi or more. It was measured against ground truth: hand-written MusicXML engraved with Verovio, compared note
by note (pitch, start, duration).

| Input | Result |
| --- | --- |
| 10 test pieces engraved with the Leipzig font (single/grand staff, key signatures, accidentals, dotted rhythms, beamed 8ths/16ths, rests, 3/4, 6/8, multiple systems, 4-page PDF) | 100% pitch, onset and duration |
| Other engraving fonts (Bravura / Leland / Gootville / Petaluma) | 99% / 99% / 96% / 94% (the template bank was built from these fonts, so only Gootville is partly held-out evidence) |
| Rotation ±1°, JPEG q60, 0.6× scale, noise | stays at 100% on simple pieces; the dense rhythm piece drops to 83% below ~9 px staff spacing |
| Song sheet with title, tempo mark, chord symbols, lyrics and block chords (8 bars, 2 systems) | 100% at full size; 96% at half size; 92% at 0.4× (staff spacing ~6 px); below that the recognizer refuses instead of guessing |
| A small real-world JPEG (beginner C-major scale with coloured letter names) | 30/30 notes, correct pitches and durations |
| **Mid-staff clef changes** (treble <-> bass in both hands) | 100% pitch/onset/duration on the test piece |
| **Eighth-note triplets**, with and without the printed "3" (beamed groups of three) | 95% (quarter-note triplets fail, see below) |
| **8va** brackets (label "8" + dotted line) | 100% on the test piece |
| Fingering digits, long slurs, staccato, accents, dynamics (`f`, `p`) and tempo text around the notes | 100% (none of them becomes a note) |
| All of the above together (vintage-arpeggio look-alike, 4 bars) | 97% pitch/onset/duration; unchanged at ±1° rotation and JPEG q70 |

Triplets are not recognised from the "3" sign (it looks like a fingering digit): a beamed group of exactly three
eighths is read as a triplet only when that is the one reading that makes the bar add up to the time signature;
the result is announced as a warning.

**Not supported / not read by the built-in recognizer:** handwriting, phone photos with shadows, scans below ~150 dpi,
C clefs, 15ma/15mb brackets (reported with a warning, notes keep their written pitch), 8vb (implemented by symmetry,
not verified), quarter-note and other unbeamed tuplets, ties (re-attacked), slur/tie meaning, ornaments, grace notes,
repeats, 32nd notes, multiple voices on one staff, tempo text (always 120 BPM, use the speed control). Warnings in the
UI list what was skipped or looks inconsistent (e.g. measures whose durations do not add up). Pages without staves,
blank pages, text pages and photos are rejected with an error rather than guessed at. Also refused, with an
explanation: staff lines closer than ~3.5 px; staves that touch each other (ruled staff paper / graphics);
results where more than half of the measures do not add up (now already with 2 measures); results where most staves
have no readable clef; pages where staves could not be found.

**A real, difficult page (a scanned 1800s arpeggio exercise: clef changes, triplets, 8va, fingerings, slurs):**
it is now read instead of refused, but the transcription is **incomplete** (about 340 of an estimated 550 notes;
the third note of some triplet groups, notes touching the oversized "3" numerals and some duplicate heads are wrong,
and about a quarter of the measures do not add up). The app shows a warning saying so. Use Audiveris, or retype
such a piece, if you need it complete.

Audiveris is the more capable engine but was **not run** during development (no Java on the dev machine).

## Architecture

```
src/
  types/        music.ts omr.ts library.ts       data model (platform-neutral)
  midi/         tempoMap, songBuilder, midiParser, midiExport   (pure TS, no DOM)
  omr/          omrService.ts (interface + HTTP client), recognitionToSong.ts
  audio/        pianoInstrument (samples + synth), playbackEngine (scheduler), iosUnlock
  services/     fileValidation, sheetDocument (pdf.js / image), libraryStore (IndexedDB), settingsStore
  hooks/        PlayerContext, StudioContext, useComputerKeyboard, ...
  components/   layout, piano, player, sheet, upload, ui
  pages/        Home, Studio (upload), MyMusic, MidiLibrary, Settings
  demo/         built-in public-domain demo songs (not OMR output)
backend/app/
  main.py       FastAPI app (jobs API, health, serves dist/)
  jobs.py       thread-pool job manager, cancellation, engine fallback
  documents.py  file sniffing, PDF/image validation + rasterization
  omr/base.py   OmrEngine interface, result types, error classes
  omr/audiveris.py, musicxml.py     Audiveris adapter + MusicXML parser
  omr/builtin/  built-in OpenCV engine
  omr/midi_writer.py                recognition result -> .mid
```

Playback uses its own look-ahead scheduler on the `AudioContext` clock; pause, seek and speed changes simply
re-anchor song time to the audio clock, and key/measure highlighting is derived from the same clock (compensated
for output latency), so animation and sound stay in sync.

**Backend API** (JSON is camelCase):

| Method | Path | |
| --- | --- | --- |
| GET | `/api/health` | version and engine availability (with install hints) |
| POST | `/api/omr/jobs` | multipart `file`, `engine` (`auto` or an engine id) → `{jobId}` |
| GET | `/api/omr/jobs/{id}` | status, stage, progress, `result` or `error {code,message,details}` |
| DELETE | `/api/omr/jobs/{id}` | cancel |
| GET | `/api/omr/jobs/{id}/midi` | generated Standard MIDI File |

Error codes: `corrupt_file`, `unsupported_input`, `unsupported_sheet`, `recognition_failed`, `engine_unavailable`.

## iPhone / iOS

* The frontend is a plain web app: run `npm run dev` (it listens on all interfaces) and open
  `http://<ubuntu-ip>:5173` in Safari on the same network. Audio starts on the first tap (iOS requirement); a silent
  `<audio>` element is used so sound plays even with the ringer switch on silent. "Add to Home Screen" gives a
  full-screen app.
* Piano keys use Pointer Events with `touch-action: none` (multi-touch chords and glissando).
* Future React Native / Capacitor: `src/types`, `src/midi`, `src/omr` and the playback model are DOM-free; only
  `src/audio` (Tone.js), `src/services/sheetDocument.ts` (pdf.js) and the components are web-specific.

## Tests

```bash
npm test                                  # vitest: tempo map, MIDI round trip, recognition mapping, validation
npm run typecheck && npm run build
cd backend && source .venv/bin/activate
pip install -r requirements-dev.txt       # pytest + verovio/cairosvg (test fixtures only)
python -m pytest -q
```

## Known limitations

* Recognition accuracy is limited (see above) and no recognizer reads handwritten music.
* Repeats, ornaments, tuplets, grace notes, pedalling and multiple voices are not interpreted by the built-in
  recognizer; Audiveris/MusicXML import skips grace notes and does not expand repeats.
* Tempo markings are not read by the built-in recognizer (120 BPM default; use the speed control).
* The in-memory job store is single-process and meant for local use; there is no authentication.

## Deploying (Docker / Fly.io)

```bash
docker build -t smart-piano .
docker run --rm -p 8000:8000 smart-piano     # http://localhost:8000
```

The image serves the built frontend and the API from one process (built-in recognizer only; Audiveris is not
included). `fly.toml` is provided; the app has no authentication, so restrict access or add rate limiting before
exposing it publicly.
