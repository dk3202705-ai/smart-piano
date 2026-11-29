import type {
  BBox,
  BeatClick,
  Song,
  SongMeasure,
  SongNote,
  SongSource,
  TempoChange,
  TimeSignatureChange,
} from '@/types/music'
import { TempoMap } from './tempoMap'

export interface RawNote {
  midi: number
  tick: number
  durationTicks: number
  velocity: number // 0..1
  track: number
  measure?: number
  page?: number
  bbox?: BBox | null
}

export interface RawMeasure {
  index: number
  page: number
  startTick: number
  endTick: number
  bbox?: BBox | null
}

export interface BuildSongInput {
  title: string
  source: SongSource
  ppq: number
  tempos: TempoChange[]
  timeSignatures: TimeSignatureChange[]
  trackNames: string[]
  notes: RawNote[]
  measures?: RawMeasure[]
  supportsHighlight?: boolean
}

/** Builds the immutable playback model (seconds, sorted notes, metronome grid) from tick-based data. */
export function buildSong(input: BuildSongInput): Song {
  const ppq = input.ppq > 0 ? input.ppq : 480
  const tempos = input.tempos.length ? input.tempos : [{ tick: 0, bpm: 120 }]
  const tm = new TempoMap(ppq, tempos)
  const sigs = input.timeSignatures.length ? [...input.timeSignatures] : [{ tick: 0, numerator: 4, denominator: 4 }]
  sigs.sort((a, b) => a.tick - b.tick)

  const sorted = input.notes
    .filter((n) => Number.isFinite(n.midi) && n.midi >= 0 && n.midi <= 127 && n.durationTicks > 0)
    .sort((a, b) => a.tick - b.tick || a.midi - b.midi)

  let maxNoteSec = 0
  const notes: SongNote[] = sorted.map((n, id) => {
    const startSec = tm.ticksToSeconds(n.tick)
    const endSec = tm.ticksToSeconds(n.tick + n.durationTicks)
    maxNoteSec = Math.max(maxNoteSec, endSec - startSec)
    return {
      id,
      midi: Math.round(n.midi),
      tick: n.tick,
      durationTicks: n.durationTicks,
      startSec,
      endSec,
      velocity: Math.min(1, Math.max(0.05, n.velocity)),
      track: n.track,
      measure: n.measure,
      page: n.page,
      bbox: n.bbox ?? undefined,
    }
  })

  const durationSec = notes.reduce((m, n) => Math.max(m, n.endSec), 0)
  const endTick = sorted.reduce((m, n) => Math.max(m, n.tick + n.durationTicks), 0)

  const measures: SongMeasure[] = (input.measures ?? []).map((m) => ({
    index: m.index,
    page: m.page,
    startSec: tm.ticksToSeconds(m.startTick),
    endSec: tm.ticksToSeconds(m.endTick),
    bbox: m.bbox ?? undefined,
  }))

  // Metronome grid: one click per denominator-unit beat; 6/8, 9/8, 12/8 click on dotted-quarter pulses.
  const beats: BeatClick[] = []
  for (let i = 0; i < sigs.length; i++) {
    const { tick: sigTick, numerator, denominator } = sigs[i]
    const compound = denominator === 8 && numerator % 3 === 0 && numerator >= 6
    const beatTicks = compound ? (ppq * 4 * 3) / denominator : (ppq * 4) / denominator
    const perBar = compound ? numerator / 3 : numerator
    const until = i + 1 < sigs.length ? sigs[i + 1].tick : endTick
    let n = 0
    for (let t = sigTick; t < until; t += beatTicks, n++) {
      beats.push({ sec: tm.ticksToSeconds(t), accent: n % perBar === 0 })
    }
  }

  return {
    title: input.title,
    source: input.source,
    ppq,
    tempos,
    timeSignatures: sigs,
    trackNames: input.trackNames,
    notes,
    measures,
    beats,
    durationSec,
    supportsHighlight: !!input.supportsHighlight && (measures.some((m) => m.bbox) || notes.some((n) => n.bbox)),
    maxNoteSec,
  }
}
