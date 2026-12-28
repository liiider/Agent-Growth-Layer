import { useTranslation } from 'react-i18next'
import { useState } from 'react'
import { Download, ExternalLink, MessageSquareText } from 'lucide-react'
import project from '../../../pyproject.toml?raw'
import { Dialog } from './ui'
import './feedback.css'

const version = project.match(/^version = "([^"]+)"/m)?.[1]
const screens = {
  demo: 'feedback.demo',
  practice: 'feedback.practice',
  personal: 'feedback.personal',
  deploy: 'feedback.deploy',
  login: 'feedback.login',
  sources: 'nav.sources',
  members: 'nav.members',
  agents: 'nav.agents',
  shared: 'nav.shared',
  catalog: 'nav.catalog',
}
const topics = [
  'feedback.issue',
  'feedback.help',
  'feedback.suggestion',
  'feedback.done',
] as const

// Only fixed choices and the build version may enter a public URL or feedback file.
export function Feedback({ screen }: { screen: keyof typeof screens }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const [topic, setTopic] = useState<string>(topics[0])
  const title = t('feedback.trial') + t(screens[screen]) + ' · ' + t(topic)
  const body = [
    'AGL Studio ' + version + ' · ' + t(screens[screen]) + ' · ' + t(topic),
    '',
    t('feedback.goal'),
    '',
    t('feedback.result'),
    '',
    t('feedback.comment'),
  ].join('\n')
  const url =
    'https://github.com/liiider/Agent-Growth-Layer/issues/new?' +
    new URLSearchParams({ title, body })
  return (
    <>
      <button
        className="text-action feedback-link"
        type="button"
        onClick={() => setOpen(true)}
      >
        <MessageSquareText size={16} />
        {t('feedback.feedback')}
      </button>
      {open && (
        <Dialog title={t('feedback.feedback')} onClose={() => setOpen(false)}>
          <div className="form-body feedback-form">
            <div>
              <strong>{t(screens[screen])}</strong>
              <small>AGL Studio · {version}</small>
            </div>
            <label>
              {t('feedback.type')}
              <select
                value={topic}
                onChange={(event) =>
                  setTopic(topics[event.target.selectedIndex])
                }
              >
                {topics.map((item) => (
                  <option key={item} value={item}>
                    {t(item)}
                  </option>
                ))}
              </select>
            </label>
            <p>{t('feedback.instructions')}</p>
            <div className="note">{t('feedback.privacy')}</div>
            <a
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              className="feedback-action"
            >
              {t('feedback.open')} <ExternalLink size={15} />
            </a>
            <a
              download="agl-feedback.txt"
              href={'data:text/plain;charset=utf-8,' + encodeURIComponent(body)}
            >
              <Download size={15} />
              {t('feedback.download')}
            </a>
          </div>
        </Dialog>
      )}
    </>
  )
}
