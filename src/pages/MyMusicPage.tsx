import { FileUp, Library } from 'lucide-react'
import type { Route } from '@/hooks/useRoute'
import { useLibrary } from '@/hooks/useLibrary'
import { useStudio } from '@/hooks/StudioContext'
import { usePlayer } from '@/hooks/PlayerContext'
import { LibraryList } from '@/components/ui/LibraryList'
import type { LibraryItem } from '@/types/library'

export function MyMusicPage({ go }: { go: (r: Route) => void }) {
  const { items, loading, error, remove } = useLibrary()
  const studio = useStudio()
  const player = usePlayer()

  const open = async (it: LibraryItem) => {
    await studio.openLibraryItem(it)
    if (it.source === 'omr') go('upload')
    player.play()
  }

  return (
    <div className="fade-up mx-auto w-full max-w-6xl">
      <p className="mb-4 text-sm text-slate-400">Everything you recognize or import is saved in this browser (IndexedDB) — nothing leaves your device except files you send to the recognizer.</p>
      {error && <p className="mb-4 rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-sm text-rose-200">Library unavailable: {error}</p>}
      {!loading && items.length === 0 && !error && (
        <div className="panel grid place-items-center gap-3 px-6 py-16 text-center">
          <Library className="size-10 text-slate-500" />
          <p className="font-semibold text-slate-200">Your library is empty</p>
          <p className="max-w-sm text-sm text-slate-400">Recognized sheet music and imported MIDI files will appear here.</p>
          <button className="btn btn-primary" onClick={() => go('upload')}>
            <FileUp className="size-4" /> Upload sheet music
          </button>
        </div>
      )}
      <LibraryList items={items} onOpen={(it) => void open(it)} onDelete={(it) => void remove(it.id)} />
    </div>
  )
}
