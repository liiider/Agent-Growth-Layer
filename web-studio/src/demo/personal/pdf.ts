import PdfReader from './pdf.worker?worker&inline'
import type { PdfResult } from './formats'

export async function readPdf(data: Uint8Array, signal?: AbortSignal) {
  signal?.throwIfAborted()
  const worker = new PdfReader()
  const { port1, port2 } = new MessageChannel()
  let abort: (() => void) | undefined
  try {
    return await new Promise<PdfResult>((resolve, reject) => {
      abort = () => reject(signal?.reason)
      signal?.addEventListener('abort', abort, { once: true })
      worker.onerror = (event) => {
        event.preventDefault()
        resolve({ error: 'invalidPdf' })
      }
      port1.onmessage = ({ data }: MessageEvent<PdfResult>) => resolve(data)
      worker.postMessage(data, [data.buffer, port2])
    })
  } finally {
    if (abort) signal?.removeEventListener('abort', abort)
    port1.close()
    worker.terminate()
  }
}
