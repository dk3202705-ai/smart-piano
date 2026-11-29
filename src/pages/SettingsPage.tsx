import { type ReactNode } from 'react'
import { RefreshCw } from 'lucide-react'
import { useSyncExternalStore } from 'react'
import { settingsStore, updateSettings, DEFAULT_SETTINGS } from '@/services/settingsStore'
import { useStore } from '@/hooks/useStore'
import { useBackendStatus } from '@/hooks/useBackendStatus'
import { usePlayer } from '@/hooks/PlayerContext'
import { Slider } from '@/components/ui/Slider'
import { Badge } from '@/components/ui/Badge'
import { SPEEDS } from '@/components/player/TransportBar'

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel p-5">
      <h2 className="mb-4 text-sm font-semibold uppercase tracking-wider text-slate-400">{title}</h2>
      <div className="space-y-4">{children}</div>
    </section>
  )
}

function Row({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
      <div className="min-w-0">
        <p className="text-sm font-medium text-slate-100">{label}</p>
        {hint && <p className="text-xs text-slate-500">{hint}</p>}
      </div>
      <div className="w-full sm:w-64">{children}</div>
    </div>
  )
}

function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button
      role="switch"
      aria-checked={checked}
      aria-label={label}
      onClick={() => onChange(!checked)}
      className={`relative h-6 w-11 rounded-full transition-colors ${checked ? 'bg-violet-500' : 'bg-white/15'}`}
    >
      <span className={`absolute left-0.5 top-0.5 size-5 rounded-full bg-white transition-transform ${checked ? 'translate-x-5' : ''}`} />
    </button>
  )
}

const selectCls = 'w-full rounded-xl border border-white/10 bg-navy-800 px-3 py-2 text-sm text-slate-100'

export function SettingsPage() {
  const s = useStore(settingsStore)
  const { status, loading, refresh } = useBackendStatus()
  const { engine } = usePlayer()
  const mode = useSyncExternalStore(engine.piano.onChange.bind(engine.piano), () => engine.piano.mode)

  return (
    <div className="fade-up mx-auto flex w-full max-w-3xl flex-col gap-5">
      <Section title="Playback">
        <Row label="Default speed">
          <select className={selectCls} value={s.defaultSpeed} onChange={(e) => updateSettings({ defaultSpeed: Number(e.target.value) })}>
            {SPEEDS.map((v) => (
              <option key={v} value={v}>
                {v}×
              </option>
            ))}
          </select>
        </Row>
        <Row label="Master volume">
          <Slider label="Master volume" value={s.volume} min={0} max={1} onChange={(v) => updateSettings({ volume: v })} />
        </Row>
        <Row label="Metronome volume">
          <Slider label="Metronome volume" value={s.metronomeVolume} min={0} max={1} onChange={(v) => updateSettings({ metronomeVolume: v })} />
        </Row>
      </Section>

      <Section title="Piano sound">
        <Row label="Sound source" hint="Salamander Grand Piano samples are streamed on first use; the synth works offline.">
          <select className={selectCls} value={s.pianoSource} onChange={(e) => updateSettings({ pianoSource: e.target.value as typeof s.pianoSource })}>
            <option value="auto">Automatic (samples, synth fallback)</option>
            <option value="synth">Always synthesizer</option>
          </select>
        </Row>
        <p className="text-sm text-slate-400">
          Current voice:{' '}
          <Badge tone={mode === 'samples' ? 'good' : mode === 'error' ? 'warn' : 'neutral'}>
            {mode === 'samples' ? 'Grand piano samples' : mode === 'loading' ? 'Loading samples…' : mode === 'error' ? 'Synth (samples failed to load)' : 'Synthesizer'}
          </Badge>
          {mode === 'error' && engine.piano.loadError && <span className="ml-2 text-xs text-amber-200">{engine.piano.loadError}</span>}
        </p>
        <p className="text-xs text-slate-500">
          Offline use: run <code className="rounded bg-black/30 px-1">./scripts/download-piano-samples.sh</code> once to cache the samples in <code className="rounded bg-black/30 px-1">public/samples/salamander</code>.
        </p>
      </Section>

      <Section title="Keyboard">
        <Row label="Play with computer keyboard" hint="Keys A–L (white) and W–P (black).">
          <Toggle checked={s.computerKeyboard} onChange={(v) => updateSettings({ computerKeyboard: v })} label="Computer keyboard input" />
        </Row>
        <Row label="Base octave" hint="Octave of the A key (C).">
          <select className={selectCls} value={s.baseOctave} onChange={(e) => updateSettings({ baseOctave: Number(e.target.value) })}>
            {[2, 3, 4, 5].map((o) => (
              <option key={o} value={o}>
                C{o}
              </option>
            ))}
          </select>
        </Row>
        <Row label="Show note names">
          <Toggle checked={s.showNoteLabels} onChange={(v) => updateSettings({ showNoteLabels: v })} label="Show note names" />
        </Row>
        <Row label="Show computer-key hints">
          <Toggle checked={s.showKeyboardHints} onChange={(v) => updateSettings({ showKeyboardHints: v })} label="Show key hints" />
        </Row>
      </Section>

      <Section title="Recognition">
        <Row label="Preferred engine">
          <select className={selectCls} value={s.engine} onChange={(e) => updateSettings({ engine: e.target.value })}>
            <option value="auto">Automatic (best available)</option>
            {(status?.engines ?? []).map((e) => (
              <option key={e.id} value={e.id}>
                {e.name}
              </option>
            ))}
          </select>
        </Row>
        <Row label="Backend API address" hint="Default /api is proxied to http://127.0.0.1:8000 by Vite.">
          <input
            className={selectCls}
            value={s.apiBase}
            spellCheck={false}
            onChange={(e) => updateSettings({ apiBase: e.target.value || DEFAULT_SETTINGS.apiBase })}
          />
        </Row>
        <div className="flex items-center justify-between">
          <p className="text-sm font-medium text-slate-100">Installed engines</p>
          <button className="btn !px-3 !py-1.5 text-xs" onClick={refresh}>
            <RefreshCw className={`size-3.5 ${loading ? 'animate-spin' : ''}`} /> Check again
          </button>
        </div>
        {status && !status.reachable && (
          <p className="rounded-xl border border-rose-400/25 bg-rose-500/10 p-3 text-sm text-rose-100">
            Backend not reachable ({status.error}). Start it with <code>uvicorn app.main:app --port 8000</code> in <code>backend/</code>.
          </p>
        )}
        <ul className="space-y-2">
          {status?.engines.map((e) => (
            <li key={e.id} className="rounded-xl border border-white/[0.06] bg-white/[0.03] p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-semibold text-slate-100">
                  {e.name} {e.version && <span className="text-xs font-normal text-slate-500">v{e.version}</span>}
                </span>
                <Badge tone={e.available ? 'good' : 'warn'}>{e.available ? 'Available' : 'Unavailable'}</Badge>
              </div>
              <p className="mt-1 text-xs text-slate-400">{e.description}</p>
              {!e.available && e.reason && <p className="mt-1 text-xs text-amber-200">{e.reason}</p>}
              {!e.available && e.hint && <p className="mt-1 text-xs text-slate-300">{e.hint}</p>}
            </li>
          ))}
        </ul>
      </Section>
    </div>
  )
}
