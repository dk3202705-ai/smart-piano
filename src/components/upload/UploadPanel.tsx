import { useCallback, useRef, useState, type DragEvent } from 'react'
import { FileMusic, UploadCloud } from 'lucide-react'
import { SHEET_ACCEPT } from '@/services/fileValidation'

interface Props {
  onFiles: (files: File[]) => void
  compact?: boolean
  error?: string | null
}

export function UploadPanel({ onFiles, compact, error }: Props) {
  const [over, setOver] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const depth = useRef(0)

  const onDrop = useCallback(
    (e: DragEvent) => {
      e.preventDefault()
      depth.current = 0
      setOver(false)
      const files = [...e.dataTransfer.files]
      if (files.length) onFiles(files)
    },
    [onFiles],
  )

  return (
    <div
      onDragEnter={(e) => {
        e.preventDefault()
        depth.current++
        setOver(true)
      }}
      onDragLeave={() => {
        if (--depth.current <= 0) setOver(false)
      }}
      onDragOver={(e) => e.preventDefault()}
      onDrop={onDrop}
      data-testid="dropzone"
      className={`flex flex-col items-center justify-center rounded-2xl border-2 border-dashed text-center transition-colors ${
        compact ? 'gap-2 px-4 py-5' : 'gap-4 px-6 py-12 sm:py-16'
      } ${over ? 'border-violet-400 bg-violet-500/10' : 'border-white/15 bg-white/[0.02] hover:border-violet-400/50'}`}
    >
      <div className={`grid place-items-center rounded-2xl bg-gradient-to-br from-violet-500/30 to-blue-500/30 ${compact ? 'size-10' : 'size-16'}`}>
        {over ? <FileMusic className={compact ? 'size-5' : 'size-8'} /> : <UploadCloud className={compact ? 'size-5' : 'size-8'} />}
      </div>
      <div>
        <p className={`font-semibold text-slate-100 ${compact ? 'text-sm' : 'text-lg'}`}>Drop sheet music here</p>
        <p className="mt-1 text-sm text-slate-400">PDF, JPG, JPEG or PNG · up to 25 MB · MIDI files are imported directly</p>
      </div>
      <button className="btn btn-primary" onClick={() => input.current?.click()}>
        Browse files
      </button>
      <input
        ref={input}
        type="file"
        multiple={false}
        accept={`${SHEET_ACCEPT},.mid,.midi,audio/midi`}
        className="hidden"
        data-testid="file-input"
        onChange={(e) => {
          const files = [...(e.target.files ?? [])]
          e.target.value = ''
          if (files.length) onFiles(files)
        }}
      />
      {error && (
        <p role="alert" className="max-w-md rounded-xl border border-rose-400/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
          {error}
        </p>
      )}
    </div>
  )
}
