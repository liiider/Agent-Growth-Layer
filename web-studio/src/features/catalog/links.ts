import type { Detail } from '../../shared/api'

export function recordLink(detail: Detail) {
  const params = new URLSearchParams({
    source: detail.source,
    key: detail.key,
    version: String(detail.version),
  })
  return (detail.reader_site || location.origin) + '/#catalog?' + params
}

export function recordTarget(hash: string) {
  const prefix = '#catalog?'
  if (!hash.startsWith(prefix)) return
  const params = new URLSearchParams(hash.slice(prefix.length))
  const source = params.get('source')
  const key = params.get('key')
  const version = params.get('version')
  if (!source || !key || !/^[a-z0-9]+(-[a-z0-9]+)*$/.test(source)) return
  if (!/^[a-z]+:[\w.:%~-]+$/.test(key)) return
  return {
    source,
    key,
    version:
      version && /^[1-9]\d{0,14}$/.test(version) ? Number(version) : undefined,
  }
}
