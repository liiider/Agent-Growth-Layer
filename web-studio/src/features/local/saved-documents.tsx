import { ChevronRight, FileText } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Dialog, Empty, SearchBox } from '../../shared/ui'
import type { Draft } from './review'

export type SavedDocument = Draft & {
  origin: { title: string; version: number }
}

export function SavedDocuments({
  entries,
  choose,
  close,
}: {
  entries: SavedDocument[]
  choose: (entry: SavedDocument) => void
  close: () => void
}) {
  const { t } = useTranslation()
  const [query, setQuery] = useState('')
  const visible = entries.filter(({ origin }) =>
    origin.title.toLowerCase().includes(query.trim().toLowerCase()),
  )
  return (
    <Dialog title={t('local.selectSaved')} onClose={close}>
      <div className="form-body">
        <p>{t('local.savedScope')}</p>
        <SearchBox
          value={query}
          onChange={setQuery}
          placeholder={t('local.searchSaved')}
        />
        <div className="saved-documents">
          {visible.map((entry) => (
            <button
              className="shared-row"
              key={entry.origin.title}
              aria-label={entry.origin.title}
              onClick={() => choose(entry)}
            >
              <FileText />
              <strong>{entry.origin.title}</strong>
              <small>
                {t('catalog.version', { number: entry.origin.version })}
              </small>
              <ChevronRight />
            </button>
          ))}
          {!visible.length && <Empty>{t('shared.noMatches')}</Empty>}
        </div>
      </div>
    </Dialog>
  )
}
