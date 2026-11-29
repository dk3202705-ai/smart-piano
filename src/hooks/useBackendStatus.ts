import { useCallback, useEffect, useMemo, useState } from 'react'
import { HttpOmrService, type OmrService } from '@/omr/omrService'
import { settingsStore } from '@/services/settingsStore'
import { useStore } from './useStore'
import type { BackendStatus } from '@/types/omr'

export function useOmrService(): OmrService {
  const { apiBase } = useStore(settingsStore)
  return useMemo(() => new HttpOmrService(apiBase), [apiBase])
}

export function useBackendStatus(): { status: BackendStatus | null; loading: boolean; refresh: () => void } {
  const service = useOmrService()
  const [status, setStatus] = useState<BackendStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    const ctrl = new AbortController()
    setLoading(true)
    service
      .getStatus(ctrl.signal)
      .then((s) => {
        setStatus(s)
        setLoading(false)
      })
      .catch(() => undefined)
    return () => ctrl.abort()
  }, [service, tick])
  const refresh = useCallback(() => setTick((t) => t + 1), [])
  return { status, loading, refresh }
}
