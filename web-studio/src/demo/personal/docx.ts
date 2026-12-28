import { Unzip, UnzipInflate } from 'fflate'
import { maxSize } from './formats'

const wordNamespaces = [
  'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
  'http://purl.oclc.org/ooxml/wordprocessingml/main',
]

// Stream just the document part. ZIP size metadata can be absent or inaccurate.
function documentXml(bytes: Uint8Array) {
  const decoder = new TextDecoder('utf-8', { fatal: true })
  const parts: string[] = []
  let size = 0
  let done = false
  const archive = new Unzip((file) => {
    if (file.name !== 'word/document.xml') return
    if (done || (file.originalSize ?? 0) > maxSize)
      throw new Error('Invalid document part')
    file.ondata = (error, chunk, final) => {
      if (error) throw error
      size += chunk.length
      if (size > maxSize) throw new Error('Document part too large')
      parts.push(decoder.decode(chunk, { stream: !final }))
      done = final
    }
    file.start()
  })
  archive.register(UnzipInflate)
  const step = 4096
  for (let i = 0; i < bytes.length; i += step) {
    archive.push(bytes.subarray(i, i + step), i + step >= bytes.length)
  }
  if (!done) throw new Error('Missing document part')
  return parts.join('')
}

export function wordText(bytes: Uint8Array) {
  const xml = documentXml(bytes)
  if (/<!DOCTYPE/i.test(xml))
    throw new Error('Document type declarations are not supported')
  const doc = new DOMParser().parseFromString(xml, 'application/xml')
  const namespace = doc.documentElement.namespaceURI
  if (
    doc.querySelector('parsererror') ||
    !namespace ||
    !wordNamespaces.includes(namespace) ||
    doc.documentElement.localName !== 'document'
  ) {
    throw new Error('Invalid Word document')
  }
  const body = doc.getElementsByTagNameNS(namespace, 'body')[0]
  if (!body) throw new Error('Missing document body')

  const walker = doc.createTreeWalker(body, NodeFilter.SHOW_ELEMENT, {
    acceptNode(node) {
      const element = node as Element
      if (element.namespaceURI !== namespace) return NodeFilter.FILTER_SKIP
      if (
        ['del', 'moveFrom', 'drawing', 'object', 'pict'].includes(
          element.localName,
        )
      )
        return NodeFilter.FILTER_REJECT
      if (element.localName === 'r') {
        const hidden = element.getElementsByTagNameNS(namespace, 'vanish')[0]
        if (
          hidden &&
          !['0', 'off', 'false'].includes(
            hidden.getAttributeNS(namespace, 'val') ?? '',
          )
        )
          return NodeFilter.FILTER_REJECT
      }
      return NodeFilter.FILTER_ACCEPT
    },
  })
  const parts: string[] = []
  let newCell = false
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const element = node as Element
    switch (element.localName) {
      case 'tc':
        newCell = element.previousElementSibling?.localName === 'tc'
        break
      case 'p':
        parts.push(newCell ? '\t' : '\n')
        newCell = false
        break
      case 't':
        if (element.childElementCount) throw new Error('Invalid Word text')
        parts.push(element.textContent ?? '')
        break
      case 'tab':
        parts.push('\t')
        break
      case 'br':
      case 'cr':
        parts.push('\n')
    }
  }
  return parts.join('').trim()
}
