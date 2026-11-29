import { useRef, useState } from 'react'
import { Music4, Play, UploadCloud } from 'lucide-react'
import type { Route } from '@/hooks/useRoute'
import { useLibrary } from '@/hooks/useLibrary'
import { useStudio } from '@/hooks/StudioContext'
import { usePlayer } from '@/hooks/PlayerContext'
import { LibraryList } from '@/components/ui/LibraryList'
import { DEMOS } from '@/demo/demoSongs'
import { ComposePanel } from '@/components/upload/ComposePanel'
import type { LibraryItem } from '@/types/library'

export function MidiLibraryPage({ go }: { go: (r: Route) => void }) {
  const { items, remove } = useLibrary()
  const studio = useStudio()
  const player = usePlayer()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const midiItems = items.filter((i) => i.source === 'midi')

  const importFiles = async (files: File[]) => {
    for (const f of files) await studio.importMidi(f)
  }
  const play = async (it: LibraryItem) => {
    await studio.openLibraryItem(it)
    player.play()
  }
  void go

  return (
    <div className="fade-up mx-auto flex w-full max-w-6xl flex-col gap-6">
      <div
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setOver(false)
          void importFiles([...e.dataTransfer.files])
        }}
        className={`flex flex-col items-center gap-3 rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors ${over ? 'border-violet-400 bg-violet-500/10' : 'border-white/15 bg-white/[0.02]'}`}
      >
        <UploadCloud className="size-9 text-violet-300" />
        <p className="font-semibold text-slate-100">Import MIDI files</p>
        <p className="text-sm text-slate-400">Drop .mid / .midi files here (up to 5 MB). They play through the piano synthesizer.</p>
        <button className="btn btn-primary" onClick={() => input.current?.click()}>
          Browse MIDI files
        </button>
        <input
          ref={input}
          type="file"
          accept=".mid,.midi,audio/midi,audio/x-midi"
          multiple
          className="hidden"
          data-testid="midi-input"
          onChange={(e) => {
            const f = [...(e.target.files ?? [])]
            e.target.value = ''
            void importFiles(f)
          }}
        />
      </div>

      <ComposePanel />

      <section>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">Your MIDI files</h2>
        {midiItems.length === 0 ? <p className="text-sm text-slate-500">No MIDI files imported yet.</p> : <LibraryList items={midiItems} onOpen={(it) => void play(it)} onDelete={(it) => void remove(it.id)} />}
      </section>

      <section>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-slate-400">Built-in demos</h2>
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {DEMOS.map((d) => (
            <li key={d.id} className="panel flex items-center gap-3 p-4">
              <Music4 className="size-5 shrink-0 text-blue-300" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-slate-100">{d.title}</p>
                <p className="truncate text-xs text-slate-400">{d.composer}</p>
              </div>
              <button
                className="btn btn-icon"
                aria-label={`Play ${d.title}`}
                onClick={async () => {
                  await studio.loadSongDirect(d.build(), 'demo')
                  player.play()
                }}
              >
                <Play className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
