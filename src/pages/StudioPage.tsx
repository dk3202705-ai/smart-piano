import { FileUp, Loader2, Sparkles, Trash2, X } from 'lucide-react'
import { useStudio } from '@/hooks/StudioContext'
import { useBackendStatus } from '@/hooks/useBackendStatus'
import { UploadPanel } from '@/components/upload/UploadPanel'
import { RecognitionStatus } from '@/components/upload/RecognitionStatus'
import { SheetViewer } from '@/components/sheet/SheetViewer'
import { settingsStore, updateSettings } from '@/services/settingsStore'
import { useStore } from '@/hooks/useStore'

export function StudioPage() {
  const studio = useStudio()
  const { status } = useBackendStatus()
  const settings = useStore(settingsStore)
  const { sheet, recognition } = studio

  const onFiles = (files: File[]) => void studio.addFile(files[0])

  if (!sheet) {
    return (
      <div className="fade-up mx-auto flex w-full max-w-3xl flex-col gap-4">
        <UploadPanel onFiles={onFiles} error={studio.loadError} />
        <RecognitionStatus state={recognition} hasSheet={false} />
      </div>
    )
  }

  const engines = status?.engines ?? []
  return (
    <div className="fade-up grid min-h-0 flex-1 gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(320px,400px)]">
      <section className="panel flex min-h-[420px] min-w-0 flex-col p-3 sm:p-4" aria-label="Sheet music preview">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="truncate text-sm font-semibold text-slate-200" title={sheet.name}>
            {sheet.name}
          </h2>
          <button className="btn !px-3 !py-1.5 text-xs" onClick={studio.removeSheet} aria-label="Remove file">
            <Trash2 className="size-3.5" /> Remove
          </button>
        </div>
        <SheetViewer doc={sheet.doc} />
      </section>

      <div className="flex min-w-0 flex-col gap-4">
        <section className="panel p-4 sm:p-5" aria-label="Recognition controls">
          <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-400" htmlFor="engine">
            Recognition engine
          </label>
          <select
            id="engine"
            value={settings.engine}
            onChange={(e) => updateSettings({ engine: e.target.value })}
            disabled={studio.busy}
            className="mb-3 w-full rounded-xl border border-white/10 bg-navy-800 px-3 py-2.5 text-sm text-slate-100"
          >
            <option value="auto">Automatic (best available)</option>
            {engines.map((e) => (
              <option key={e.id} value={e.id} disabled={!e.available}>
                {e.name}
                {e.available ? '' : ' — not available'}
              </option>
            ))}
          </select>
          <div className="flex gap-2">
            {studio.busy ? (
              <button className="btn flex-1" onClick={studio.cancelRecognition}>
                <X className="size-4" /> Cancel
              </button>
            ) : (
              <button className="btn btn-primary flex-1" onClick={() => void studio.recognize()}>
                {recognition.phase === 'done' ? <Sparkles className="size-4" /> : <FileUp className="size-4" />}
                {recognition.phase === 'done' ? 'Recognize again' : 'Recognize music'}
              </button>
            )}
          </div>
          {studio.busy && (
            <p className="mt-2 flex items-center gap-2 text-xs text-slate-400">
              <Loader2 className="size-3.5 animate-spin" /> Processing may take a while for large PDFs.
            </p>
          )}
        </section>
        <RecognitionStatus state={recognition} hasSheet />
        <details className="panel p-4 text-sm text-slate-300">
          <summary className="cursor-pointer font-semibold text-slate-200">Replace file</summary>
          <div className="mt-3">
            <UploadPanel onFiles={onFiles} compact error={studio.loadError} />
          </div>
        </details>
      </div>
    </div>
  )
}
