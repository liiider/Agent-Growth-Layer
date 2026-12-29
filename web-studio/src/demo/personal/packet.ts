import i18n from '../../i18n'
import type { Reference } from '../../shared/packet'
import type { Material } from './library'
import { latest } from './library'

export function reference(item: Material): Reference {
  const current = latest(item)
  return {
    title: item.title,
    source: i18n.t(item.source === 'file' ? 'personal.file' : 'personal.text'),
    version: i18n.t('catalog.version', { number: item.history.length }),
    received: new Date(current.received).toISOString(),
    content: current.text,
  }
}
