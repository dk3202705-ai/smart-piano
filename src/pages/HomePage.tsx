import { ArrowRight, FileUp, Library, Music4, Play, ServerCog } from 'lucide-react'
import type { Route } from '@/hooks/useRoute'
import { useBackendStatus } from '@/hooks/useBackendStatus'
import { DEMOS } from '@/demo/demoSongs'
import { useStudio } from '@/hooks/StudioContext'
import { usePlayer } from '@/hooks/PlayerContext'
import { Badge } from '@/components/ui/Badge'

export function HomePage({ go }: { go: (r: Route) => void }) {
  const { status, loading, refresh } = useBackendStatus()
  const studio = useStudio()
  const player = usePlayer()

  const playDemo = async (id: string) => {
    const d = DEMOS.find((x) => x.id === id)!
    await studio.loadSongDirect(d.build(), 'demo')
    player.play()
  }

  return (
    <div className="fade-up mx-auto flex w-full max-w-5xl flex-col gap-5">
      <section className="panel relative overflow-hidden p-6 sm:p-9">
        <div className="pointer-events-none absolute -right-16 -top-16 size-64 rounded-full bg-violet-500/25 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-20 left-1/3 size-64 rounded-full bg-blue-500/20 blur-3xl" />
        <h2 className="relative max-w-xl text-3xl font-bold tracking-tight text-white sm:text-4xl">
          Turn sheet music into a <span className="bg-gradient-to-r from-violet-300 to-blue-300 bg-clip-text text-transparent">playing piano</span>.
        </h2>
        <p className="relative mt-3 max-w-xl text-slate-300">
          Upload a PDF or photo of piano music, let the recognizer read the notation, and watch the keys play it back — with adjustable speed, a metronome and MIDI export.
        </p>
        <div className="relative mt-6 flex flex-wrap gap-3">
          <button className="btn btn-primary" onClick={() => go('upload')}>
            <FileUp className="size-4" /> Upload sheet music
          </button>
          <button className="btn" onClick={() => go('midi')}>
            <Music4 className="size-4" /> Import MIDI
          </button>
          <button className="btn" onClick={() => go('my-music')}>
            <Library className="size-4" /> My Music
          </button>
        </div>
      </section>

      <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        <section className="panel p-5">
          <h3 className="mb-1 text-sm font-semibold uppercase tracking-wider text-slate-400">Try it instantly</h3>
          <p className="mb-4 text-sm text-slate-400">Built-in public-domain pieces (not recognized from a scan) so you can test the piano and playback right away.</p>
          <ul className="space-y-2">
            {DEMOS.map((d) => (
              <li key={d.id}>
                <button
                  onClick={() => void playDemo(d.id)}
                  className="group flex w-full items-center gap-3 rounded-xl border border-white/[0.06] bg-white/[0.03] p-3 text-left transition hover:border-violet-400/40 hover:bg-white/[0.06]"
                >
                  <span className="grid size-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-violet-500 to-blue-500">
                    <Play className="size-4 translate-x-px" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold text-slate-100">{d.title}</span>
                    <span className="block truncate text-xs text-slate-400">
                      {d.composer} · {d.description}
                    </span>
                  </span>
                  <ArrowRight className="size-4 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-violet-300" />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="panel p-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-400">
              <ServerCog className="size-4" /> Recognition engines
            </h3>
            <button className="text-xs text-violet-300 hover:underline" onClick={refresh}>
              Refresh
            </button>
          </div>
          {loading && !status && <p className="text-sm text-slate-400">Checking backend…</p>}
          {status && !status.reachable && (
            <div className="rounded-xl border border-rose-400/25 bg-rose-500/10 p-3 text-sm text-rose-100">
              <p className="font-semibold">Backend is not running.</p>
              <p className="mt-1 text-xs text-rose-100/80">Playback, the piano and MIDI import work without it. Sheet recognition needs it:</p>
              <pre className="mt-2 overflow-x-auto rounded-lg bg-black/30 p-2 text-[11px]">cd backend && source .venv/bin/activate{'\n'}uvicorn app.main:app --port 8000</pre>
            </div>
          )}
          {status?.reachable && (
            <ul className="space-y-2">
              {status.engines.map((e) => (
                <li key={e.id} className="rounded-xl border border-white/[0.06] bg-white/[0.03] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-slate-100">{e.name}</span>
                    <Badge tone={e.available ? 'good' : 'warn'}>{e.available ? 'Available' : 'Not installed'}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-slate-400">{e.available ? e.description : (e.reason ?? e.description)}</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  )
}
