import { createContext, useContext } from 'react'
import type {
  AccessChange,
  Datasets,
  Detail,
  Inbox,
  NewMember,
  NewSource,
  StatusMap,
  Workspace,
} from './api'

export type SharedPage = {
  directory: string
  items: { path: string; type: 'file' | 'folder' }[]
  next_offset: number | null
}
export type SharedFile = {
  uri: string
  content: string | null
  sha256?: string
  reader_site?: string
  original?: string
  version?: number
}

export interface SharedReader {
  list(path: string, offset: number, signal: AbortSignal): Promise<SharedPage>
  open(path: string, signal: AbortSignal): Promise<SharedFile>
}

export type CatalogView = { source: string; agent: string }

export interface WorkspaceClient {
  shared?: SharedReader
  workspace(signal: AbortSignal): Promise<Workspace>
  status(signal: AbortSignal): Promise<StatusMap>
  datasets(link: string, page: number, signal: AbortSignal): Promise<Datasets>
  addSource(source: NewSource): Promise<void>
  updateAccess(name: string, access: AccessChange): Promise<void>
  control(
    name: string,
    action: 'pause' | 'resume' | 'sync' | 'disable',
  ): Promise<void>
  addMember(member: NewMember): Promise<void>
  removeMember(name: string, revision: string): Promise<void>
  inbox(signal: AbortSignal, view: CatalogView): Promise<Inbox>
  record(
    source: string,
    key: string,
    agent: string,
    signal: AbortSignal,
  ): Promise<Detail>
}

export const ClientContext = createContext<WorkspaceClient | null>(null)

export function useClient() {
  const client = useContext(ClientContext)
  if (!client) throw new Error('Missing workspace client')
  return client
}
