import type { ReactNode } from 'react'

const TONES = {
  neutral: 'border-white/10 bg-white/5 text-slate-300',
  good: 'border-emerald-400/30 bg-emerald-500/10 text-emerald-300',
  warn: 'border-amber-400/30 bg-amber-500/10 text-amber-200',
  bad: 'border-rose-400/30 bg-rose-500/10 text-rose-300',
  accent: 'border-violet-400/30 bg-violet-500/15 text-violet-200',
}

export function Badge({ tone = 'neutral', children }: { tone?: keyof typeof TONES; children: ReactNode }) {
  return <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONES[tone]}`}>{children}</span>
}
