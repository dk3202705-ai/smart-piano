import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { usePlayer } from '@/hooks/PlayerContext'
import { useStore } from '@/hooks/useStore'
import { settingsStore } from '@/services/settingsStore'
import { KEY_MAP } from '@/hooks/usePianoKeyboardInput'
import { isBlackKey, midiToName, NOTE_NAMES } from '@/utils/notes'

const LOWEST = 21 // A0
const HIGHEST = 108 // C8
const BLACK_OFFSET: Record<number, number> = { 1: -0.12, 3: 0.12, 6: -0.14, 8: 0, 10: 0.14 }

interface KeyDef {
  midi: number
  black: boolean
  /** white-key index (for black keys: the white key to its left) */
  whiteIndex: number
}

const KEYS: KeyDef[] = (() => {
  const out: KeyDef[] = []
  let w = -1
  for (let m = LOWEST; m <= HIGHEST; m++) {
    const black = isBlackKey(m)
    if (!black) w++
    out.push({ midi: m, black, whiteIndex: w })
  }
  return out
})()
const WHITE_COUNT = KEYS.filter((k) => !k.black).length

interface KeyProps {
  def: KeyDef
  whiteW: number
  on: boolean
  hand: number | null
  label: string | null
  hint: string | null
}

const Key = memo(function Key({ def, whiteW, on, hand, label, hint }: KeyProps) {
  if (def.black) {
    const bw = whiteW * 0.6
    const left = (def.whiteIndex + 1) * whiteW - bw / 2 + (BLACK_OFFSET[def.midi % 12] ?? 0) * bw
    return (
      <div
        className="key-black"
        data-midi={def.midi}
        data-on={on}
        data-hand={on && hand !== null ? hand : undefined}
        style={{ left, width: bw, height: '62%' }}
        role="button"
        aria-label={midiToName(def.midi)}
        aria-pressed={on}
      >
        {label && (
          <span className="pointer-events-none absolute bottom-1.5 left-0 right-0 text-center text-[9px] font-medium text-slate-300/80">{label}</span>
        )}
        {hint && <span className="pointer-events-none absolute bottom-6 left-0 right-0 text-center text-[10px] font-bold uppercase text-violet-300">{hint}</span>}
      </div>
    )
  }
  return (
    <div
      className="key-white"
      data-midi={def.midi}
      data-on={on}
        data-hand={on && hand !== null ? hand : undefined}
      style={{ left: def.whiteIndex * whiteW, width: whiteW }}
      role="button"
      aria-label={midiToName(def.midi)}
      aria-pressed={on}
    >
      {hint && <span className="pointer-events-none absolute bottom-7 left-0 right-0 text-center text-[11px] font-bold uppercase text-violet-600">{hint}</span>}
      {label && (
        <span
          className={`pointer-events-none absolute bottom-1.5 left-0 right-0 text-center text-[10px] font-semibold ${
            on ? 'text-white' : def.midi % 12 === 0 ? 'text-violet-700' : 'text-slate-500'
          }`}
        >
          {label}
        </span>
      )}
    </div>
  )
})

export function PianoKeyboard() {
  const { engine, song } = usePlayer()
  const settings = useStore(settingsStore)
  const activity = useStore(engine.activity)
  const userNotes = useStore(engine.userNotes)
  const scroller = useRef<HTMLDivElement>(null)
  const keysRef = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(1024)
  const [scrollLeft, setScrollLeft] = useState(0)

  useLayoutEffect(() => {
    const el = scroller.current
    if (!el) return
    const ro = new ResizeObserver(() => setWidth(el.clientWidth))
    ro.observe(el)
    setWidth(el.clientWidth)
    return () => ro.disconnect()
  }, [])

  // Responsive key size: ~5 octaves on desktop, ~3.4 on tablets, 3 octaves scrollable on phones.
  const visibleWhites = width >= 1100 ? 36 : width >= 700 ? 24 : 21
  const whiteW = Math.max(width < 700 ? 26 : 24, width / visibleWhites)
  const totalW = whiteW * WHITE_COUNT

  const whiteX = useCallback((midi: number) => KEYS[midi - LOWEST].whiteIndex * whiteW, [whiteW])

  // initial position: middle of the song's range, else around middle C
  const didInit = useRef(false)
  useEffect(() => {
    const el = scroller.current
    if (!el || didInit.current) return
    didInit.current = true
    const mid = song && song.notes.length ? Math.round(song.notes.reduce((s, n) => s + n.midi, 0) / song.notes.length) : 60
    el.scrollLeft = Math.max(0, whiteX(Math.min(HIGHEST, Math.max(LOWEST, mid))) - el.clientWidth / 2)
  }, [song, whiteX])

  // center the keyboard on a newly loaded song
  useEffect(() => {
    const el = scroller.current
    if (!el || !song || song.notes.length === 0) return
    const lo = Math.min(...song.notes.map((n) => n.midi))
    const hi = Math.max(...song.notes.map((n) => n.midi))
    const target = (whiteX(lo) + whiteX(hi)) / 2 + whiteW / 2 - el.clientWidth / 2
    el.scrollTo({ left: Math.max(0, target), behavior: 'smooth' })
  }, [song, whiteX, whiteW])

  // follow the playing notes if they leave the visible area
  useEffect(() => {
    const el = scroller.current
    if (!el || activity.active.size === 0) return
    const xs = [...activity.active.keys()].map(whiteX)
    const lo = Math.min(...xs)
    const hi = Math.max(...xs) + whiteW
    if (lo < el.scrollLeft + whiteW * 2 || hi > el.scrollLeft + el.clientWidth - whiteW * 2) {
      el.scrollTo({ left: Math.max(0, (lo + hi) / 2 - el.clientWidth / 2), behavior: 'smooth' })
    }
  }, [activity, whiteX, whiteW])

  // ---- pointer input (mouse, touch, pen; multi-touch + glissando) ----
  const pointers = useRef(new Map<number, number>())
  useEffect(() => {
    const el = keysRef.current
    if (!el) return
    const midiAt = (x: number, y: number): number | null => {
      const t = document.elementFromPoint(x, y)?.closest<HTMLElement>('[data-midi]')
      return t && el.contains(t) ? Number(t.dataset.midi) : null
    }
    const release = (id: number) => {
      const m = pointers.current.get(id)
      if (m !== undefined) {
        pointers.current.delete(id)
        const stillHeld = [...pointers.current.values()].includes(m)
        if (!stillHeld) engine.noteOff(m)
      }
    }
    const down = (e: PointerEvent) => {
      if (e.pointerType === 'mouse' && e.button !== 0) return
      const m = midiAt(e.clientX, e.clientY)
      if (m === null) return
      e.preventDefault()
      pointers.current.set(e.pointerId, m)
      void engine.noteOn(m, 0.55 + Math.min(0.4, (e.pressure || 0.5) * 0.4))
    }
    const move = (e: PointerEvent) => {
      if (!pointers.current.has(e.pointerId)) return
      const m = midiAt(e.clientX, e.clientY)
      const cur = pointers.current.get(e.pointerId)
      if (m !== null && m !== cur) {
        release(e.pointerId)
        pointers.current.set(e.pointerId, m)
        void engine.noteOn(m, 0.7)
      }
    }
    const up = (e: PointerEvent) => release(e.pointerId)
    el.addEventListener('pointerdown', down)
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    window.addEventListener('pointercancel', up)
    return () => {
      el.removeEventListener('pointerdown', down)
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      window.removeEventListener('pointercancel', up)
    }
  }, [engine])

  const hints = useMemo(() => {
    const map = new Map<number, string>()
    if (!settings.showKeyboardHints || !settings.computerKeyboard) return map
    for (const [k, off] of Object.entries(KEY_MAP)) map.set((settings.baseOctave + 1) * 12 + off, k)
    return map
  }, [settings.showKeyboardHints, settings.computerKeyboard, settings.baseOctave])

  const shift = (dir: -1 | 1) => scroller.current?.scrollBy({ left: dir * whiteW * 7, behavior: 'smooth' })

  const labelFor = (d: KeyDef): string | null => {
    if (!settings.showNoteLabels) return null
    const n = NOTE_NAMES[d.midi % 12]
    if (d.black) return whiteW >= 40 ? n.replace('#', '♯') : null
    return d.midi % 12 === 0 ? `C${Math.floor(d.midi / 12) - 1}` : n
  }

  // overview strip
  const viewW = scroller.current?.clientWidth ?? width
  const overviewRef = useRef<HTMLDivElement>(null)
  const jumpTo = (clientX: number) => {
    const o = overviewRef.current
    const el = scroller.current
    if (!o || !el) return
    const r = o.getBoundingClientRect()
    const frac = (clientX - r.left) / r.width
    el.scrollLeft = frac * totalW - el.clientWidth / 2
  }

  return (
    <div className="select-none">
      {song && song.trackNames.length === 2 && (
        <div className="mb-1 flex items-center justify-center gap-4 text-[11px] font-medium text-slate-300" aria-label="Hand colours">
          <span className="flex items-center gap-1.5">
            <i className="inline-block size-2.5 rounded-full bg-gradient-to-br from-violet-400 to-blue-400" /> {song.trackNames[0]}
          </span>
          <span className="flex items-center gap-1.5">
            <i className="inline-block size-2.5 rounded-full bg-gradient-to-br from-amber-300 to-orange-500" /> {song.trackNames[1]}
          </span>
        </div>
      )}
      <div className="mb-1.5 flex items-center gap-2 px-1">
        <button className="btn btn-icon !p-1.5" aria-label="Scroll keyboard left" onClick={() => shift(-1)}>
          <ChevronLeft className="size-4" />
        </button>
        <div
          ref={overviewRef}
          className="relative h-3 flex-1 cursor-pointer rounded-full bg-white/5"
          onPointerDown={(e) => {
            ;(e.target as HTMLElement).setPointerCapture?.(e.pointerId)
            jumpTo(e.clientX)
          }}
          onPointerMove={(e) => e.buttons === 1 && jumpTo(e.clientX)}
          aria-hidden
        >
          {song &&
            activity.active.size > 0 &&
            [...activity.active.keys()].map((m) => (
              <span key={m} className="absolute top-0 h-full w-[3px] rounded bg-violet-400" style={{ left: `${(whiteX(m) / totalW) * 100}%` }} />
            ))}
          <div
            className="absolute top-0 h-full rounded-full border border-violet-400/70 bg-violet-500/20"
            style={{ left: `${(scrollLeft / totalW) * 100}%`, width: `${Math.min(100, (viewW / totalW) * 100)}%` }}
          />
        </div>
        <button className="btn btn-icon !p-1.5" aria-label="Scroll keyboard right" onClick={() => shift(1)}>
          <ChevronRight className="size-4" />
        </button>
      </div>
      <div
        ref={scroller}
        className="piano-scroll rounded-2xl border border-white/10 bg-black/40 p-1.5 pb-0 shadow-inner"
        onScroll={(e) => setScrollLeft((e.target as HTMLElement).scrollLeft)}
      >
        <div ref={keysRef} className="piano-keys h-[clamp(5rem,13vh,6.5rem)] sm:h-[clamp(6rem,21vh,12rem)]" style={{ width: totalW }} aria-label="Piano keyboard" role="group">
          {KEYS.filter((k) => !k.black).map((d) => (
            <Key key={d.midi} def={d} whiteW={whiteW} on={activity.active.has(d.midi) || userNotes.has(d.midi)} hand={userNotes.has(d.midi) ? null : (activity.tracks.get(d.midi) ?? null)} label={labelFor(d)} hint={hints.get(d.midi) ?? null} />
          ))}
          {KEYS.filter((k) => k.black).map((d) => (
            <Key key={d.midi} def={d} whiteW={whiteW} on={activity.active.has(d.midi) || userNotes.has(d.midi)} hand={userNotes.has(d.midi) ? null : (activity.tracks.get(d.midi) ?? null)} label={labelFor(d)} hint={hints.get(d.midi) ?? null} />
          ))}
        </div>
      </div>
    </div>
  )
}
