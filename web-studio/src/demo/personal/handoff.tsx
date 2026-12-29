import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { HandoffDialog } from '../../shared/handoff'
import type { Material } from './library'
import { reference } from './packet'

export function Handoff({
  item,
  visible,
  recipient,
  prepare,
  close,
}: {
  item: Material
  visible: Material[]
  recipient: string
  prepare: (records: Material[], agent: string) => void
  close: () => void
}) {
  const { t } = useTranslation()
  const [agent, setAgent] = useState(recipient || item.agents[0] || '')
  const [includeOthers, setIncludeOthers] = useState(false)
  const [changesOnly, setChangesOnly] = useState(false)
  const linked = visible.filter((record) => record.agents.includes(agent))
  const selection = includeOthers ? linked : [item]
  const records = changesOnly
    ? selection.filter((record) => !record.prepared?.includes(agent))
    : selection
  return (
    <HandoffDialog
      records={records.map(reference)}
      agent={agent}
      prepare={agent ? () => prepare(records, agent) : undefined}
      close={close}
    >
      {agent && (
        <label>
          {t('handoff.recipient')}
          <select
            value={agent}
            onChange={(event) => {
              setAgent(event.target.value)
              setIncludeOthers(false)
            }}
          >
            {item.agents.map((name) => (
              <option key={name}>{name}</option>
            ))}
          </select>
        </label>
      )}
      {agent && (
        <div className="handoff-scope">
          {linked.length > 1 && (
            <label className="scope-option">
              <input
                type="checkbox"
                checked={includeOthers}
                onChange={(event) => setIncludeOthers(event.target.checked)}
              />
              {t('handoff.more', { number: linked.length - 1 })}
            </label>
          )}
          <label className="scope-option">
            <input
              type="checkbox"
              checked={changesOnly}
              onChange={(event) => setChangesOnly(event.target.checked)}
            />
            {t('handoff.changes')}
          </label>
          <small>{t('handoff.tracking')}</small>
        </div>
      )}
    </HandoffDialog>
  )
}
