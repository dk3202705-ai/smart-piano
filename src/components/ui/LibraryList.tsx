import { Download, FileMusic, Play, ScanLine, Trash2 } from 'lucide-react'
import type { LibraryItem } from '@/types/library'
import { Badge } from './Badge'
import { formatTime } from '@/utils/notes'
import { songToMidi, safeFileName } from '@/midi/midiExport'

export function downloadMidi(item: LibraryItem): void {
  const bytes = songToMidi(item.song)
  const url = URL.createObjectURL(new Blob([bytes as BlobPart], { type: 'audio/midi' }))
  const a = document.createElement('a')
  a.href = url
  a.download = `${safeFileName(item.title)}.mid`
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}

interface Props {
  items: LibraryItem[]
  onOpen: (item: LibraryItem) => void
  onDelete: (item: LibraryItem) => void
}

export function LibraryList({ items, onOpen, onDelete }: Props) {
  return (
    <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {items.map((it) => (
        <li key={it.id} className="panel flex flex-col gap-3 p-4" data-testid="library-item">
          <div className="flex items-start gap-3">
            <div className="grid size-10 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-violet-500/30 to-blue-500/30">
              {it.source === 'omr' ? <ScanLine className="size-5 text-violet-200" /> : <FileMusic className="size-5 text-blue-200" />}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold text-slate-100" title={it.title}>
                {it.title}
              </p>
              <p className="text-xs text-slate-400">
                {formatTime(it.durationSec)} · {it.noteCount} notes · {new Date(it.createdAt).toLocaleDateString()}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-1.5">
            <Badge tone={it.source === 'omr' ? 'accent' : 'neutral'}>{it.source === 'omr' ? `Recognized${it.recognition ? ` · ${it.recognition.engineName}` : ''}` : 'MIDI'}</Badge>
            {it.recognition && it.recognition.warnings.length > 0 && <Badge tone="warn">{it.recognition.warnings.length} warnings</Badge>}
          </div>
          <div className="mt-auto flex gap-2">
            <button className="btn btn-primary flex-1 !py-2" onClick={() => onOpen(it)}>
              <Play className="size-4" /> {it.source === 'omr' ? 'Open & play' : 'Play'}
            </button>
            <button className="btn btn-icon" onClick={() => downloadMidi(it)} aria-label={`Export ${it.title} as MIDI`} title="Export MIDI">
              <Download className="size-4" />
            </button>
            <button className="btn btn-icon hover:!border-rose-400/40 hover:!text-rose-300" onClick={() => onDelete(it)} aria-label={`Delete ${it.title}`} title="Delete">
              <Trash2 className="size-4" />
            </button>
          </div>
        </li>
      ))}
    </ul>
  )
}
