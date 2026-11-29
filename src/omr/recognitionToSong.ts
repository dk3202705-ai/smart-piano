import { buildSong } from '@/midi/songBuilder'
import type { OmrResult } from '@/types/omr'
import type { Song } from '@/types/music'

export const OMR_PPQ = 480

/** Converts the backend's beat-based recognition result into the playback model. */
export function recognitionToSong(result: OmrResult, title: string): Song {
  const t = (beats: number) => Math.round(beats * OMR_PPQ)
  const staffCount = result.notes.reduce((m, n) => Math.max(m, n.staff + 1), 1)
  return buildSong({
    title,
    source: 'omr',
    ppq: OMR_PPQ,
    tempos: result.tempos.map((x) => ({ tick: t(x.beat), bpm: x.bpm })),
    timeSignatures: result.timeSignatures.map((x) => ({
      tick: t(x.beat),
      numerator: x.numerator,
      denominator: x.denominator,
    })),
    trackNames: Array.from({ length: staffCount }, (_, i) => (staffCount === 2 ? (i === 0 ? 'Right hand' : 'Left hand') : `Staff ${i + 1}`)),
    notes: result.notes.map((n) => ({
      midi: n.midi,
      tick: t(n.startBeat),
      durationTicks: Math.max(1, t(n.durationBeats)),
      velocity: n.velocity / 127,
      track: n.staff,
      measure: n.measure,
      page: n.page,
      bbox: n.bbox,
    })),
    measures: result.measures.map((m) => ({
      index: m.index,
      page: m.page,
      startTick: t(m.startBeat),
      endTick: t(m.endBeat),
      bbox: m.bbox,
    })),
    supportsHighlight: result.supportsHighlight,
  })
}
