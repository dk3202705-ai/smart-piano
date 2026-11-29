import { buildSong } from '@/midi/songBuilder'
import type { Song } from '@/types/music'

export interface RecordedNote {
  midi: number
  startSec: number
  endSec: number
  velocity: number
}

/** Turns played notes (seconds) into a Song at the chosen tempo; the first note starts at 0. */
export function recordingToSong(notes: RecordedNote[], bpm: number, title: string): Song | null {
  if (notes.length === 0) return null
  const ppq = 480
  const t0 = Math.min(...notes.map((n) => n.startSec))
  const ticksPerSec = (bpm / 60) * ppq
  return buildSong({
    title,
    source: 'midi',
    ppq,
    tempos: [{ tick: 0, bpm }],
    timeSignatures: [{ tick: 0, numerator: 4, denominator: 4 }],
    trackNames: ['Recording'],
    notes: notes.map((n) => ({
      midi: n.midi,
      tick: Math.round((n.startSec - t0) * ticksPerSec),
      durationTicks: Math.max(30, Math.round((n.endSec - n.startSec) * ticksPerSec)),
      velocity: n.velocity,
      track: 0,
    })),
  })
}
