import i18n from '../../i18n'
import { wordText } from './docx'
import { folderText, maxPdfPages, maxSize } from './formats'
import { readPdf } from './pdf'

const decoder = new TextDecoder('utf-8', { fatal: true })
const invalidText = 'documents.invalidText'

export class InputError extends Error {}

export function inputMessage(error: unknown) {
  return error instanceof InputError
    ? error.message
    : i18n.t('documents.readError')
}

export async function readText(file: File) {
  const bytes = await file.arrayBuffer()
  try {
    return decoder.decode(bytes)
  } catch {
    throw new InputError(i18n.t(invalidText))
  }
}

export async function readDocument(file: File, signal?: AbortSignal) {
  if (file.size > maxSize) throw new InputError(i18n.t('documents.tooLarge'))
  if (folderText.test(file.name) || /\.csv$/i.test(file.name))
    return readText(file)
  if (/\.docx$/i.test(file.name)) {
    const bytes = new Uint8Array(await file.arrayBuffer())
    signal?.throwIfAborted()
    try {
      const text = wordText(bytes)
      if (text) return text
    } catch {
      throw new InputError(
        i18n.t('documents.invalidWord', { title: file.name }),
      )
    }
    throw new InputError(i18n.t('documents.noText', { title: file.name }))
  }
  if (/\.pdf$/i.test(file.name)) {
    const result = await readPdf(
      new Uint8Array(await file.arrayBuffer()),
      signal,
    )
    if ('error' in result) {
      throw new InputError(
        i18n.t('documents.' + result.error, {
          title: file.name,
          limit: maxPdfPages,
        }),
      )
    }
    return result.text
  }
  throw new InputError(i18n.t('documents.unsupported', { title: file.name }))
}
