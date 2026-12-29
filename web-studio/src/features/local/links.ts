export type FileTarget = {
  name: string
  version?: string
}

export function currentTarget(): FileTarget | undefined {
  const fragment = new URLSearchParams(location.hash.slice(1))
  const name = fragment.get('file')
  if (!name || name.length > 255 || /[/\\]/.test(name)) return
  const version = fragment.get('version') ?? ''
  return { name, version: /^[a-f0-9]{12}$/.test(version) ? version : undefined }
}

export function documentFragment(target?: FileTarget, ticket?: string) {
  const fields = new URLSearchParams()
  if (ticket) fields.set('join', ticket)
  if (target) {
    fields.set('file', target.name)
    if (target.version) fields.set('version', target.version)
  }
  return fields.size ? '#' + fields.toString() : ''
}

export function fileLink(target: FileTarget, site?: string) {
  // Start from a clean origin. Never copy an invitation or an owner sign-in code.
  return (site || location.origin) + '/' + documentFragment(target)
}
