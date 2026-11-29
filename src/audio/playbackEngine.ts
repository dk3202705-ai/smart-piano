import * as Tone from 'tone'
import type { PlaybackActivity, Song, TransportState } from '@/types/music'
import { createStore, type Store } from '@/utils/store'
import { PianoInstrument } from './pianoInstrument'
import { unlockIOSAudio } from './iosUnlock'
import type { RecordedNote } from '@/music/recording'

const LOOKAHEAD_SEC = 0.12
const TIMER_MS = 25
const EMPTY_ACTIVITY: PlaybackActivity = { active: new Map(), noteIds: new Set(), tracks: new Map(), measure: null, page: null }

/**
 * Audio playback + visual activity.
 *
 * Playback runs on its own scheduler against the AudioContext clock ("tale of two clocks"):
 * song time (seconds at 1x) is anchored to an audio-clock timestamp, so pause/seek/speed
 * changes simply re-anchor. Visual state (active keys, measure) is derived from that same
 * clock, compensated by the output latency, so keys light up when the sound is heard.
 */
export class PlaybackEngine {
  readonly piano = new PianoInstrument()
  readonly activity: Store<PlaybackActivity> = createStore(EMPTY_ACTIVITY)
  readonly transport: Store<TransportState> = createStore<TransportState>('idle')
  /** Incremented whenever the position jumps while not playing (seek/stop/end). */
  readonly seeks: Store<number> = createStore(0)
  readonly userNotes: Store<ReadonlySet<number>> = createStore<ReadonlySet<number>>(new Set())
  /** Fires when playback reaches the end of the song. */
  onEnded: (() => void) | null = null

  private song: Song | null = null
  private speed = 1
  private anchorSong = 0
  private anchorClock = 0
  private pausedAt = 0
  private nextNote = 0
  private nextBeat = 0
  private timer: ReturnType<typeof setInterval> | null = null
  private metronomeOn = false
  private metronome: Tone.Synth | null = null
  private metronomeVolume = 0.6
  private audioError: string | null = null
  private userHeld = new Set<number>()
  private recording: { pending: Map<number, { start: number; vel: number }>; notes: RecordedNote[] } | null = null
  /** Number of notes captured so far (for the UI). */
  readonly recordedCount: Store<number> = createStore(0)

  get started(): boolean {
    return Tone.getContext().state === 'running'
  }
  get error(): string | null {
    return this.audioError
  }

  /** Must be called from a user gesture (click/touch/key). Idempotent. */
  async ensureStarted(): Promise<boolean> {
    unlockIOSAudio()
    try {
      if (Tone.getContext().state !== 'running') await Tone.start()
      this.audioError = null
      void this.piano.loadSamples()
      return true
    } catch (e) {
      this.audioError = `Audio could not be initialized: ${e instanceof Error ? e.message : String(e)}`
      return false
    }
  }

  // ---- song / transport -------------------------------------------------

  load(song: Song | null): void {
    this.stop()
    this.song = song
    this.publishActivity(0)
  }

  getSong(): Song | null {
    return this.song
  }

  getSpeed(): number {
    return this.speed
  }

  /** Current song position in seconds (1x), from the audio clock. */
  getPosition(): number {
    if (!this.song) return 0
    if (this.transport.get() !== 'playing') return this.pausedAt
    const t = this.anchorSong + (Tone.now() - this.anchorClock) * this.speed
    return Math.min(Math.max(0, t), this.song.durationSec)
  }

  private latency(): number {
    const ctx = Tone.getContext().rawContext as AudioContext
    return (ctx.outputLatency || 0) + (ctx.baseLatency || 0)
  }

  async play(): Promise<void> {
    if (!this.song || this.song.notes.length === 0) return
    if (!(await this.ensureStarted())) return
    if (this.transport.get() === 'playing') return
    if (this.pausedAt >= this.song.durationSec - 0.01) this.pausedAt = 0
    this.anchor(this.pausedAt)
    this.transport.set('playing')
    this.timer = setInterval(() => this.tick(), TIMER_MS)
    this.tick()
  }

  pause(): void {
    if (this.transport.get() !== 'playing') return
    this.pausedAt = this.getPosition()
    this.halt()
    this.transport.set('paused')
    this.publishActivity(this.pausedAt)
  }

  stop(): void {
    this.halt()
    this.pausedAt = 0
    this.transport.set('idle')
    this.activity.set(EMPTY_ACTIVITY)
    this.seeks.set(this.seeks.get() + 1)
  }

  seek(sec: number): void {
    if (!this.song) return
    const pos = Math.min(Math.max(0, sec), this.song.durationSec)
    const playing = this.transport.get() === 'playing'
    this.piano.releaseAll()
    this.pausedAt = pos
    if (playing) this.anchor(pos)
    else if (this.transport.get() === 'idle' && pos > 0) this.transport.set('paused')
    this.publishActivity(pos)
    this.seeks.set(this.seeks.get() + 1)
  }

  setSpeed(speed: number): void {
    const pos = this.getPosition()
    this.speed = speed
    if (this.transport.get() === 'playing') this.anchor(pos)
  }

  setMetronome(on: boolean): void {
    this.metronomeOn = on
    if (on) this.ensureMetronome()
    if (this.transport.get() === 'playing') this.nextBeat = this.lowerBeat(this.getPosition())
  }

  setMetronomeVolume(v: number): void {
    this.metronomeVolume = v
    if (this.metronome) this.metronome.volume.value = v <= 0.001 ? -Infinity : 20 * Math.log10(v) - 10
  }

  setVolume(v: number): void {
    this.piano.setVolume(v)
  }

  // ---- manual keyboard --------------------------------------------------

  async noteOn(midi: number, velocity = 0.8): Promise<void> {
    if (!(await this.ensureStarted())) return
    if (this.userHeld.has(midi)) return
    this.userHeld.add(midi)
    this.recording?.pending.set(midi, { start: Tone.now(), vel: velocity })
    this.piano.triggerAttack(midi, velocity)
    this.userNotes.set(new Set(this.userHeld))
  }

  noteOff(midi: number): void {
    if (!this.userHeld.delete(midi)) return
    this.finishRecordedNote(midi)
    this.piano.triggerRelease(midi)
    this.userNotes.set(new Set(this.userHeld))
  }

  // ---- recording the played notes ---------------------------------------

  get isRecording(): boolean {
    return this.recording !== null
  }

  async startRecording(): Promise<boolean> {
    if (!(await this.ensureStarted())) return false
    this.stop()
    this.recording = { pending: new Map(), notes: [] }
    this.recordedCount.set(0)
    return true
  }

  /** Stops recording and returns the played notes (still-held notes are closed at the stop time). */
  stopRecording(): RecordedNote[] {
    const rec = this.recording
    if (!rec) return []
    for (const midi of [...rec.pending.keys()]) this.finishRecordedNote(midi)
    this.recording = null
    return rec.notes
  }

  private finishRecordedNote(midi: number): void {
    const rec = this.recording
    const p = rec?.pending.get(midi)
    if (!rec || !p) return
    rec.pending.delete(midi)
    rec.notes.push({ midi, startSec: p.start, endSec: Math.max(Tone.now(), p.start + 0.05), velocity: p.vel })
    this.recordedCount.set(rec.notes.length)
  }

  // ---- internals ---------------------------------------------------------

  private anchor(songSec: number): void {
    this.anchorSong = songSec
    this.anchorClock = Tone.now() + 0.03
    this.nextNote = this.lowerNote(songSec)
    this.nextBeat = this.lowerBeat(songSec)
  }

  private halt(): void {
    if (this.timer) clearInterval(this.timer)
    this.timer = null
    this.piano.releaseAll()
  }

  private lowerNote(sec: number): number {
    const notes = this.song!.notes
    let lo = 0
    let hi = notes.length
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (notes[mid].startSec < sec - 1e-6) lo = mid + 1
      else hi = mid
    }
    return lo
  }

  private lowerBeat(sec: number): number {
    const beats = this.song!.beats
    let lo = 0
    let hi = beats.length
    while (lo < hi) {
      const mid = (lo + hi) >> 1
      if (beats[mid].sec < sec - 1e-6) lo = mid + 1
      else hi = mid
    }
    return lo
  }

  private ensureMetronome(): void {
    if (this.metronome) return
    this.metronome = new Tone.Synth({
      oscillator: { type: 'square' },
      envelope: { attack: 0.001, decay: 0.04, sustain: 0, release: 0.02 },
    }).toDestination()
    this.setMetronomeVolume(this.metronomeVolume)
  }

  private tick(): void {
    const song = this.song
    if (!song) return
    const now = Tone.now()
    const horizonSong = this.anchorSong + (now + LOOKAHEAD_SEC - this.anchorClock) * this.speed
    const toWall = (songSec: number) => Math.max(now, this.anchorClock + (songSec - this.anchorSong) / this.speed)

    while (this.nextNote < song.notes.length && song.notes[this.nextNote].startSec < horizonSong) {
      const n = song.notes[this.nextNote++]
      const dur = Math.max(0.06, (n.endSec - n.startSec) / this.speed)
      this.piano.triggerAttackRelease(n.midi, dur, toWall(n.startSec), n.velocity)
    }
    if (this.metronomeOn && this.metronome) {
      while (this.nextBeat < song.beats.length && song.beats[this.nextBeat].sec < horizonSong) {
        const b = song.beats[this.nextBeat++]
        this.metronome.triggerAttackRelease(b.accent ? 1568 : 1046, 0.03, toWall(b.sec) + 0.0005)
      }
    }
    // end of song: after the last note finished (plus a small release tail)
    if (this.getRawPosition() >= song.durationSec + 0.15 / this.speed) {
      this.finish()
    }
  }

  private getRawPosition(): number {
    return this.anchorSong + (Tone.now() - this.anchorClock) * this.speed
  }

  private finish(): void {
    this.halt()
    this.pausedAt = 0
    this.transport.set('idle')
    this.activity.set(EMPTY_ACTIVITY)
    this.seeks.set(this.seeks.get() + 1)
    this.onEnded?.()
  }

  /** Called by the UI animation loop (requestAnimationFrame). Updates visual activity from the audio clock. */
  updateVisuals(): void {
    if (!this.song || this.transport.get() !== 'playing') return
    this.publishActivity(Math.max(0, this.getPosition() - this.latency() * this.speed))
  }

  private publishActivity(pos: number): void {
    const song = this.song
    if (!song) return
    const notes = song.notes
    // scan window: any note starting in [pos - maxNoteSec, pos]
    let i = this.lowerNote(pos - song.maxNoteSec - 0.001)
    const active = new Map<number, number>()
    const ids = new Set<number>()
    const tracks = new Map<number, number>()
    let measure: number | null = null
    let page: number | null = null
    for (; i < notes.length && notes[i].startSec <= pos; i++) {
      const n = notes[i]
      if (n.endSec > pos) {
        active.set(n.midi, Math.max(active.get(n.midi) ?? 0, n.velocity))
        ids.add(n.id)
        tracks.set(n.midi, Math.min(tracks.get(n.midi) ?? n.track, n.track))
        if (measure === null && n.measure !== undefined) {
          measure = n.measure
          page = n.page ?? null
        }
      }
    }
    if (measure === null && song.measures.length) {
      const m = song.measures.find((x) => pos >= x.startSec && pos < x.endSec)
      if (m) {
        measure = m.index
        page = m.page
      }
    }
    const prev = this.activity.get()
    if (
      prev.measure === measure &&
      prev.page === page &&
      prev.noteIds.size === ids.size &&
      [...ids].every((id) => prev.noteIds.has(id))
    )
      return
    this.activity.set({ active, noteIds: ids, tracks, measure, page })
  }
}

let singleton: PlaybackEngine | null = null
export function getPlaybackEngine(): PlaybackEngine {
  if (!singleton) {
    singleton = new PlaybackEngine()
    // Debug/test hook (development builds only).
    if (import.meta.env.DEV) (window as unknown as { __smartPiano?: PlaybackEngine }).__smartPiano = singleton
  }
  return singleton
}
