import { describe, expect, it } from 'vitest'
import { parseNotation, parseNoteName } from './textNotation'
import { composeSong } from './composeSong'
import { recordingToSong } from './recording'

describe('text notation', () => {
  it('parses note names', () => {
    expect(parseNoteName('C4')).toBe(60)
    expect(parseNoteName('F#3')).toBe(54)
    expect(parseNoteName('Bb4')).toBe(70)
    expect(parseNoteName('H4')).toBeNull()
    expect(parseNoteName('C11')).toBeNull()
  })
  it('parses lengths, rests, chords and bars', () => {
    const r = parseNotation('C4 D4:2 | r:1 [C4,E4,G4]:1/2 E4', 0)
    expect(r.errors).toEqual([])
    expect(r.notes.map((n) => [n.midi, n.tick / 480])).toEqual([
      [60, 0], [62, 1], [60, 4], [64, 4], [67, 4], [64, 4.5],
    ])
    expect(r.endBeat).toBe(5.5)
  })
  it('reports invalid tokens instead of guessing', () => {
    const r = parseNotation('C4 X9 D4:abc E4:1:2', 0)
    expect(r.errors.length).toBe(3)
    expect(r.notes.length).toBe(1)
  })
  it('composes a two-hand song and rejects empty input', () => {
    const ok = composeSong({ title: 't', bpm: 120, rightHand: 'C5 D5', leftHand: 'C3:2' })
    expect(ok.song?.notes.length).toBe(3)
    expect(ok.song?.trackNames).toEqual(['Right hand', 'Left hand'])
    expect(ok.song!.durationSec).toBeCloseTo(1, 1)
    expect(composeSong({ title: 't', bpm: 120, rightHand: '', leftHand: '' }).errors.length).toBe(1)
    expect(composeSong({ title: 't', bpm: 120, rightHand: 'Q1', leftHand: '' }).errors[0]).toMatch(/Right hand/)
  })
})

describe('recording', () => {
  it('converts played notes to ticks at the chosen tempo', () => {
    const song = recordingToSong(
      [
        { midi: 60, startSec: 10, endSec: 10.5, velocity: 0.8 },
        { midi: 64, startSec: 10.5, endSec: 11, velocity: 0.8 },
      ],
      120,
      'rec',
    )!
    expect(song.notes[0].tick).toBe(0)
    expect(song.notes[1].tick).toBe(480) // 0.5 s at 120 bpm = 1 beat
    expect(recordingToSong([], 120, 'x')).toBeNull()
  })
})
