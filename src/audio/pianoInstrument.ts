import * as Tone from 'tone'
import { midiToName } from '@/utils/notes'

export type PianoMode = 'loading' | 'samples' | 'synth' | 'error'

const SAMPLE_NOTES: Record<string, string> = {}
for (let o = 0; o <= 7; o++) {
  for (const [name, file] of [['A', 'A'], ['C', 'C'], ['D#', 'Ds'], ['F#', 'Fs']] as const) {
    if (o === 0 && name !== 'A') continue
    SAMPLE_NOTES[`${name}${o}`] = `${file}${o}.mp3`
  }
}
SAMPLE_NOTES['C8'] = 'C8.mp3'

const CDN_BASE = 'https://tonejs.github.io/audio/salamander/'
const LOCAL_BASE = '/samples/salamander/'
const LOAD_TIMEOUT_MS = 20000

async function localSamplesAvailable(): Promise<boolean> {
  try {
    const res = await fetch(`${LOCAL_BASE}C4.mp3`, { method: 'HEAD' })
    // Vite's SPA fallback answers 200 with text/html for unknown paths: check the type.
    return res.ok && (res.headers.get('content-type') ?? '').includes('audio')
  } catch {
    return false
  }
}

/**
 * Piano voice. Starts with a built-in synthesized piano so the app is instantly playable,
 * then upgrades to the Salamander Grand Piano samples (local copy if present, else CDN).
 */
export class PianoInstrument {
  readonly output = new Tone.Volume(0)
  private synth: Tone.PolySynth
  private sampler: Tone.Sampler | null = null
  private samplesReady = false
  private forceSynth = false
  mode: PianoMode = 'synth'
  loadError: string | null = null
  private listeners = new Set<() => void>()
  private loadStarted = false

  constructor() {
    const filter = new Tone.Filter({ frequency: 3800, type: 'lowpass', rolloff: -12 })
    this.synth = new Tone.PolySynth(Tone.Synth, {
      oscillator: { type: 'fattriangle', spread: 12, count: 3 },
      envelope: { attack: 0.004, decay: 1.4, sustain: 0.0, release: 0.9 },
      volume: -8,
    }).connect(filter)
    this.synth.maxPolyphony = 64
    filter.connect(this.output)
    this.output.toDestination()
  }

  onChange(fn: () => void): () => void {
    this.listeners.add(fn)
    return () => this.listeners.delete(fn)
  }

  private emit(): void {
    this.listeners.forEach((l) => l())
  }

  /** Begin loading samples (idempotent). Safe to call before any user gesture. */
  async loadSamples(): Promise<void> {
    if (this.loadStarted) return
    this.loadStarted = true
    this.mode = this.forceSynth ? 'synth' : 'loading'
    this.emit()
    const baseUrl = (await localSamplesAvailable()) ? LOCAL_BASE : CDN_BASE
    await new Promise<void>((resolve) => {
      let done = false
      const finish = (ok: boolean, err?: string) => {
        if (done) return
        done = true
        clearTimeout(timer)
        if (ok) {
          this.samplesReady = true
          this.loadError = null
        } else {
          this.loadError = err ?? 'Unknown error'
        }
        if (ok) this.mode = this.forceSynth ? 'synth' : 'samples'
        else this.mode = 'error'
        this.emit()
        resolve()
      }
      const timer = setTimeout(() => finish(false, 'Timed out loading piano samples.'), LOAD_TIMEOUT_MS)
      try {
        this.sampler = new Tone.Sampler({
          urls: SAMPLE_NOTES,
          baseUrl,
          release: 1.2,
          onload: () => finish(true),
          onerror: (e) => finish(false, e instanceof Error ? e.message : 'Failed to load piano samples.'),
        }).connect(this.output)
      } catch (e) {
        finish(false, e instanceof Error ? e.message : String(e))
      }
    })
  }

  /** Allow the user to force the synthesized voice (Settings). */
  setForceSynth(force: boolean): void {
    this.forceSynth = force
    if (this.samplesReady) this.mode = force ? 'synth' : 'samples'
    this.emit()
  }

  setVolume(linear: number): void {
    this.output.volume.value = linear <= 0.001 ? -Infinity : 20 * Math.log10(linear) - 6
  }

  private get useSampler(): boolean {
    return this.samplesReady && !this.forceSynth && !!this.sampler
  }

  triggerAttack(midi: number, velocity = 0.8, time?: number): void {
    const name = midiToName(midi)
    if (this.useSampler) this.sampler!.triggerAttack(name, time, velocity)
    else this.synth.triggerAttack(name, time, velocity)
  }

  triggerRelease(midi: number, time?: number): void {
    const name = midiToName(midi)
    if (this.useSampler) this.sampler!.triggerRelease(name, time)
    else this.synth.triggerRelease(name, time)
  }

  triggerAttackRelease(midi: number, duration: number, time: number, velocity = 0.8): void {
    const name = midiToName(midi)
    if (this.useSampler) this.sampler!.triggerAttackRelease(name, duration, time, velocity)
    else this.synth.triggerAttackRelease(name, duration, time, velocity)
  }

  releaseAll(): void {
    this.sampler?.releaseAll()
    this.synth.releaseAll()
  }
}
