import i18n from '../i18n'
export type Session = {
  local?: boolean
  sources?: boolean
  workspace: string
  member: string
  server: string
  admin: boolean
}

export const connectors = {
  ragflow: 'RAGFlow',
  mem0: 'Mem0',
  dify: 'Dify',
  langfuse: 'Langfuse',
}

export type Kind = keyof typeof connectors
type Endpoint = { url: string; kind: Kind; credential_env: string }
export type Link = Endpoint & {
  name: string
  readers: string[]
  admin_reader: string | null
}
export type Access = { readers: Record<string, string>; agents: string[] }
export type Source = Endpoint &
  Access & {
    options: string[]
    scope: string
    app: string | null
    since: string | null
    retention: 'sealed' | 'reference'
  }

export type AccessChange = Access & { revision: string }
export type NewSource = AccessChange &
  Pick<Source, 'scope' | 'app' | 'since' | 'retention'> & {
    name: string
    link: string
  }
export type NewMember = { name: string; user: string; revision: string }
export type Datasets = { items: { id: string; name: string }[]; more: boolean }

export type Workspace = {
  sample?: boolean
  local?: boolean
  revision: string
  name: string
  admin_user: string
  endpoint: string
  account: string
  collector_ready: boolean
  directory: string
  interval: number
  members: Record<string, string>
  links: Link[]
  sources: Record<string, Source>
  coverage: Record<Kind, string>
}

export type SyncStatus = {
  mode?: 'active' | 'paused' | 'disabled'
  last_success?: string
  error?: string
  action?: string
  stored?: number
  available?: number
  remaining?: string | number
  confirmed?: number
  limited?: boolean
  running: boolean
}

export type StatusMap = Record<string, SyncStatus>
export type Item = {
  source: string
  title?: string
  kind: string
  key: string
  object_id: string
  original: string
  agents: string[]
  received_at: string
  updated_at: string | null
  version: number
  retention: string
}

export type Inbox = { items: Item[]; partial: boolean }
export type Detail = Item & {
  reader_site?: string
  content: Record<string, unknown> | null
  history: { version: number; updated_at: string | null; received_at: string }[]
}

const errors: Record<string, string> = {
  source_forbidden: 'errors.source_forbidden',
  source_credentials: 'errors.source_credentials',
  source_unavailable: 'errors.source_unavailable',
  source_format: 'errors.source_format',
  invalid: 'errors.invalid',
  forbidden: 'errors.forbidden',
  credentials: 'errors.credentials',
  not_visible: 'errors.not_visible',
  conflict: 'errors.conflict',
  rate_limited: 'errors.rate_limited',
  unavailable: 'errors.unavailable',
}

export class ApiError extends Error {
  constructor(readonly code: string) {
    super(
      i18n.t(Object.hasOwn(errors, code) ? errors[code] : errors.unavailable),
    )
  }
}

export function message(error: unknown) {
  return error instanceof ApiError ? error.message : i18n.t(errors.unavailable)
}

export function timestamp(value?: string | null) {
  return value
    ? new Date(value).toLocaleString(i18n.language, { hour12: false })
    : i18n.t('errors.empty')
}
