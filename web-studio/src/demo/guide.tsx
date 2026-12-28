import i18n from '../i18n'
import { useTranslation } from 'react-i18next'
import {
  ArrowLeft,
  ArrowRightLeft,
  BookOpenCheck,
  FilePenLine,
  FolderPlus,
  Files,
  Users,
} from 'lucide-react'
import type { SampleClient } from './client'

function PolicyArt({ revised }: { revised: boolean }) {
  return (
    <svg
      className="policy-art"
      width="242"
      height="134"
      viewBox="0 0 242 134"
      fill="none"
      aria-hidden="true"
    >
      <g stroke="#91b2f6" strokeWidth="1.8" strokeDasharray="4 4">
        <path d="M100 67h38q10 0 10-10V40q0-10 10-10h43" />
        <path d="M100 67h38q10 0 10 10v17q0 10 10 10h43" />
      </g>
      <circle
        cx="148"
        cy="67"
        r="5"
        fill="#4979ee"
        stroke="white"
        strokeWidth="2"
      />
      {[30, 104].map((y, i) => (
        <g key={y} transform={'translate(197 ' + y + ')'}>
          <rect
            x="-24"
            y="-23"
            width="48"
            height="46"
            rx="14"
            fill="white"
            stroke="#ccdafa"
          />
          <path d="M-12 11c0-14 24-14 24 0z" fill={i ? '#11a78b' : '#527eec'} />
          <circle cy="-7" r="6.5" fill={i ? '#11a78b' : '#527eec'} />
        </g>
      ))}
      <rect
        x="38"
        y="16"
        width="82"
        height="100"
        rx="11"
        fill="#c9d9ff"
        transform="rotate(10 79 66)"
      />
      <g transform="rotate(-6 79 66)">
        <rect
          x="27"
          y="13"
          width="84"
          height="104"
          rx="10"
          fill="white"
          stroke="#aec5fc"
        />
        <path
          d="M42 32h32M42 96h50M42 104h34"
          stroke="#bacdf8"
          strokeWidth="4"
          strokeLinecap="round"
        />
        <rect
          x="40"
          y="44"
          width="58"
          height="41"
          rx="7"
          fill={revised ? '#def8ed' : '#e8efff'}
        />
        <text
          x="69"
          y="74"
          textAnchor="middle"
          fontSize="28"
          fontWeight="700"
          fill={revised ? '#078267' : '#325ed4'}
        >
          {revised ? 28 : 21}
        </text>
        <circle
          cx="105"
          cy="22"
          r="14"
          fill={revised ? '#12967a' : '#416ee6'}
        />
        <path
          d="m99 22 4 4 8-9"
          stroke="white"
          strokeWidth="2.5"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </g>
    </svg>
  )
}

function instructions(client: SampleClient) {
  const policy = client.policy?.[1]
  if (client.member !== 'alice') {
    return Object.values(client.data.sources).some((source) =>
      Object.hasOwn(source.readers, client.member),
    )
      ? [i18n.t('guide.member'), i18n.t('guide.memberText')]
      : [i18n.t('guide.noAccess'), i18n.t('guide.noAccessText')]
  }
  if (client.empty)
    return Object.keys(client.data.sources).length
      ? [i18n.t('guide.connected'), i18n.t('guide.connectedText')]
      : [i18n.t('guide.practice'), i18n.t('guide.practiceText')]
  if (!policy || !client.policyActive)
    return [i18n.t('guide.paused'), i18n.t('guide.pausedText')]
  if (!Object.hasOwn(client.data.members, 'bob'))
    return [i18n.t('guide.removed'), i18n.t('guide.removedText')]
  if (!Object.hasOwn(policy.readers, 'alice'))
    return [i18n.t('guide.restricted'), i18n.t('guide.restrictedText')]
  if (client.published) {
    if (!Object.hasOwn(policy.readers, 'bob'))
      return [i18n.t('guide.revoked'), i18n.t('guide.revokedText')]
    return [i18n.t('guide.published'), i18n.t('guide.publishedText')]
  }
  return [i18n.t('guide.title'), i18n.t('guide.intro')]
}

export function Guide({
  client,
  toggle,
}: {
  client: SampleClient
  toggle: () => void
}) {
  const { t } = useTranslation()
  const [title, intro] = instructions(client)
  const admin = client.member === 'alice'
  return (
    <section className="sample-guide" aria-label={t('guide.guide')}>
      <div>
        <div className="sample-eyebrow">
          <BookOpenCheck size={16} />
          {t('guide.store')}
          <span /> {client.empty ? t('guide.setup') : t('guide.roles')}
        </div>
        <h2>{title}</h2>
        <p>{intro}</p>
        <div className="sample-actions">
          {admin && !client.empty && client.canPublish && (
            <button
              className="primary"
              onClick={() => {
                window.location.hash = 'catalog'
                client.publish()
              }}
            >
              <FilePenLine />
              {t('guide.publish')}
            </button>
          )}
          {admin && !client.empty && client.published && (
            <a className="guide-link" href="#members">
              <Users size={16} />
              {t('guide.manage')}
            </a>
          )}
          {!admin && (
            <a className="guide-link" href="#catalog">
              <ArrowRightLeft size={15} />
              {t('guide.browse')}
            </a>
          )}
          {!client.empty && (
            <a href="#try" className="guide-link try-link">
              <Files size={16} />
              {t('guide.try')}
            </a>
          )}
          <button onClick={toggle}>
            {client.empty ? (
              <>
                <ArrowLeft />
                {t('guide.back')}
              </>
            ) : (
              <>
                <FolderPlus />
                {t('feedback.practice')}
              </>
            )}
          </button>
        </div>
      </div>
      <PolicyArt revised={!!client.published} />
    </section>
  )
}
