export const MAX_SHEET_BYTES = 25 * 1024 * 1024
export const MAX_MIDI_BYTES = 5 * 1024 * 1024
export const SHEET_ACCEPT = '.pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png'

export type SheetKind = 'pdf' | 'png' | 'jpeg'

export class FileValidationError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'FileValidationError'
  }
}

function startsWith(b: Uint8Array, sig: number[]): boolean {
  return sig.every((v, i) => b[i] === v)
}

/** Validates extension, size and magic bytes; returns the real kind of the file. */
export async function validateSheetFile(file: File): Promise<SheetKind> {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!['pdf', 'jpg', 'jpeg', 'png'].includes(ext)) {
    throw new FileValidationError(`"${file.name}" is not supported. Please upload a PDF, JPG, JPEG or PNG file.`)
  }
  if (file.size === 0) throw new FileValidationError('The file is empty.')
  if (file.size > MAX_SHEET_BYTES) {
    throw new FileValidationError(
      `The file is ${(file.size / 1048576).toFixed(1)} MB; the limit is ${MAX_SHEET_BYTES / 1048576} MB.`,
    )
  }
  const head = new Uint8Array(await file.slice(0, 8).arrayBuffer())
  let kind: SheetKind
  if (startsWith(head, [0x25, 0x50, 0x44, 0x46])) kind = 'pdf'
  else if (startsWith(head, [0x89, 0x50, 0x4e, 0x47])) kind = 'png'
  else if (startsWith(head, [0xff, 0xd8, 0xff])) kind = 'jpeg'
  else throw new FileValidationError(`"${file.name}" does not look like a real PDF, PNG or JPEG file (content/extension mismatch).`)
  return kind
}

export function validateMidiFile(file: File): void {
  const ext = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!['mid', 'midi'].includes(ext)) throw new FileValidationError(`"${file.name}" is not a MIDI file (.mid / .midi).`)
  if (file.size === 0) throw new FileValidationError('The MIDI file is empty.')
  if (file.size > MAX_MIDI_BYTES) throw new FileValidationError('The MIDI file is larger than 5 MB.')
}
