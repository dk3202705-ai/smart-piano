import { Midi } from '@tonejs/midi'
import { buildSong, type RawNote } from './songBuilder'
import type { Song } from '@/types/music'

export class MidiParseError extends Error {
  constructor(message: string, readonly cause?: unknown) {
    super(message)
    this.name = 'MidiParseError'
  }
}

/** Parse a Standard MIDI File into the playback model. Drum tracks are skipped. */
export function parseMidi(data: ArrayBuffer | Uint8Array, fallbackTitle = 'Imported MIDI'): Song {
  const bytes = data instanceof Uint8Array ? data : new Uint8Array(data)
  if (bytes.length < 14 || String.fromCharCode(...bytes.slice(0, 4)) !== 'MThd') {
    throw new MidiParseError('This is not a valid MIDI file (missing "MThd" header).')
  }
  let midi: Midi
  try {
    midi = new Midi(bytes)
  } catch (e) {
    throw new MidiParseError('The MIDI file is corrupted and could not be parsed.', e)
  }

  const raw: RawNote[] = []
  const trackNames: string[] = []
  midi.tracks.forEach((track, ti) => {
    if (track.instrument?.percussion || track.channel === 9) return
    if (track.notes.length === 0) return
    const trackIndex = trackNames.length
    trackNames.push(track.name || `Track ${ti + 1}`)
    for (const n of track.notes) {
      raw.push({ midi: n.midi, tick: n.ticks, durationTicks: Math.max(1, n.durationTicks), velocity: n.velocity, track: trackIndex })
    }
  })
  if (raw.length === 0) throw new MidiParseError('The MIDI file contains no playable notes.')

  const song = buildSong({
    title: midi.name || fallbackTitle,
    source: 'midi',
    ppq: midi.header.ppq,
    tempos: midi.header.tempos.map((t) => ({ tick: t.ticks, bpm: t.bpm })),
    timeSignatures: midi.header.timeSignatures.map((t) => ({
      tick: t.ticks,
      numerator: t.timeSignature[0],
      denominator: t.timeSignature[1],
    })),
    trackNames,
    notes: raw,
  })
  return song
}
