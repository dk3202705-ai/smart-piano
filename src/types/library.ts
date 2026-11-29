import type { OmrResult } from './omr'
import type { Song, SongSource } from './music'

export interface LibraryItem {
  id: string
  title: string
  source: SongSource
  createdAt: number
  durationSec: number
  noteCount: number
  song: Song
  /** Original sheet music (images / PDF) so the viewer can be restored. */
  sheet?: { blob: Blob; name: string; type: string }
  recognition?: Pick<OmrResult, 'engine' | 'engineName' | 'warnings' | 'pageCount'>
}

export interface Settings {
  defaultSpeed: number
  volume: number
  metronomeVolume: number
  pianoSource: 'auto' | 'samples' | 'synth'
  showNoteLabels: boolean
  showKeyboardHints: boolean
  computerKeyboard: boolean
  baseOctave: number
  engine: string
  apiBase: string
}
