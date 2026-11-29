/**
 * Tiny text notation so a melody can be typed instead of scanned.
 *
 *   C4 D4 E4:2 F#4:0.5 Bb3 r:1 [C4,E4,G4]:2 | G4:1/2
 *
 * - note   = letter A-G, optional # or b, octave digit (C4 = middle C)
 * - `:n`   = length in quarter-note beats (default 1; fractions like 1/2 allowed)
 * - `r`    = rest, `[a,b,c]` = chord, `|` = bar line (ignored)
 */
import type { RawNote } from '@/midi/songBuilder'

export interface NotationResult {
  notes: RawNote[]
  endBeat: number
  errors: string[]
}

const BASE: Record<string, number> = { c: 0, d: 2, e: 4, f: 5, g: 7, a: 9, b: 11 }
const NOTE = /^([a-gA-G])([#b]?)(-?\d)$/
const MAX_BEATS = 64

function parseLength(s: string | undefined): number | null {
  if (s === undefined || s === '') return 1
  const frac = /^(\d+)\/(\d+)$/.exec(s)
  const v = frac ? Number(frac[1]) / Number(frac[2]) : Number(s)
  return Number.isFinite(v) && v > 0 && v <= MAX_BEATS ? v : null
}

export function parseNoteName(name: string): number | null {
  const m = NOTE.exec(name)
  if (!m) return null
  const midi = (Number(m[3]) + 1) * 12 + BASE[m[1].toLowerCase()] + (m[2] === '#' ? 1 : m[2] === 'b' ? -1 : 0)
  return midi >= 0 && midi <= 127 ? midi : null
}

export function parseNotation(text: string, track: number, ppq = 480): NotationResult {
  const notes: RawNote[] = []
  const errors: string[] = []
  let beat = 0
  const tokens = text.replace(/\|/g, ' ').split(/\s+/).filter(Boolean)
  for (const tok of tokens) {
    const [head, lenStr, extra] = tok.split(':')
    const len = parseLength(lenStr)
    if (extra !== undefined || len === null) {
      errors.push(`"${tok}": invalid length (use a number of beats such as :2, :0.5 or :1/2).`)
      continue
    }
    if (/^r$/i.test(head)) {
      beat += len
      continue
    }
    const names = head.startsWith('[') && head.endsWith(']') ? head.slice(1, -1).split(',') : [head]
    const midis = names.map((n) => parseNoteName(n.trim()))
    if (midis.some((m) => m === null)) {
      errors.push(`"${tok}": not a note. Examples: C4, F#3, Bb4, r (rest), [C4,E4,G4] (chord).`)
      continue
    }
    for (const m of midis as number[]) {
      notes.push({
        midi: m,
        tick: Math.round(beat * ppq),
        durationTicks: Math.max(1, Math.round(len * ppq * 0.97)),
        velocity: 0.75,
        track,
      })
    }
    beat += len
  }
  return { notes, endBeat: beat, errors }
}
