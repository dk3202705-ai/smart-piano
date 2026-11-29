import { useEffect } from 'react'
import { usePlayer } from './PlayerContext'
import { settingsStore } from '@/services/settingsStore'
import { useStore } from './useStore'

/** Two-row computer-keyboard layout: offsets in semitones from the base C. */
export const KEY_MAP: Record<string, number> = {
  a: 0, w: 1, s: 2, e: 3, d: 4, f: 5, t: 6, g: 7, y: 8, h: 9, u: 10, j: 11,
  k: 12, o: 13, l: 14, p: 15, ';': 16, "'": 17,
}

export function useComputerKeyboard(): void {
  const { engine } = usePlayer()
  const settings = useStore(settingsStore)
  useEffect(() => {
    if (!settings.computerKeyboard) return
    const held = new Map<string, number>()
    const typing = (t: EventTarget | null) => {
      const el = t as HTMLElement | null
      return !!el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable)
    }
    const down = (e: KeyboardEvent) => {
      if (e.repeat || e.ctrlKey || e.metaKey || e.altKey || typing(e.target)) return
      const k = e.key.toLowerCase()
      if (k === ' ' && !(e.target as HTMLElement)?.closest('button, a')) return
      const off = KEY_MAP[k]
      if (off === undefined || held.has(k)) return
      const midi = (settings.baseOctave + 1) * 12 + off
      held.set(k, midi)
      void engine.noteOn(midi, 0.8)
    }
    const up = (e: KeyboardEvent) => {
      const k = e.key.toLowerCase()
      const midi = held.get(k)
      if (midi === undefined) return
      held.delete(k)
      engine.noteOff(midi)
    }
    const blur = () => {
      held.forEach((m) => engine.noteOff(m))
      held.clear()
    }
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    window.addEventListener('blur', blur)
    return () => {
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
      window.removeEventListener('blur', blur)
      blur()
    }
  }, [engine, settings.computerKeyboard, settings.baseOctave])
}
