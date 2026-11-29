import { Menu } from 'lucide-react'
import type { Route } from '@/hooks/useRoute'
import { Logo } from './Sidebar'
import { useBackendStatus } from '@/hooks/useBackendStatus'
import { Badge } from '@/components/ui/Badge'
import { usePlayer } from '@/hooks/PlayerContext'
import { useSyncExternalStore } from 'react'

const TITLES: Record<Route, string> = {
  home: 'Welcome to Smart Piano',
  'my-music': 'My Music',
  upload: 'Upload Sheet Music',
  midi: 'MIDI Library',
  settings: 'Settings',
}

export function Header({ route, onMenu }: { route: Route; onMenu: () => void }) {
  const { status } = useBackendStatus()
  const { engine } = usePlayer()
  const mode = useSyncExternalStore(engine.piano.onChange.bind(engine.piano), () => engine.piano.mode)
  const anyEngine = status?.engines.some((e) => e.available)
  return (
    <header className="flex items-center justify-between gap-3 border-b border-white/[0.07] px-4 py-3 sm:px-6">
      <div className="flex items-center gap-3">
        <button className="btn btn-icon lg:hidden" onClick={onMenu} aria-label="Open menu">
          <Menu className="size-5" />
        </button>
        <div className="lg:hidden">
          <Logo />
        </div>
        <h1 className="hidden text-xl font-bold tracking-tight text-white lg:block">{TITLES[route]}</h1>
      </div>
      <div className="hidden flex-wrap items-center justify-end gap-2 sm:flex">
        <Badge tone={mode === 'samples' ? 'good' : mode === 'error' ? 'warn' : 'neutral'}>
          {mode === 'samples' ? 'Grand piano samples' : mode === 'loading' ? 'Loading piano…' : mode === 'error' ? 'Synth piano (samples offline)' : 'Synth piano'}
        </Badge>
        {status && (
          <Badge tone={!status.reachable ? 'bad' : anyEngine ? 'good' : 'warn'}>
            {!status.reachable ? 'Backend offline' : anyEngine ? 'Recognition ready' : 'No OMR engine'}
          </Badge>
        )}
      </div>
    </header>
  )
}
