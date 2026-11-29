import { useEffect, useState } from 'react'
import { Circle, Keyboard, PenLine, Play, Square } from 'lucide-react'
import { usePlayer } from '@/hooks/PlayerContext'
import { useStudio } from '@/hooks/StudioContext'
import { useStore } from '@/hooks/useStore'
import { useToast } from '@/hooks/useToast'
import { composeSong } from '@/music/composeSong'
import { recordingToSong } from '@/music/recording'

const EXAMPLE_RH = 'E5 E5 F5 G5 | G5 F5 E5 D5 | C5 C5 D5 E5 | E5:1.5 D5:0.5 D5:2'
const EXAMPLE_LH = 'C3:2 G3:2 | C3:2 G3:2 | C3:2 G3:2 | G2:2 G3:2'
const input = 'w-full rounded-xl border border-white/10 bg-navy-800 px-3 py-2 text-sm text-slate-100 placeholder:text-slate-500'

export function ComposePanel() {
  const [tab, setTab] = useState<'record' | 'type'>('record')
  return (
    <section className="panel p-5" aria-label="Create music by hand">
      <h2 className="mb-1 text-sm font-semibold uppercase tracking-wider text-slate-400">Create it yourself</h2>
      <p className="mb-4 text-sm text-slate-400">No usable scan? Play the melody on the piano below, or type it. It is saved to My Music and can be exported as MIDI.</p>
      <div className="mb-4 flex gap-2" role="tablist">
        {([['record', Keyboard, 'Record from piano'], ['type', PenLine, 'Type notes']] as const).map(([id, Icon, label]) => (
          <button
            key={id}
            role="tab"
            aria-selected={tab === id}
            onClick={() => setTab(id)}
            className={`btn ${tab === id ? '!border-violet-400/50 !bg-violet-500/20 text-white' : ''}`}
          >
            <Icon className="size-4" /> {label}
          </button>
        ))}
      </div>
      {tab === 'record' ? <RecordTab /> : <TypeTab />}
    </section>
  )
}

function RecordTab() {
  const { engine } = usePlayer()
  const studio = useStudio()
  const toast = useToast()
  const count = useStore(engine.recordedCount)
  const [on, setOn] = useState(false)
  const [bpm, setBpm] = useState(100)
  const [title, setTitle] = useState('')
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    if (!on) return
    const t0 = Date.now()
    const id = setInterval(() => setElapsed((Date.now() - t0) / 1000), 200)
    return () => clearInterval(id)
  }, [on])
  useEffect(() => () => void engine.stopRecording(), [engine])

  const start = async () => {
    if (await engine.startRecording()) {
      setElapsed(0)
      setOn(true)
    } else toast.show(engine.error ?? 'Audio could not be started.', 'error')
  }
  const stop = async () => {
    const notes = engine.stopRecording()
    setOn(false)
    const song = recordingToSong(notes, bpm, title.trim() || `Recording ${new Date().toLocaleTimeString()}`)
    if (!song) return toast.show('Nothing was recorded: play some notes first.', 'error')
    await studio.addSong(song, false)
  }

  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-slate-400">
          Title (optional)
          <input className={`${input} mt-1`} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="My recording" disabled={on} />
        </label>
        <label className="text-xs text-slate-400">
          Tempo used for the saved notation (BPM)
          <input className={`${input} mt-1`} type="number" min={20} max={300} value={bpm} onChange={(e) => setBpm(Number(e.target.value))} disabled={on} />
        </label>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        {on ? (
          <button className="btn !border-rose-400/50 !bg-rose-500/20" onClick={() => void stop()}>
            <Square className="size-4" /> Stop and save
          </button>
        ) : (
          <button className="btn btn-primary" onClick={() => void start()}>
            <Circle className="size-4 fill-current" /> Start recording
          </button>
        )}
        <span className="text-sm text-slate-300" aria-live="polite">
          {on ? `Recording… ${elapsed.toFixed(0)} s · ${count} notes` : 'Then play on the keyboard below, or with the A–L / W–P computer keys.'}
        </span>
      </div>
    </div>
  )
}

function TypeTab() {
  const studio = useStudio()
  const [title, setTitle] = useState('')
  const [bpm, setBpm] = useState(100)
  const [rh, setRh] = useState('')
  const [lh, setLh] = useState('')
  const [errors, setErrors] = useState<string[]>([])

  const go = async () => {
    const { song, errors } = composeSong({ title, bpm, rightHand: rh, leftHand: lh })
    setErrors(errors)
    if (song) await studio.addSong(song, true)
  }

  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-xs text-slate-400">
          Title
          <input className={`${input} mt-1`} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="My melody" />
        </label>
        <label className="text-xs text-slate-400">
          Tempo (BPM)
          <input className={`${input} mt-1`} type="number" min={20} max={300} value={bpm} onChange={(e) => setBpm(Number(e.target.value))} />
        </label>
      </div>
      <label className="block text-xs text-slate-400">
        Right hand
        <textarea className={`${input} mt-1 font-mono`} rows={2} value={rh} onChange={(e) => setRh(e.target.value)} placeholder={EXAMPLE_RH} spellCheck={false} />
      </label>
      <label className="block text-xs text-slate-400">
        Left hand (optional)
        <textarea className={`${input} mt-1 font-mono`} rows={2} value={lh} onChange={(e) => setLh(e.target.value)} placeholder={EXAMPLE_LH} spellCheck={false} />
      </label>
      <p className="text-xs text-slate-500">
        <code>C4</code> middle C · <code>F#3</code> sharp · <code>Bb4</code> flat · <code>:2</code> = 2 beats (<code>:0.5</code>, <code>:1/2</code>) · <code>r:1</code> rest · <code>[C4,E4,G4]:2</code> chord · <code>|</code> bar line
      </p>
      {errors.length > 0 && (
        <ul role="alert" className="list-disc space-y-1 rounded-xl border border-rose-400/30 bg-rose-500/10 py-2 pl-7 pr-3 text-xs text-rose-100">
          {errors.map((e, i) => (
            <li key={i}>{e}</li>
          ))}
        </ul>
      )}
      <div className="flex gap-2">
        <button className="btn btn-primary" onClick={() => void go()}>
          <Play className="size-4" /> Play and save
        </button>
        <button className="btn" onClick={() => { setRh(EXAMPLE_RH); setLh(EXAMPLE_LH); setTitle('Ode to Joy (typed)') }}>
          Fill example
        </button>
      </div>
    </div>
  )
}
