import { describe, expect, it } from 'vitest'
import { TempoMap } from './tempoMap'
import { buildSong } from './songBuilder'
import { parseMidi, MidiParseError } from './midiParser'
import { songToMidi } from './midiExport'
import { recognitionToSong } from '@/omr/recognitionToSong'
import { DEMOS } from '@/demo/demoSongs'
import type { OmrResult } from '@/types/omr'

describe('TempoMap', () => {
  it('converts ticks <-> seconds with tempo changes', () => {
    const tm = new TempoMap(480, [
      { tick: 0, bpm: 120 },
      { tick: 960, bpm: 60 },
    ])
    expect(tm.ticksToSeconds(480)).toBeCloseTo(0.5)
    expect(tm.ticksToSeconds(960)).toBeCloseTo(1)
    expect(tm.ticksToSeconds(1440)).toBeCloseTo(2) // 480 ticks at 60bpm = 1s
    expect(tm.secondsToTicks(2)).toBeCloseTo(1440)
  })
})

describe('buildSong', () => {
  it('sorts notes, computes duration and a metronome grid', () => {
    const song = buildSong({
      title: 't',
      source: 'omr',
      ppq: 480,
      tempos: [{ tick: 0, bpm: 120 }],
      timeSignatures: [{ tick: 0, numerator: 3, denominator: 4 }],
      trackNames: ['a'],
      notes: [
        { midi: 64, tick: 480, durationTicks: 480, velocity: 0.8, track: 0 },
        { midi: 60, tick: 0, durationTicks: 480, velocity: 0.8, track: 0 },
        { midi: 200, tick: 0, durationTicks: 480, velocity: 0.8, track: 0 }, // invalid, dropped
      ],
    })
    expect(song.notes.map((n) => n.midi)).toEqual([60, 64])
    expect(song.durationSec).toBeCloseTo(1)
    expect(song.beats.length).toBe(2) // song is 2 beats long
    expect(song.beats.filter((b) => b.accent).length).toBe(1)
  })
})

describe('MIDI round trip', () => {
  it('exports and re-imports a demo song without changing notes', () => {
    const song = DEMOS[0].build()
    const back = parseMidi(songToMidi(song))
    expect(back.notes.length).toBe(song.notes.length)
    expect(back.notes.map((n) => n.midi)).toEqual(song.notes.map((n) => n.midi))
    expect(back.durationSec).toBeCloseTo(song.durationSec, 1)
    expect(back.tempos[0].bpm).toBeCloseTo(song.tempos[0].bpm, 0)
  })
  it('rejects non-MIDI data with a clear error', () => {
    expect(() => parseMidi(new Uint8Array([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]))).toThrow(MidiParseError)
  })
  it('rejects truncated MIDI', () => {
    const bytes = songToMidi(DEMOS[1].build()).slice(0, 30)
    expect(() => parseMidi(bytes)).toThrow(MidiParseError)
  })
})

describe('recognitionToSong', () => {
  it('maps beats to ticks and keeps bounding boxes', () => {
    const result: OmrResult = {
      engine: 'x',
      engineName: 'X',
      pageCount: 1,
      supportsHighlight: true,
      tempos: [{ beat: 0, bpm: 90 }],
      tempoSource: 'default',
      timeSignatures: [{ beat: 0, numerator: 4, denominator: 4 }],
      timeSignatureSource: 'detected',
      notes: [{ midi: 60, startBeat: 1, durationBeats: 0.5, staff: 0, voice: 1, velocity: 80, measure: 1, page: 0, bbox: { x: 0.1, y: 0.1, w: 0.01, h: 0.01 } }],
      measures: [{ index: 1, page: 0, startBeat: 0, endBeat: 4, bbox: { x: 0, y: 0, w: 1, h: 0.1 } }],
      warnings: [],
      stats: {},
    }
    const song = recognitionToSong(result, 'piece')
    expect(song.notes[0].tick).toBe(480)
    expect(song.notes[0].startSec).toBeCloseTo(60 / 90)
    expect(song.notes[0].bbox?.x).toBe(0.1)
    expect(song.supportsHighlight).toBe(true)
    expect(song.measures[0].endSec).toBeCloseTo((4 * 60) / 90)
  })
})
