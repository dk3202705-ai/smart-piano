"""RecognitionResult -> Standard MIDI File bytes."""
from __future__ import annotations

import io

import mido

from .base import RecognitionResult

PPQ = 480


def result_to_midi(result: RecognitionResult) -> bytes:
    mid = mido.MidiFile(type=1, ticks_per_beat=PPQ)
    conductor = mido.MidiTrack()
    mid.tracks.append(conductor)
    meta: list[tuple[int, int, mido.MetaMessage]] = []
    for beat, bpm in result.tempos:
        meta.append((round(beat * PPQ), 0, mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(max(1.0, bpm)))))
    for beat, num, den in result.time_signatures:
        meta.append((round(beat * PPQ), 1, mido.MetaMessage("time_signature", numerator=num, denominator=den)))
    _write(conductor, meta)

    for staff in sorted({n.staff for n in result.notes}):
        track = mido.MidiTrack()
        track.append(mido.MetaMessage("track_name", name=f"Staff {staff + 1}"))
        ev: list[tuple[int, int, mido.Message]] = []
        for n in result.notes:
            if n.staff != staff:
                continue
            on = round(n.start_beat * PPQ)
            off = max(on + 1, round((n.start_beat + n.duration_beats) * PPQ))
            ev.append((on, 1, mido.Message("note_on", note=n.midi, velocity=n.velocity, channel=0)))
            ev.append((off, 0, mido.Message("note_off", note=n.midi, velocity=0, channel=0)))
        _write(track, ev)
        mid.tracks.append(track)
    buf = io.BytesIO()
    mid.save(file=buf)
    return buf.getvalue()


def _write(track: mido.MidiTrack, events) -> None:
    last = 0
    for tick, _prio, msg in sorted(events, key=lambda e: (e[0], e[1])):
        msg = msg.copy(time=tick - last)
        last = tick
        track.append(msg)
    track.append(mido.MetaMessage("end_of_track", time=0))
