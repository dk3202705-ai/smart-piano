import { Midi } from '@tonejs/midi'
import type { Song } from '@/types/music'

/** Serialize a Song to a Standard MIDI File. */
export function songToMidi(song: Song): Uint8Array {
  const midi = new Midi()
  midi.header.setTempo(song.tempos[0]?.bpm ?? 120)
  midi.header.name = song.title
  // @tonejs/midi writes with a fixed ppq (default 480): rescale ticks accordingly.
  const scale = midi.header.ppq / song.ppq
  midi.header.tempos.length = 0
  midi.header.timeSignatures.length = 0
  for (const t of song.tempos) midi.header.tempos.push({ ticks: Math.round(t.tick * scale), bpm: t.bpm })
  for (const s of song.timeSignatures)
    midi.header.timeSignatures.push({ ticks: Math.round(s.tick * scale), timeSignature: [s.numerator, s.denominator] })
  const trackCount = Math.max(1, song.trackNames.length, ...song.notes.map((n) => n.track + 1))
  const tracks = Array.from({ length: trackCount }, (_, i) => {
    const t = midi.addTrack()
    t.name = song.trackNames[i] ?? `Track ${i + 1}`
    t.instrument.number = 0
    return t
  })
  for (const n of song.notes) {
    tracks[n.track].addNote({
      midi: n.midi,
      ticks: Math.round(n.tick * scale),
      durationTicks: Math.max(1, Math.round(n.durationTicks * scale)),
      velocity: n.velocity,
    })
  }
  return midi.toArray()
}

export function safeFileName(title: string): string {
  return title.replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '-').slice(0, 60) || 'smart-piano'
}
