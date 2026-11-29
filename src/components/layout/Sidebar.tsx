import { FileUp, House, Library, Music4, Settings, X } from 'lucide-react'
import type { Route } from '@/hooks/useRoute'

export const NAV: { route: Route; label: string; icon: typeof House }[] = [
  { route: 'home', label: 'Home', icon: House },
  { route: 'my-music', label: 'My Music', icon: Library },
  { route: 'upload', label: 'Upload Sheet Music', icon: FileUp },
  { route: 'midi', label: 'MIDI Library', icon: Music4 },
  { route: 'settings', label: 'Settings', icon: Settings },
]

export function Logo() {
  return (
    <div className="flex items-center gap-3">
      <div className="grid size-10 place-items-center rounded-xl bg-gradient-to-br from-violet-500 to-blue-500 shadow-lg shadow-violet-500/30">
        <svg viewBox="0 0 24 24" className="size-6" fill="none" aria-hidden>
          <rect x="3" y="5" width="18" height="14" rx="2.5" fill="#fff" fillOpacity=".95" />
          <path d="M9 5v14M15 5v14" stroke="#0b1020" strokeOpacity=".35" />
          <rect x="7.4" y="5" width="3" height="8.5" rx="1" fill="#0b1020" />
          <rect x="13.6" y="5" width="3" height="8.5" rx="1" fill="#0b1020" />
        </svg>
      </div>
      <div className="leading-tight">
        <div className="whitespace-nowrap text-lg font-bold tracking-tight text-white">Smart Piano</div>
        <div className="whitespace-nowrap text-[11px] font-medium uppercase tracking-widest text-violet-300/80">Sheet → Sound</div>
      </div>
    </div>
  )
}

interface Props {
  route: Route
  onNavigate: (r: Route) => void
  open: boolean
  onClose: () => void
}

export function Sidebar({ route, onNavigate, open, onClose }: Props) {
  return (
    <>
      {open && <div className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm lg:hidden" onClick={onClose} aria-hidden />}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-white/[0.07] bg-navy-950/95 p-4 backdrop-blur-xl transition-transform duration-200 lg:static lg:z-auto lg:translate-x-0 lg:bg-navy-950/60 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
        aria-label="Main navigation"
      >
        <div className="mb-8 flex items-center justify-between">
          <Logo />
          <button className="btn btn-icon !p-1.5 lg:hidden" onClick={onClose} aria-label="Close menu">
            <X className="size-4" />
          </button>
        </div>
        <nav className="flex flex-1 flex-col gap-1">
          {NAV.map(({ route: r, label, icon: Icon }) => {
            const active = r === route
            return (
              <button
                key={r}
                onClick={() => {
                  onNavigate(r)
                  onClose()
                }}
                aria-current={active ? 'page' : undefined}
                className={`group flex items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-sm font-medium transition-colors ${
                  active ? 'bg-gradient-to-r from-violet-500/25 to-blue-500/15 text-white ring-1 ring-violet-400/30' : 'text-slate-400 hover:bg-white/5 hover:text-slate-100'
                }`}
              >
                <Icon className={`size-[18px] ${active ? 'text-violet-300' : 'text-slate-500 group-hover:text-slate-300'}`} />
                {label}
              </button>
            )
          })}
        </nav>
        <p className="px-2 text-[11px] leading-relaxed text-slate-600">Recognition can make mistakes. Always check the result against the score.</p>
      </aside>
    </>
  )
}
