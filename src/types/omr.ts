import type { BBox } from './music'

export type OmrEngineId = string

export interface OmrEngineInfo {
  id: OmrEngineId
  name: string
  description: string
  available: boolean
  version?: string | null
  reason?: string | null
  hint?: string | null
}

export interface BackendStatus {
  reachable: boolean
  version?: string
  engines: OmrEngineInfo[]
  error?: string
}

export interface OmrNote {
  midi: number
  startBeat: number
  durationBeats: number
  staff: number
  voice: number
  velocity: number
  measure: number
  page: number
  bbox?: BBox | null
}

export interface OmrMeasure {
  index: number
  page: number
  startBeat: number
  endBeat: number
  bbox?: BBox | null
}

export interface OmrResult {
  engine: OmrEngineId
  engineName: string
  pageCount: number
  supportsHighlight: boolean
  tempos: { beat: number; bpm: number }[]
  tempoSource: string
  timeSignatures: { beat: number; numerator: number; denominator: number }[]
  timeSignatureSource: string
  keyFifths?: number | null
  notes: OmrNote[]
  measures: OmrMeasure[]
  warnings: string[]
  stats: Record<string, unknown>
  midiUrl?: string | null
}

export type OmrErrorCode =
  | 'backend_unreachable'
  | 'corrupt_file'
  | 'unsupported_input'
  | 'unsupported_sheet'
  | 'recognition_failed'
  | 'engine_unavailable'
  | 'timeout'
  | 'cancelled'
  | 'unknown'

export interface OmrErrorInfo {
  code: OmrErrorCode
  message: string
  details?: string | null
}

export type RecognitionPhase = 'idle' | 'uploading' | 'running' | 'done' | 'failed'

export interface RecognitionState {
  phase: RecognitionPhase
  stage: string
  progress: number
  engine?: string
  error?: OmrErrorInfo
  result?: OmrResult
}
