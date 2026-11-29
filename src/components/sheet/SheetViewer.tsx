import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Maximize, ZoomIn, ZoomOut } from 'lucide-react'
import type { SheetDocument } from '@/services/sheetDocument'
import { usePlayer } from '@/hooks/PlayerContext'
import { useStore } from '@/hooks/useStore'

const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2, 3]

export function SheetViewer({ doc }: { doc: SheetDocument }) {
  const { engine, song } = usePlayer()
  const activity = useStore(engine.activity)
  const [page, setPage] = useState(1)
  const [zoomIdx, setZoomIdx] = useState(2)
  const [boxW, setBoxW] = useState(600)
  const [renderError, setRenderError] = useState<string | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const hlMeasure = useRef<HTMLDivElement>(null)

  useEffect(() => setPage(1), [doc])

  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(() => setBoxW(Math.max(200, el.clientWidth - 2)))
    ro.observe(el)
    setBoxW(Math.max(200, el.clientWidth - 2))
    return () => ro.disconnect()
  }, [])

  const cssWidth = Math.round(boxW * ZOOMS[zoomIdx])
  const aspect = doc.aspects[page - 1] ?? 1.414

  // (re)render the page; debounced so zooming/resizing does not thrash the PDF renderer
  useEffect(() => {
    const c = canvas.current
    if (!c) return
    const signal = { cancelled: false }
    const t = setTimeout(() => {
      doc
        .renderPage(page, c, cssWidth, signal)
        .then(() => !signal.cancelled && setRenderError(null))
        .catch((e) => !signal.cancelled && setRenderError(e instanceof Error ? e.message : String(e)))
    }, 60)
    return () => {
      signal.cancelled = true
      clearTimeout(t)
    }
  }, [doc, page, cssWidth])

  // follow playback across pages
  useEffect(() => {
    if (activity.page !== null && song?.supportsHighlight) {
      const target = activity.page + 1
      if (target >= 1 && target <= doc.pageCount) setPage(target)
    }
  }, [activity.page, doc.pageCount, song?.supportsHighlight])

  const measure = song && activity.measure !== null ? song.measures.find((m) => m.index === activity.measure) : undefined
  const showMeasure = measure?.bbox && measure.page === page - 1 ? measure.bbox : null
  const notes = song ? [...activity.noteIds].map((id) => song.notes[id]).filter((n) => n?.bbox && (n.page ?? 0) === page - 1) : []

  // keep the highlighted measure inside the scroll viewport
  useEffect(() => {
    const el = box.current
    const hl = hlMeasure.current
    if (!el || !hl || !showMeasure) return
    const top = hl.offsetTop
    const bottom = top + hl.offsetHeight
    if (top < el.scrollTop + 20 || bottom > el.scrollTop + el.clientHeight - 20) {
      el.scrollTo({ top: Math.max(0, top - el.clientHeight / 3), behavior: 'smooth' })
    }
  }, [showMeasure?.x, showMeasure?.y, showMeasure])

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <button className="btn btn-icon !p-1.5" disabled={page <= 1} onClick={() => setPage((p) => p - 1)} aria-label="Previous page">
            <ChevronLeft className="size-4" />
          </button>
          <span className="min-w-[88px] text-center text-xs tabular-nums text-slate-300" aria-live="polite">
            Page {page} / {doc.pageCount}
          </span>
          <button className="btn btn-icon !p-1.5" disabled={page >= doc.pageCount} onClick={() => setPage((p) => p + 1)} aria-label="Next page">
            <ChevronRight className="size-4" />
          </button>
        </div>
        <div className="flex items-center gap-1.5">
          <button className="btn btn-icon !p-1.5" disabled={zoomIdx <= 0} onClick={() => setZoomIdx((z) => z - 1)} aria-label="Zoom out">
            <ZoomOut className="size-4" />
          </button>
          <span className="w-12 text-center text-xs tabular-nums text-slate-300">{Math.round(ZOOMS[zoomIdx] * 100)}%</span>
          <button className="btn btn-icon !p-1.5" disabled={zoomIdx >= ZOOMS.length - 1} onClick={() => setZoomIdx((z) => z + 1)} aria-label="Zoom in">
            <ZoomIn className="size-4" />
          </button>
          <button className="btn btn-icon !p-1.5" onClick={() => setZoomIdx(2)} aria-label="Fit to width" title="Fit to width">
            <Maximize className="size-4" />
          </button>
        </div>
      </div>

      <div ref={box} className="scroll-thin relative min-h-[240px] flex-1 overflow-auto rounded-xl border border-white/10 bg-slate-900/60 p-px" data-testid="sheet-scroll">
        <div className="relative mx-auto bg-white" style={{ width: cssWidth, height: cssWidth * aspect }}>
          <canvas ref={canvas} className="block" aria-label={`Sheet music page ${page}`} />
          {/* playback highlights, in normalized page coordinates */}
          <div className="pointer-events-none absolute inset-0" aria-hidden>
            {showMeasure && (
              <div
                ref={hlMeasure}
                className="hl-measure absolute"
                data-testid="hl-measure"
                style={{ left: `${showMeasure.x * 100}%`, top: `${showMeasure.y * 100}%`, width: `${showMeasure.w * 100}%`, height: `${showMeasure.h * 100}%` }}
              />
            )}
            {notes.map((n) => (
              <div
                key={n.id}
                className={`absolute ${n.track === 1 ? 'hl-note-left' : 'hl-note'}`}
                data-testid="hl-note"
                style={{ left: `${n.bbox!.x * 100}%`, top: `${n.bbox!.y * 100}%`, width: `${n.bbox!.w * 100}%`, height: `${n.bbox!.h * 100}%` }}
              />
            ))}
          </div>
        </div>
        {renderError && <p className="p-3 text-sm text-rose-300">Could not render this page: {renderError}</p>}
      </div>
      {song && !song.supportsHighlight && song.source === 'omr' && (
        <p className="mt-2 text-xs text-slate-400">The selected recognizer does not report note positions, so the sheet is not highlighted during playback.</p>
      )}
    </div>
  )
}
