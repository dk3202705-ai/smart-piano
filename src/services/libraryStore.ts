import type { LibraryItem } from '@/types/library'

const DB = 'smart-piano'
const STORE = 'items'

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') return reject(new Error('IndexedDB is not available in this browser.'))
    const req = indexedDB.open(DB, 1)
    req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: 'id' })
    req.onsuccess = () => resolve(req.result)
    req.onerror = () => reject(req.error ?? new Error('Could not open the local library.'))
  })
}

function run<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  return open().then(
    (db) =>
      new Promise<T>((resolve, reject) => {
        const tx = db.transaction(STORE, mode)
        const req = fn(tx.objectStore(STORE))
        tx.oncomplete = () => {
          db.close()
          resolve(req.result)
        }
        tx.onerror = tx.onabort = () => {
          db.close()
          reject(tx.error ?? new Error('Library storage error.'))
        }
      }),
  )
}

export const libraryStore = {
  async list(): Promise<LibraryItem[]> {
    const items = await run<LibraryItem[]>('readonly', (s) => s.getAll())
    return items.sort((a, b) => b.createdAt - a.createdAt)
  },
  async get(id: string): Promise<LibraryItem | undefined> {
    return run<LibraryItem | undefined>('readonly', (s) => s.get(id))
  },
  async put(item: LibraryItem): Promise<void> {
    await run('readwrite', (s) => s.put(item))
  },
  async remove(id: string): Promise<void> {
    await run('readwrite', (s) => s.delete(id))
  },
}

export function newId(): string {
  return crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`
}
