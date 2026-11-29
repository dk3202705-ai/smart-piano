import { describe, expect, it } from 'vitest'
import { validateSheetFile, validateMidiFile, FileValidationError, MAX_SHEET_BYTES } from './fileValidation'

const f = (bytes: number[] | string, name: string) =>
  new File([typeof bytes === 'string' ? bytes : new Uint8Array(bytes)], name)

describe('validateSheetFile', () => {
  it('accepts real PDF / PNG / JPEG content', async () => {
    expect(await validateSheetFile(f('%PDF-1.7 ...', 'a.pdf'))).toBe('pdf')
    expect(await validateSheetFile(f([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a], 'a.png'))).toBe('png')
    expect(await validateSheetFile(f([0xff, 0xd8, 0xff, 0xe0, 0, 0], 'a.JPEG'))).toBe('jpeg')
  })
  it('rejects unsupported extensions, empty files and spoofed content', async () => {
    await expect(validateSheetFile(f('hello', 'a.gif'))).rejects.toThrow(FileValidationError)
    await expect(validateSheetFile(f('', 'a.png'))).rejects.toThrow(/empty/)
    await expect(validateSheetFile(f('plain text', 'a.png'))).rejects.toThrow(/mismatch/)
  })
  it('rejects oversized files', async () => {
    const big = { name: 'a.pdf', size: MAX_SHEET_BYTES + 1, slice: () => new Blob(['%PDF']) } as unknown as File
    await expect(validateSheetFile(big)).rejects.toThrow(/limit/)
  })
})

describe('validateMidiFile', () => {
  it('checks extension', () => {
    expect(() => validateMidiFile(f('MThd', 'x.mid'))).not.toThrow()
    expect(() => validateMidiFile(f('MThd', 'x.mp3'))).toThrow(FileValidationError)
  })
})
