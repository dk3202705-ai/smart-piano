import { Download, Metronome, Pause, Play, RotateCcw, Square, Volume2, VolumeX } from 'lucide-react'
import { usePlayer, usePlaybackTime } from '@/hooks/PlayerContext'
import { useStore } from '@/hooks/useStore'
import { settingsStore, updateSettings } from '@/services/settingsStore'
import { songToMidi, safeFileName } from '@/midi/midiExport'
import { formatTime } from '@/utils/notes'
import { Slider } from '@/components/ui/Slider'
import { useToast } from '@/hooks/useToast'

export const SPEEDS = [0.5, 0.75, 1, 1.25, 1.5, 2]

export function TransportBar() {
  const p = usePlayer()
  const time = usePlaybackTime()
  const settings = useStore(settingsStore)
  const toast = useToast()
  const duration = p.song?.durationSec ?? 0
  const has = !!p.song && duration > 0
  const playing = p.state === 'playing'

  const exportMidi = () => {
    if (!p.song) return
    try {
      const bytes = songToMidi(p.song)
      const url = URL.createObjectURL(new Blob([bytes as BlobPart], { type: 'audio/midi' }))
      const a = document.createElement('a')
      a.href = url
      a.download = `${safeFileName(p.song.title)}.mid`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 2000)
    } catch (e) {
      toast.show(`MIDI export failed: ${e instanceof Error ? e.message : String(e)}`, 'error')
    }
  }

  return (
    <section className="panel p-3 sm:p-4" aria-label="Playback controls">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div className="flex items-center gap-2">
          <button className="btn btn-primary size-11 !rounded-full !p-0" disabled={!has} onClick={p.toggle} aria-label={playing ? 'Pause' : 'Play'}>
            {playing ? <Pause className="size-5" /> : <Play className="size-5 translate-x-px" />}
          </button>
          <button className="btn btn-icon" disabled={!has || p.state === 'idle'} onClick={p.stop} aria-label="Stop" title="Stop">
            <Square className="size-4" />
          </button>
          <button className="btn btn-icon" disabled={!has} onClick={p.restart} aria-label="Restart" title="Restart from the beginning">
            <RotateCcw className="size-4" />
          </button>
        </div>

        <div className="order-last flex min-w-[220px] flex-1 basis-full items-center gap-3 sm:order-none sm:basis-0">
          <span className="w-10 text-right text-xs tabular-nums text-slate-300" aria-label="Current time">
            {formatTime(time)}
          </span>
          <Slider label="Playback position" value={time} min={0} max={Math.max(duration, 0.001)} step={0.01} onChange={p.seek} disabled={!has} className="flex-1" />
          <span className="w-10 text-xs tabular-nums text-slate-400" aria-label="Total duration">
            {formatTime(duration)}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <label className="sr-only" htmlFor="speed">Playback speed</label>
          <select
            id="speed"
            value={p.speed}
            onChange={(e) => p.setSpeed(Number(e.target.value))}
            className="rounded-xl border border-white/10 bg-navy-800 px-2.5 py-2 text-sm font-semibold text-slate-100"
            title="Playback speed"
          >
            {SPEEDS.map((s) => (
              <option key={s} value={s}>
                {s}×
              </option>
            ))}
          </select>

          <button
            className={`btn btn-icon ${p.metronome ? '!border-violet-400/60 !bg-violet-500/25 text-violet-200' : ''}`}
            onClick={() => p.setMetronome(!p.metronome)}
            aria-pressed={p.metronome}
            aria-label="Metronome"
            title="Metronome"
          >
            <Metronome className="size-4" />
          </button>

          <div className="flex w-28 items-center gap-1.5 sm:w-32">
            <button
              className="text-slate-400 hover:text-slate-100"
              onClick={() => updateSettings({ volume: settings.volume > 0 ? 0 : 0.8 })}
              aria-label={settings.volume > 0 ? 'Mute' : 'Unmute'}
            >
              {settings.volume > 0 ? <Volume2 className="size-4" /> : <VolumeX className="size-4" />}
            </button>
            <Slider label="Volume" value={settings.volume} min={0} max={1} onChange={p.setVolume} className="flex-1" />
          </div>

          <button className="btn btn-icon" disabled={!has} onClick={exportMidi} aria-label="Export MIDI" title="Export as MIDI file">
            <Download className="size-4" />
          </button>
        </div>
      </div>
      {p.song && (
        <p className="mt-2 hidden truncate text-xs text-slate-400 [@media(min-height:560px)]:block">
          Now loaded: <span className="font-semibold text-slate-200">{p.song.title}</span> · {p.song.notes.length} notes ·{' '}
          {Math.round(p.song.tempos[0]?.bpm ?? 120)} BPM · {p.song.timeSignatures[0]?.numerator}/{p.song.timeSignatures[0]?.denominator}
        </p>
      )}
    </section>
  )
}
