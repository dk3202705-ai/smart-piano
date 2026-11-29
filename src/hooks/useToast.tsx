import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'

type Kind = 'info' | 'success' | 'error'
interface Toast {
  id: number
  kind: Kind
  text: string
}
interface ToastApi {
  show(text: string, kind?: Kind): void
}
const Ctx = createContext<ToastApi>({ show: () => undefined })

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const dismiss = useCallback((id: number) => setToasts((t) => t.filter((x) => x.id !== id)), [])
  const show = useCallback(
    (text: string, kind: Kind = 'info') => {
      const id = Date.now() + Math.random()
      setToasts((t) => [...t.slice(-3), { id, kind, text }])
      setTimeout(() => dismiss(id), kind === 'error' ? 9000 : 4000)
    },
    [dismiss],
  )
  const api = useMemo(() => ({ show }), [show])
  return (
    <Ctx.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed right-4 top-4 z-[100] flex w-[min(92vw,380px)] flex-col gap-2" role="status" aria-live="polite">
        {toasts.map((t) => (
          <div
            key={t.id}
            className="toast-in pointer-events-auto flex items-start gap-3 rounded-2xl border border-white/10 bg-[#141b34]/95 p-3.5 text-sm shadow-2xl backdrop-blur"
          >
            {t.kind === 'success' ? (
              <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-emerald-400" />
            ) : t.kind === 'error' ? (
              <AlertTriangle className="mt-0.5 size-4 shrink-0 text-rose-400" />
            ) : (
              <Info className="mt-0.5 size-4 shrink-0 text-sky-400" />
            )}
            <span className="flex-1 text-slate-200">{t.text}</span>
            <button onClick={() => dismiss(t.id)} aria-label="Dismiss" className="text-slate-500 hover:text-slate-200">
              <X className="size-4" />
            </button>
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}

export const useToast = () => useContext(Ctx)
