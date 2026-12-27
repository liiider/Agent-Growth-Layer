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

export interface WorkspaceClient {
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
  inbox(signal: AbortSignal): Promise<Inbox>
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
