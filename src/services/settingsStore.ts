import { createStore } from '@/utils/store'
import type { Settings } from '@/types/library'

export const DEFAULT_SETTINGS: Settings = {
  defaultSpeed: 1,
  volume: 0.8,
  metronomeVolume: 0.6,
  pianoSource: 'auto',
  showNoteLabels: true,
  showKeyboardHints: false,
  computerKeyboard: true,
  baseOctave: 4,
  engine: 'auto',
  apiBase: '/api',
}

const KEY = 'smart-piano.settings.v1'

function load(): Settings {
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) return { ...DEFAULT_SETTINGS, ...(JSON.parse(raw) as Partial<Settings>) }
  } catch {
    /* storage unavailable or corrupted: use defaults */
  }
  return DEFAULT_SETTINGS
}

export const settingsStore = createStore<Settings>(load())

export function updateSettings(patch: Partial<Settings>): void {
  const next = { ...settingsStore.get(), ...patch }
  settingsStore.set(next)
  try {
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    /* ignore */
  }
}
