import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { getPlaybackEngine, type PlaybackEngine } from '@/audio/playbackEngine'
import { settingsStore, updateSettings } from '@/services/settingsStore'
import { useStore } from './useStore'
import type { Song, TransportState } from '@/types/music'
import { useToast } from './useToast'

interface PlayerApi {
  engine: PlaybackEngine
  song: Song | null
  state: TransportState
  speed: number
  metronome: boolean
  loadSong(song: Song | null, autoplay?: boolean): void
  play(): void
  pause(): void
  toggle(): void
  stop(): void
  restart(): void
  seek(sec: number): void
  setSpeed(s: number): void
  setMetronome(on: boolean): void
  setVolume(v: number): void
}

const Ctx = createContext<PlayerApi | null>(null)

export function PlayerProvider({ children }: { children: ReactNode }) {
  const engine = useMemo(() => getPlaybackEngine(), [])
  const toast = useToast()
  const [song, setSong] = useState<Song | null>(null)
  const [speed, setSpeedState] = useState(() => settingsStore.get().defaultSpeed)
  const [metronome, setMetronomeState] = useState(false)
  const state = useStore(engine.transport)
  const settings = useStore(settingsStore)
  const raf = useRef(0)

  // apply persisted settings to the audio graph
  useEffect(() => {
    engine.setVolume(settings.volume)
    engine.setMetronomeVolume(settings.metronomeVolume)
    engine.piano.setForceSynth(settings.pianoSource === 'synth')
  }, [engine, settings.volume, settings.metronomeVolume, settings.pianoSource])
  useEffect(() => {
    engine.setSpeed(speed)
  }, [engine, speed])

  // start loading piano samples as early as the browser allows (no gesture needed to fetch)
  useEffect(() => {
    if (settingsStore.get().pianoSource !== 'synth') void engine.piano.loadSamples()
  }, [engine])

  // animation loop that drives key / measure highlighting from the audio clock
  useEffect(() => {
    if (state !== 'playing') return
    const loop = () => {
      engine.updateVisuals()
      raf.current = requestAnimationFrame(loop)
    }
    raf.current = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf.current)
  }, [engine, state])

  const loadSong = useCallback(
    (s: Song | null, autoplay = false) => {
      engine.load(s)
      setSong(s)
      if (s && autoplay) void engine.play().then(() => engine.error && toast.show(engine.error, 'error'))
    },
    [engine, toast],
  )

  const play = useCallback(async () => {
    await engine.play()
    if (engine.error) toast.show(engine.error, 'error')
  }, [engine, toast])

  const api = useMemo<PlayerApi>(
    () => ({
      engine,
      song,
      state,
      speed,
      metronome,
      loadSong,
      play: () => void play(),
      pause: () => engine.pause(),
      toggle: () => (engine.transport.get() === 'playing' ? engine.pause() : void play()),
      stop: () => engine.stop(),
      restart: () => {
        engine.seek(0)
        void play()
      },
      seek: (s) => engine.seek(s),
      setSpeed: setSpeedState,
      setMetronome: (on) => {
        setMetronomeState(on)
        engine.setMetronome(on)
        if (on) void engine.ensureStarted()
      },
      setVolume: (v) => updateSettings({ volume: v }),
    }),
    [engine, song, state, speed, metronome, loadSong, play],
  )
  return <Ctx.Provider value={api}>{children}</Ctx.Provider>
}

export function usePlayer(): PlayerApi {
  const v = useContext(Ctx)
  if (!v) throw new Error('usePlayer must be used inside PlayerProvider')
  return v
}

/** Playback position in seconds, refreshed ~30 times per second while playing. */
export function usePlaybackTime(): number {
  const { engine, state } = usePlayer()
  const [t, setT] = useState(0)
  useEffect(() => {
    if (state !== 'playing') {
      setT(engine.getPosition())
      return
    }
    let id = 0
    let last = 0
    const loop = (now: number) => {
      if (now - last > 33) {
        last = now
        setT(engine.getPosition())
      }
      id = requestAnimationFrame(loop)
    }
    id = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(id)
  }, [engine, state])
  // after stop/seek while not playing
  useEffect(() => engine.seeks.subscribe(() => state !== 'playing' && setT(engine.getPosition())), [engine, state])
  return t
}
