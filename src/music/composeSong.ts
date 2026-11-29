import { buildSong } from '@/midi/songBuilder'
import type { Song } from '@/types/music'
import { parseNotation } from './textNotation'

export interface ComposeInput {
  title: string
  bpm: number
  rightHand: string
  leftHand: string
}

export function composeSong(input: ComposeInput): { song?: Song; errors: string[] } {
  const ppq = 480
  const rh = parseNotation(input.rightHand, 0, ppq)
  const lh = parseNotation(input.leftHand, 1, ppq)
  const errors = [
    ...rh.errors.map((e) => `Right hand ${e}`),
    ...lh.errors.map((e) => `Left hand ${e}`),
  ]
  if (errors.length) return { errors }
  if (rh.notes.length + lh.notes.length === 0) return { errors: ['Type at least one note, e.g. "C4 D4 E4:2".'] }
  const bpm = Math.min(300, Math.max(20, input.bpm || 100))
  return {
    errors: [],
    song: buildSong({
      title: input.title.trim() || 'My melody',
      source: 'midi',
      ppq,
      tempos: [{ tick: 0, bpm }],
      timeSignatures: [{ tick: 0, numerator: 4, denominator: 4 }],
      trackNames: ['Right hand', 'Left hand'],
      notes: [...rh.notes, ...lh.notes],
    }),
  }
}
