/** Platform-neutral music data model (no DOM / Tone.js imports: reusable from React Native). */

export interface BBox {
  /** Normalized 0..1 relative to the page, origin top-left. */
  x: number
  y: number
  w: number
  h: number
}

export interface TempoChange {
  tick: number
  bpm: number
}

export interface TimeSignatureChange {
  tick: number
  numerator: number
  denominator: number
}

export interface SongNote {
  /** Unique within the song; stable across renders (index in sorted order). */
  id: number
  midi: number
  tick: number
  durationTicks: number
  startSec: number
  endSec: number
  /** 0..1 */
  velocity: number
  track: number
  /** 1-based measure number, when known. */
  measure?: number
  page?: number
  bbox?: BBox
}

export interface SongMeasure {
  index: number
  page: number
  startSec: number
  endSec: number
  bbox?: BBox
}

export interface BeatClick {
  sec: number
  accent: boolean
}

export type SongSource = 'midi' | 'omr' | 'demo'

export interface Song {
  title: string
  source: SongSource
  ppq: number
  tempos: TempoChange[]
  timeSignatures: TimeSignatureChange[]
  trackNames: string[]
  /** Sorted by startSec, then midi. */
  notes: SongNote[]
  measures: SongMeasure[]
  beats: BeatClick[]
  durationSec: number
  /** True when notes/measures carry page positions for sheet highlighting. */
  supportsHighlight: boolean
  /** Longest note duration, used for fast active-note lookup. */
  maxNoteSec: number
}

export interface PlaybackActivity {
  /** midi -> velocity (0..1) of notes currently sounding in the song. */
  active: ReadonlyMap<number, number>
  noteIds: ReadonlySet<number>
  /** midi -> track index of the sounding note (0 = right hand / top staff, 1 = left hand). */
  tracks: ReadonlyMap<number, number>
  measure: number | null
  page: number | null
}

export type TransportState = 'idle' | 'playing' | 'paused'
