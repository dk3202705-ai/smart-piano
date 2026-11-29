import type { BackendStatus, OmrErrorCode, OmrErrorInfo, OmrResult } from '@/types/omr'

/** Anything that can turn a sheet-music file into recognized notes. The UI only depends on this interface. */
export interface OmrService {
  getStatus(signal?: AbortSignal): Promise<BackendStatus>
  recognize(
    file: Blob,
    fileName: string,
    options: { engine: string },
    onProgress: (stage: string, progress: number, engine?: string) => void,
    signal?: AbortSignal,
  ): Promise<OmrResult>
}

export class OmrClientError extends Error {
  readonly info: OmrErrorInfo
  constructor(info: OmrErrorInfo) {
    super(info.message)
    this.name = 'OmrClientError'
    this.info = info
  }
}

const KNOWN: OmrErrorCode[] = [
  'corrupt_file',
  'unsupported_input',
  'unsupported_sheet',
  'recognition_failed',
  'engine_unavailable',
]

interface JobDto {
  jobId: string
  status: 'queued' | 'running' | 'done' | 'failed'
  stage: string
  progress: number
  engine?: string
  error?: { code: string; message: string; details?: string | null }
  result?: OmrResult
}

export class HttpOmrService implements OmrService {
  constructor(private readonly base: string) {}

  private url(path: string): string {
    return `${this.base.replace(/\/$/, '')}${path}`
  }

  private unreachable(e: unknown): OmrClientError {
    return new OmrClientError({
      code: 'backend_unreachable',
      message: 'The recognition backend is not reachable.',
      details:
        'Start it with: cd backend && source .venv/bin/activate && uvicorn app.main:app --port 8000' +
        (e instanceof Error ? ` (${e.message})` : ''),
    })
  }

  async getStatus(signal?: AbortSignal): Promise<BackendStatus> {
    try {
      const res = await fetch(this.url('/health'), { signal })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = (await res.json()) as { version: string; engines: BackendStatus['engines'] }
      return { reachable: true, version: data.version, engines: data.engines }
    } catch (e) {
      if ((e as Error).name === 'AbortError') throw e
      return { reachable: false, engines: [], error: e instanceof Error ? e.message : String(e) }
    }
  }

  async recognize(
    file: Blob,
    fileName: string,
    options: { engine: string },
    onProgress: (stage: string, progress: number, engine?: string) => void,
    signal?: AbortSignal,
  ): Promise<OmrResult> {
    const form = new FormData()
    form.append('file', file, fileName)
    form.append('engine', options.engine)
    onProgress('Uploading file…', 0.02)
    let jobId: string
    try {
      const res = await fetch(this.url('/omr/jobs'), { method: 'POST', body: form, signal })
      if (!res.ok) throw await this.httpError(res)
      jobId = ((await res.json()) as { jobId: string }).jobId
    } catch (e) {
      throw this.wrap(e)
    }

    const started = Date.now()
    for (;;) {
      if (signal?.aborted) {
        void fetch(this.url(`/omr/jobs/${jobId}`), { method: 'DELETE' }).catch(() => undefined)
        throw new OmrClientError({ code: 'cancelled', message: 'Recognition was cancelled.' })
      }
      await new Promise((r) => setTimeout(r, 400))
      let job: JobDto
      try {
        const res = await fetch(this.url(`/omr/jobs/${jobId}`), { signal })
        if (!res.ok) throw await this.httpError(res)
        job = (await res.json()) as JobDto
      } catch (e) {
        throw this.wrap(e)
      }
      if (job.status === 'done' && job.result) return job.result
      if (job.status === 'failed') {
        const code = (KNOWN as string[]).includes(job.error?.code ?? '') ? (job.error!.code as OmrErrorCode) : 'unknown'
        throw new OmrClientError({
          code,
          message: job.error?.message ?? 'Recognition failed.',
          details: job.error?.details,
        })
      }
      onProgress(job.stage, job.progress, job.engine)
      if (Date.now() - started > 15 * 60_000) {
        throw new OmrClientError({ code: 'timeout', message: 'Recognition took too long and was stopped.' })
      }
    }
  }

  private async httpError(res: Response): Promise<OmrClientError> {
    let message = `The server answered with HTTP ${res.status}.`
    let details: string | undefined
    let code: OmrErrorCode = 'unknown'
    try {
      const body = (await res.json()) as { detail?: string | { code?: string; message?: string; details?: string } }
      if (typeof body.detail === 'string') message = body.detail
      else if (body.detail?.message) {
        message = body.detail.message
        details = body.detail.details
        if ((KNOWN as string[]).includes(body.detail.code ?? '')) code = body.detail.code as OmrErrorCode
      }
    } catch {
      /* non-JSON body: e.g. proxy error when the backend is down */
      if (res.status === 502 || res.status === 503 || res.status === 504) return this.unreachable(new Error(`HTTP ${res.status}`))
    }
    return new OmrClientError({ code, message, details })
  }

  private wrap(e: unknown): OmrClientError {
    if (e instanceof OmrClientError) return e
    if ((e as Error)?.name === 'AbortError') return new OmrClientError({ code: 'cancelled', message: 'Recognition was cancelled.' })
    return this.unreachable(e)
  }
}
