import type { TempoChange } from '@/types/music'

/** Converts between ticks and seconds for a piecewise-constant tempo map. */
export class TempoMap {
  private readonly segs: { tick: number; sec: number; secPerTick: number }[] = []

  constructor(
    readonly ppq: number,
    tempos: TempoChange[],
  ) {
    const sorted = [...tempos].sort((a, b) => a.tick - b.tick)
    if (sorted.length === 0 || sorted[0].tick > 0) sorted.unshift({ tick: 0, bpm: 120 })
    let sec = 0
    let prev: TempoChange | null = null
    for (const t of sorted) {
      if (prev) sec += (t.tick - prev.tick) * (60 / (prev.bpm * ppq))
      if (prev && prev.tick === t.tick) this.segs.pop()
      this.segs.push({ tick: t.tick, sec, secPerTick: 60 / (Math.max(1, t.bpm) * ppq) })
      prev = t
    }
  }

  ticksToSeconds(tick: number): number {
    let i = this.segs.length - 1
    while (i > 0 && this.segs[i].tick > tick) i--
    const s = this.segs[i]
    return s.sec + (tick - s.tick) * s.secPerTick
  }

  secondsToTicks(sec: number): number {
    let i = this.segs.length - 1
    while (i > 0 && this.segs[i].sec > sec) i--
    const s = this.segs[i]
    return s.tick + (sec - s.sec) / s.secPerTick
  }
}
