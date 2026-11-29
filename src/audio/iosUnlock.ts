/**
 * iOS Safari mutes Web Audio when the hardware silent switch is on, and only starts an
 * AudioContext from a user gesture. Playing a silent <audio> element switches the page's
 * audio session to "playback", which fixes the mute-switch problem.
 */
const SILENT_WAV =
  'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQQAAAAAAAAA'

let unlocked = false

export function unlockIOSAudio(): void {
  if (unlocked || typeof document === 'undefined') return
  unlocked = true
  try {
    const nav = navigator as Navigator & { audioSession?: { type: string } }
    if (nav.audioSession) nav.audioSession.type = 'playback'
  } catch {
    /* not supported */
  }
  try {
    const el = document.createElement('audio')
    el.src = SILENT_WAV
    el.loop = true
    el.preload = 'auto'
    el.setAttribute('playsinline', '')
    el.volume = 0.01
    void el.play().catch(() => undefined)
  } catch {
    /* ignore */
  }
}
