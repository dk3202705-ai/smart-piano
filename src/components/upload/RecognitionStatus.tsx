import { AlertTriangle, CheckCircle2, Loader2, ScanLine, ServerOff } from 'lucide-react'
import type { OmrErrorCode, RecognitionState } from '@/types/omr'
import { Badge } from '@/components/ui/Badge'

const ADVICE: Partial<Record<OmrErrorCode, string>> = {
  unsupported_sheet:
    'Works best with clean, printed (engraved) piano scores at 150 dpi or more. Handwritten music, phone photos with strong shadows, and very low-resolution scans are not supported by the built-in recognizer.',
  corrupt_file: 'Try re-exporting or re-downloading the file, then upload it again.',
  engine_unavailable: 'Open Settings → Recognition to see which engines are installed and how to install the missing one.',
  recognition_failed: 'The page was readable but no notes could be extracted. Try a higher-resolution scan or another recognition engine.',
}

export function RecognitionStatus({ state, hasSheet }: { state: RecognitionState; hasSheet: boolean }) {
  const pct = Math.round(state.progress * 100)

  return (
    <section className="panel p-4 sm:p-5" aria-label="Recognition status" aria-live="polite" data-testid="recognition-status">
      <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-400">
        <ScanLine className="size-4 text-violet-300" /> Recognition
      </h2>

      {state.phase === 'idle' && (
        <p className="text-sm text-slate-400">
          {hasSheet ? 'Ready. Press “Recognize music” to read the notation and convert it to MIDI.' : 'Upload sheet music to begin.'}
        </p>
      )}

      {(state.phase === 'uploading' || state.phase === 'running') && (
        <div>
          <div className="mb-2 flex items-center justify-between gap-3 text-sm">
            <span className="flex items-center gap-2 text-slate-200">
              <Loader2 className="size-4 animate-spin text-violet-300" /> {state.stage || 'Working…'}
            </span>
            <span className="tabular-nums text-slate-400">{pct}%</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-white/10" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
            <div className="progress-shimmer h-full rounded-full transition-[width] duration-300" style={{ width: `${Math.max(4, pct)}%` }} />
          </div>
          {state.engine && <p className="mt-2 text-xs text-slate-500">Engine: {state.engine}</p>}
        </div>
      )}

      {state.phase === 'failed' && state.error && (
        <div role="alert" className="rounded-xl border border-rose-400/25 bg-rose-500/10 p-3.5">
          <p className="flex items-start gap-2 text-sm font-semibold text-rose-200">
            {state.error.code === 'backend_unreachable' ? <ServerOff className="mt-0.5 size-4 shrink-0" /> : <AlertTriangle className="mt-0.5 size-4 shrink-0" />}
            {state.error.message}
          </p>
          {state.error.details && <pre className="mt-2 whitespace-pre-wrap break-words rounded-lg bg-black/30 p-2.5 text-xs text-rose-100/80">{state.error.details}</pre>}
          {ADVICE[state.error.code] && <p className="mt-2 text-xs text-rose-100/80">{ADVICE[state.error.code]}</p>}
          <p className="mt-2 text-xs text-slate-400">
            No music was generated. Nothing is played unless it was actually recognized. You can still import a MIDI file or use a demo.
          </p>
        </div>
      )}

      {state.phase === 'done' && state.result && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="good">
              <CheckCircle2 className="size-3.5" /> Recognized
            </Badge>
            <Badge tone="accent">{state.result.engineName ?? state.result.engine}</Badge>
            {state.result.notes.length > 0 && <Badge>{state.result.notes.length} notes</Badge>}
            {state.result.measures.length > 0 && <Badge>{state.result.measures.length} measures</Badge>}
            {state.result.tempos[0] && (
              <Badge tone={state.result.tempoSource === 'detected' ? 'neutral' : 'warn'}>
                {Math.round(state.result.tempos[0].bpm)} BPM · {state.result.tempoSource}
              </Badge>
            )}
            {state.result.timeSignatures[0] && (
              <Badge tone={state.result.timeSignatureSource === 'default' ? 'warn' : 'neutral'}>
                {state.result.timeSignatures[0].numerator}/{state.result.timeSignatures[0].denominator} · {state.result.timeSignatureSource}
              </Badge>
            )}
            <Badge tone={state.result.supportsHighlight ? 'good' : 'neutral'}>{state.result.supportsHighlight ? 'Live highlighting' : 'No highlighting'}</Badge>
          </div>
          {state.result.warnings.length > 0 && (
            <details className="rounded-xl border border-amber-400/25 bg-amber-500/10 p-3 text-sm text-amber-100" open={state.result.warnings.length <= 3}>
              <summary className="cursor-pointer font-semibold">
                {state.result.warnings.length} recognition warning{state.result.warnings.length > 1 ? 's' : ''} — the result may be imperfect
              </summary>
              <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-amber-100/90">
                {state.result.warnings.map((w, i) => (
                  <li key={i}>{w}</li>
                ))}
              </ul>
            </details>
          )}
          <p className="text-xs text-slate-500">Automatic recognition can make mistakes — listen and compare with the score.</p>
        </div>
      )}
    </section>
  )
}
