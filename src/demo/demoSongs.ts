import { buildSong, type RawNote } from '@/midi/songBuilder'
import type { Song } from '@/types/music'

const PPQ = 480
const N = (midi: number, beat: number, dur: number, track = 0): RawNote => ({
  midi,
  tick: Math.round(beat * PPQ),
  durationTicks: Math.round(dur * PPQ * 0.98),
  velocity: 0.75,
  track,
})

function sequence(midis: [number, number][], track = 0, start = 0): RawNote[] {
  const out: RawNote[] = []
  let t = start
  for (const [m, d] of midis) {
    if (m >= 0) out.push(N(m, t, d, track))
    t += d
  }
  return out
}

const [C4, D4, E4, F4, G4, A4] = [60, 62, 64, 65, 67, 69]

function ode(): Song {
  const rh: [number, number][] = [
    [E4, 1], [E4, 1], [F4, 1], [G4, 1], [G4, 1], [F4, 1], [E4, 1], [D4, 1],
    [C4, 1], [C4, 1], [D4, 1], [E4, 1], [E4, 1.5], [D4, 0.5], [D4, 2],
    [E4, 1], [E4, 1], [F4, 1], [G4, 1], [G4, 1], [F4, 1], [E4, 1], [D4, 1],
    [C4, 1], [C4, 1], [D4, 1], [E4, 1], [D4, 1.5], [C4, 0.5], [C4, 2],
  ]
  const lh: RawNote[] = []
  const bass = [48, 55, 48, 55, 48, 55, 43, 55]
  for (let bar = 0; bar < 8; bar++) {
    lh.push(N(bass[bar], bar * 4, 2, 1), N(52, bar * 4 + 2, 2, 1))
  }
  return buildSong({
    title: 'Ode to Joy (Beethoven)',
    source: 'demo',
    ppq: PPQ,
    tempos: [{ tick: 0, bpm: 112 }],
    timeSignatures: [{ tick: 0, numerator: 4, denominator: 4 }],
    trackNames: ['Right hand', 'Left hand'],
    notes: [...sequence(rh), ...lh],
  })
}

function twinkle(): Song {
  const q = (m: number) => [m, 1] as [number, number]
  const h = (m: number) => [m, 2] as [number, number]
  const melody: [number, number][] = [
    q(C4), q(C4), q(G4), q(G4), q(A4), q(A4), h(G4),
    q(F4), q(F4), q(E4), q(E4), q(D4), q(D4), h(C4),
    q(G4), q(G4), q(F4), q(F4), q(E4), q(E4), h(D4),
    q(G4), q(G4), q(F4), q(F4), q(E4), q(E4), h(D4),
    q(C4), q(C4), q(G4), q(G4), q(A4), q(A4), h(G4),
    q(F4), q(F4), q(E4), q(E4), q(D4), q(D4), h(C4),
  ]
  const lh: RawNote[] = []
  const chords = [[48, 52, 55], [48, 53, 57], [48, 52, 55], [43, 47, 50], [48, 52, 55], [48, 53, 57]]
  for (let bar = 0; bar < 12; bar++) {
    const c = chords[Math.floor(bar / 2)] ?? chords[0]
    for (const m of c) lh.push(N(m, bar * 4, 4, 1))
  }
  return buildSong({
    title: 'Twinkle, Twinkle, Little Star',
    source: 'demo',
    ppq: PPQ,
    tempos: [{ tick: 0, bpm: 100 }],
    timeSignatures: [{ tick: 0, numerator: 4, denominator: 4 }],
    trackNames: ['Right hand', 'Left hand'],
    notes: [...sequence(melody), ...lh.slice(0, 36)],
  })
}

function prelude(): Song {
  // Opening of Bach's Prelude in C major (BWV 846), 8 bars of the arpeggio pattern.
  const bars: number[][] = [
    [60, 64, 67, 72, 76],
    [60, 62, 69, 74, 77],
    [59, 62, 67, 74, 77],
    [60, 64, 67, 72, 76],
    [60, 64, 69, 76, 81],
    [60, 62, 66, 69, 74],
    [59, 62, 67, 74, 79],
    [59, 60, 64, 67, 72],
  ]
  const notes: RawNote[] = []
  bars.forEach((b, i) => {
    const t0 = i * 4
    notes.push(N(b[0] - 12, t0, 4, 1)) // bass
    for (let rep = 0; rep < 2; rep++) {
      const pat = [b[1], b[2], b[3], b[4], b[2], b[3], b[4]]
      pat.forEach((m, k) => notes.push(N(m, t0 + rep * 2 + 0.25 + k * 0.25, 0.25, 0)))
    }
  })
  return buildSong({
    title: 'Prelude in C, BWV 846 (opening)',
    source: 'demo',
    ppq: PPQ,
    tempos: [{ tick: 0, bpm: 72 }],
    timeSignatures: [{ tick: 0, numerator: 4, denominator: 4 }],
    trackNames: ['Right hand', 'Left hand'],
    notes,
  })
}

export interface DemoEntry {
  id: string
  title: string
  composer: string
  description: string
  build: () => Song
}

export const DEMOS: DemoEntry[] = [
  { id: 'ode', title: 'Ode to Joy', composer: 'L. v. Beethoven', description: 'Melody with simple left-hand accompaniment.', build: ode },
  { id: 'twinkle', title: 'Twinkle, Twinkle, Little Star', composer: 'Traditional', description: 'A tiny two-hand arrangement.', build: twinkle },
  { id: 'prelude', title: 'Prelude in C (opening)', composer: 'J. S. Bach', description: 'Flowing arpeggios, great for watching the keys.', build: prelude },
]
