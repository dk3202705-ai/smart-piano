import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { validateSheetFile, validateMidiFile, FileValidationError } from '@/services/fileValidation'
import { openSheet, SheetLoadError, type SheetDocument } from '@/services/sheetDocument'
import { libraryStore, newId } from '@/services/libraryStore'
import { recognitionToSong } from '@/omr/recognitionToSong'
import { OmrClientError } from '@/omr/omrService'
import { parseMidi, MidiParseError } from '@/midi/midiParser'
import { settingsStore } from '@/services/settingsStore'
import type { LibraryItem } from '@/types/library'
import type { RecognitionState } from '@/types/omr'
import type { Song } from '@/types/music'
import { useOmrService } from './useBackendStatus'
import { usePlayer } from './PlayerContext'
import { useToast } from './useToast'

export interface SheetState {
  file: Blob
  name: string
  doc: SheetDocument
}

interface StudioApi {
  sheet: SheetState | null
  recognition: RecognitionState
  loadError: string | null
  busy: boolean
  /** Accepts a dropped/browsed file: sheet music (PDF/PNG/JPEG) or MIDI. */
  addFile(file: File): Promise<'sheet' | 'midi' | 'error'>
  removeSheet(): void
  recognize(): Promise<void>
  cancelRecognition(): void
  importMidi(file: File): Promise<boolean>
  /** Loads a created song (recording / typed notes), saves it to My Music and optionally plays it. */
  addSong(song: Song, play?: boolean): Promise<void>
  loadSongDirect(song: Song, source: LibraryItem['source']): Promise<void>
  openLibraryItem(item: LibraryItem): Promise<void>
  libraryVersion: number
}

const IDLE: RecognitionState = { phase: 'idle', stage: '', progress: 0 }
const Ctx = createContext<StudioApi | null>(null)

export function StudioProvider({ children }: { children: ReactNode }) {
  const player = usePlayer()
  const toast = useToast()
  const service = useOmrService()
  const [sheet, setSheet] = useState<SheetState | null>(null)
  const [recognition, setRecognition] = useState<RecognitionState>(IDLE)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [libraryVersion, setLibraryVersion] = useState(0)
  const abort = useRef<AbortController | null>(null)
  const sheetRef = useRef<SheetState | null>(null)
  sheetRef.current = sheet

  useEffect(() => () => sheetRef.current?.doc.dispose(), [])

  const save = useCallback(
    async (item: LibraryItem) => {
      try {
        await libraryStore.put(item)
        setLibraryVersion((v) => v + 1)
        return true
      } catch (e) {
        toast.show(`Could not save to My Music: ${e instanceof Error ? e.message : String(e)}`, 'error')
        return false
      }
    },
    [toast],
  )

  const replaceSheet = useCallback((next: SheetState | null) => {
    setSheet((prev) => {
      prev?.doc.dispose()
      return next
    })
  }, [])

  const removeSheet = useCallback(() => {
    abort.current?.abort()
    replaceSheet(null)
    setRecognition(IDLE)
    setLoadError(null)
    player.loadSong(null)
  }, [player, replaceSheet])

  const importMidi = useCallback(
    async (file: File): Promise<boolean> => {
      try {
        validateMidiFile(file)
        const song = parseMidi(await file.arrayBuffer(), file.name.replace(/\.midi?$/i, ''))
        player.loadSong(song)
        await save({
          id: newId(),
          title: song.title,
          source: 'midi',
          createdAt: Date.now(),
          durationSec: song.durationSec,
          noteCount: song.notes.length,
          song,
        })
        toast.show(`Imported "${song.title}" (${song.notes.length} notes)`, 'success')
        return true
      } catch (e) {
        const msg = e instanceof FileValidationError || e instanceof MidiParseError ? e.message : `Could not import MIDI: ${String(e)}`
        toast.show(msg, 'error')
        return false
      }
    },
    [player, save, toast],
  )

  const addSong = useCallback(
    async (song: Song, play = true) => {
      replaceSheet(null)
      setRecognition(IDLE)
      player.loadSong(song)
      await save({
        id: newId(),
        title: song.title,
        source: 'midi',
        createdAt: Date.now(),
        durationSec: song.durationSec,
        noteCount: song.notes.length,
        song,
      })
      toast.show(`Saved "${song.title}" to My Music (${song.notes.length} notes)`, 'success')
      if (play) player.play()
    },
    [player, replaceSheet, save, toast],
  )

  const addFile = useCallback(
    async (file: File): Promise<'sheet' | 'midi' | 'error'> => {
      if (/\.midi?$/i.test(file.name)) return (await importMidi(file)) ? 'midi' : 'error'
      setLoadError(null)
      try {
        const kind = await validateSheetFile(file)
        const doc = await openSheet(file, kind, file.name)
        abort.current?.abort()
        replaceSheet({ file, name: file.name, doc })
        setRecognition(IDLE)
        player.loadSong(null)
        return 'sheet'
      } catch (e) {
        const msg = e instanceof FileValidationError || e instanceof SheetLoadError ? e.message : `Could not open the file: ${String(e)}`
        setLoadError(msg)
        toast.show(msg, 'error')
        return 'error'
      }
    },
    [importMidi, player, replaceSheet, toast],
  )

  const recognize = useCallback(async () => {
    const current = sheetRef.current
    if (!current) return
    abort.current?.abort()
    const ctrl = new AbortController()
    abort.current = ctrl
    player.loadSong(null)
    setRecognition({ phase: 'uploading', stage: 'Uploading file…', progress: 0.02 })
    try {
      const result = await service.recognize(
        current.file,
        current.name,
        { engine: settingsStore.get().engine },
        (stage, progress, engine) => setRecognition({ phase: 'running', stage, progress, engine }),
        ctrl.signal,
      )
      if (result.notes.length === 0) {
        throw new OmrClientError({ code: 'recognition_failed', message: 'The recognizer did not find any notes in this sheet music.' })
      }
      const title = current.name.replace(/\.[^.]+$/, '')
      const song = recognitionToSong(result, title)
      player.loadSong(song)
      setRecognition({ phase: 'done', stage: 'Recognition complete', progress: 1, engine: result.engine, result })
      await save({
        id: newId(),
        title,
        source: 'omr',
        createdAt: Date.now(),
        durationSec: song.durationSec,
        noteCount: song.notes.length,
        song,
        sheet: { blob: current.file, name: current.name, type: current.file.type },
        recognition: { engine: result.engine, engineName: result.engineName, warnings: result.warnings, pageCount: result.pageCount },
      })
    } catch (e) {
      if (e instanceof OmrClientError) {
        if (e.info.code === 'cancelled') setRecognition(IDLE)
        else setRecognition({ phase: 'failed', stage: '', progress: 0, error: e.info })
      } else {
        setRecognition({ phase: 'failed', stage: '', progress: 0, error: { code: 'unknown', message: e instanceof Error ? e.message : String(e) } })
      }
    }
  }, [player, save, service])

  const cancelRecognition = useCallback(() => abort.current?.abort(), [])

  const loadSongDirect = useCallback(
    async (song: Song, source: LibraryItem['source']) => {
      removeSheet()
      player.loadSong(song)
      if (source === 'demo') return
    },
    [player, removeSheet],
  )

  const openLibraryItem = useCallback(
    async (item: LibraryItem) => {
      abort.current?.abort()
      setLoadError(null)
      player.loadSong(item.song)
      if (item.sheet) {
        try {
          const kind = item.sheet.type === 'application/pdf' ? 'pdf' : item.sheet.type === 'image/png' ? 'png' : 'jpeg'
          const doc = await openSheet(item.sheet.blob, kind, item.sheet.name)
          replaceSheet({ file: item.sheet.blob, name: item.sheet.name, doc })
        } catch (e) {
          replaceSheet(null)
          toast.show(`The saved sheet music could not be reopened: ${e instanceof Error ? e.message : String(e)}`, 'error')
        }
        setRecognition({
          phase: 'done',
          stage: 'Restored from My Music',
          progress: 1,
          engine: item.recognition?.engine,
          result: item.recognition
            ? ({
                ...item.recognition,
                supportsHighlight: item.song.supportsHighlight,
                tempos: [],
                tempoSource: 'saved',
                timeSignatures: [],
                timeSignatureSource: 'saved',
                notes: [],
                measures: [],
                stats: {},
              } as RecognitionState['result'])
            : undefined,
        })
      } else {
        replaceSheet(null)
        setRecognition(IDLE)
      }
    },
    [player, replaceSheet, toast],
  )

  const busy = recognition.phase === 'uploading' || recognition.phase === 'running'
  const api = useMemo<StudioApi>(
    () => ({ sheet, recognition, loadError, busy, addFile, removeSheet, recognize, cancelRecognition, importMidi, addSong, loadSongDirect, openLibraryItem, libraryVersion }),
    [sheet, recognition, loadError, busy, addFile, removeSheet, recognize, cancelRecognition, importMidi, addSong, loadSongDirect, openLibraryItem, libraryVersion],
  )
  return <Ctx.Provider value={api}>{children}</Ctx.Provider>
}

export function useStudio(): StudioApi {
  const v = useContext(Ctx)
  if (!v) throw new Error('useStudio must be used inside StudioProvider')
  return v
}
