import { getDocument } from 'unpdf/pdfjs'
import { maxPdfPages, maxSize } from './formats'
import type { PdfResult } from './formats'

async function extract(data: Uint8Array): Promise<PdfResult> {
  const task = getDocument({
    data,
    verbosity: 0,
    useWorkerFetch: false,
    disableFontFace: true,
    useWasm: false,
    stopAtErrors: true,
  })
  try {
    const document = await task.promise
    if (document.numPages > maxPdfPages) return { error: 'pdfTooLong' }
    const pages: string[] = []
    let size = 0
    for (let i = 1; i <= document.numPages; i++) {
      const page = await document.getPage(i)
      const { items } = await page.getTextContent()
      const parts: string[] = []
      for (const item of items) {
        if (!('str' in item)) continue
        size += item.str.length + Number(item.hasEOL)
        if (size > maxSize) return { error: 'tooLarge' }
        parts.push(item.str)
        if (item.hasEOL) parts.push('\n')
      }
      const text = parts.join('').trim()
      if (text) pages.push(text)
      page.cleanup()
    }
    return pages.length ? { text: pages.join('\n\n') } : { error: 'noText' }
  } finally {
    await task.destroy()
  }
}

// PDF.js also sends worker messages. Reply only through our own port.
self.onmessage = async ({ data, ports }: MessageEvent<Uint8Array>) => {
  try {
    ports[0].postMessage(await extract(data))
  } catch {
    ports[0].postMessage({ error: 'invalidPdf' } satisfies PdfResult)
  }
}
