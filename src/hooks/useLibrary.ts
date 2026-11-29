import { useCallback, useEffect, useState } from 'react'
import { libraryStore } from '@/services/libraryStore'
import type { LibraryItem } from '@/types/library'
import { useStudio } from './StudioContext'

export function useLibrary() {
  const { libraryVersion } = useStudio()
  const [items, setItems] = useState<LibraryItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [local, setLocal] = useState(0)

  useEffect(() => {
    let live = true
    libraryStore
      .list()
      .then((l) => live && (setItems(l), setError(null)))
      .catch((e) => live && setError(e instanceof Error ? e.message : String(e)))
      .finally(() => live && setLoading(false))
    return () => {
      live = false
    }
  }, [libraryVersion, local])

  const remove = useCallback(async (id: string) => {
    await libraryStore.remove(id)
    setLocal((v) => v + 1)
  }, [])

  return { items, loading, error, remove }
}
