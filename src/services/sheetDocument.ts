import * as pdfjs from 'pdfjs-dist'
import workerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url'
import type { SheetKind } from './fileValidation'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

export class SheetLoadError extends Error {
  constructor(message: string, readonly cause?: unknown) {
    super(message)
    this.name = 'SheetLoadError'
  }
}

export interface SheetDocument {
  kind: SheetKind
  name: string
  pageCount: number
  /** Aspect ratio (height / width) of each page at scale 1. */
  aspects: number[]
  /** Renders a page to the canvas at the requested CSS width. Resolves when finished. */
  renderPage(page: number, canvas: HTMLCanvasElement, cssWidth: number, signal?: { cancelled: boolean }): Promise<void>
  dispose(): void
}

async function openImage(blob: Blob, kind: SheetKind, name: string): Promise<SheetDocument> {
  const url = URL.createObjectURL(blob)
  const img = new Image()
  img.decoding = 'async'
  try {
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve()
      img.onerror = () => reject(new Error('decode failed'))
      img.src = url
    })
  } catch (e) {
    URL.revokeObjectURL(url)
    throw new SheetLoadError('The image could not be decoded. The file may be corrupted.', e)
  }
  const aspect = img.naturalHeight / img.naturalWidth
  return {
    kind,
    name,
    pageCount: 1,
    aspects: [aspect],
    async renderPage(_page, canvas, cssWidth) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const w = Math.round(cssWidth * dpr)
      canvas.width = w
      canvas.height = Math.round(w * aspect)
      canvas.style.width = `${cssWidth}px`
      canvas.style.height = `${cssWidth * aspect}px`
      const ctx = canvas.getContext('2d')!
      ctx.imageSmoothingQuality = 'high'
      ctx.fillStyle = '#fff'
      ctx.fillRect(0, 0, canvas.width, canvas.height)
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    },
    dispose() {
      URL.revokeObjectURL(url)
    },
  }
}

async function openPdf(blob: Blob, name: string): Promise<SheetDocument> {
  let pdf: pdfjs.PDFDocumentProxy
  const loading = pdfjs.getDocument({ data: new Uint8Array(await blob.arrayBuffer()) })
  try {
    pdf = await loading.promise
  } catch (e) {
    const err = e as { name?: string; message?: string }
    if (err?.name === 'PasswordException') throw new SheetLoadError('This PDF is password protected.', e)
    throw new SheetLoadError('The PDF file is corrupted or could not be read.', e)
  }
  const aspects: number[] = []
  for (let i = 1; i <= pdf.numPages; i++) {
    const p = await pdf.getPage(i)
    const vp = p.getViewport({ scale: 1 })
    aspects.push(vp.height / vp.width)
  }
  const tasks = new WeakMap<HTMLCanvasElement, { cancel: () => void }>()
  return {
    kind: 'pdf',
    name,
    pageCount: pdf.numPages,
    aspects,
    async renderPage(pageNo, canvas, cssWidth, signal) {
      tasks.get(canvas)?.cancel()
      const page = await pdf.getPage(pageNo)
      if (signal?.cancelled) return
      const base = page.getViewport({ scale: 1 })
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      const scale = (cssWidth / base.width) * dpr
      const vp = page.getViewport({ scale })
      // Render offscreen first so a cancelled/superseded render never leaves a half-drawn canvas.
      const off = document.createElement('canvas')
      off.width = Math.floor(vp.width)
      off.height = Math.floor(vp.height)
      const task = page.render({ canvas: off, canvasContext: off.getContext('2d')!, viewport: vp, background: '#ffffff' })
      tasks.set(canvas, task)
      try {
        await task.promise
      } catch (e) {
        if ((e as { name?: string }).name === 'RenderingCancelledException') return
        throw e
      }
      if (signal?.cancelled) return
      canvas.width = off.width
      canvas.height = off.height
      canvas.style.width = `${cssWidth}px`
      canvas.style.height = `${(cssWidth * base.height) / base.width}px`
      canvas.getContext('2d')!.drawImage(off, 0, 0)
    },
    dispose() {
      void loading.destroy()
    },
  }
}

export function openSheet(blob: Blob, kind: SheetKind, name: string): Promise<SheetDocument> {
  return kind === 'pdf' ? openPdf(blob, name) : openImage(blob, kind, name)
}
