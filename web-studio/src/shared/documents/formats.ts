export const maxFiles = 100
export const maxSize = 5 * 1024 * 1024
export const maxPdfPages = 200

// Connecting a directory grants access only to the original plain-text formats.
export const folderText = /\.(txt|md|markdown)$/i
export const documentTypes = '.md,.markdown,.txt,.csv,.docx,.pdf'
export const fileTypes = documentTypes + ',.json'

export type PdfResult =
  | { text: string }
  | { error: 'noText' | 'invalidPdf' | 'pdfTooLong' | 'tooLarge' }
