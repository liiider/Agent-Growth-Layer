import {
  ArrowLeft,
  ArrowRightLeft,
  BookOpenCheck,
  FilePenLine,
  FolderPlus,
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
      ? [
          '用成员身份查阅资料',
          '打开手册查看当前版本。切回客服管理员，可在「成员权限」单独撤回读取权。',
        ]
      : [
          '这位成员还没有读取权限',
          '切回管理员，在「成员权限」中分配来源的读取凭据。关联 Agent 不会授予读取权。',
        ]
  }
  if (client.empty)
    return Object.keys(client.data.sources).length
      ? [
          '已接入示例来源',
          '在「上下文目录」查看记录。若目录为空，请检查是否给自己分配了读取凭据。',
        ]
      : [
          '从空白工作区开始',
          '选择 handbook 和退换货手册，关联 support，为 alice 选择读取凭据。选择封存副本可以阅读正文。',
        ]
  if (!policy || !client.policyActive)
    return [
      '手册接收已暂停或停用',
      '请在「来源管理」中恢复同步，再发布手册新版。',
    ]
  if (!Object.hasOwn(client.data.members, 'bob'))
    return [
      '售后成员已移除',
      '管理员可以继续查看自己的资料。选择「重置示例」恢复原来的两位成员。',
    ]
  if (!Object.hasOwn(policy.readers, 'alice'))
    return [
      '当前账号未获手册读取权限',
      '管理员也需要自己的读取凭据。可在「成员权限」中调整。',
    ]
  if (client.published) {
    if (!Object.hasOwn(policy.readers, 'bob'))
      return [
        '售后读取权已撤回',
        '切换到售后身份，查看手册是否还在目录里。重置示例可重新体验。',
      ]
    return [
      '退货期限已从 21 天改为 28 天',
      '打开手册查看第 2 版，再切换到售后身份。两位同事能看到同一份新版手册。',
    ]
  }
  return [
    '一份退换货手册，两个岗位共享',
    '模拟将退货期限从 21 天改为 28 天。发布后，切换到售后身份查看同一份新版手册。',
  ]
}

export function Guide({
  client,
  toggle,
}: {
  client: SampleClient
  toggle: () => void
}) {
  const [title, intro] = instructions(client)
  const admin = client.member === 'alice'
  return (
    <section className="sample-guide" aria-label="体验指南">
      <div>
        <div className="sample-eyebrow">
          <BookOpenCheck size={16} />
          晴川商店
          <span /> {client.empty ? '接入练习' : '跨岗位协作'}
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
              发布新版手册
            </button>
          )}
          {admin && !client.empty && client.published && (
            <a className="guide-link" href="#members">
              <Users size={16} />
              管理读取权限
            </a>
          )}
          {!admin && (
            <a className="guide-link" href="#catalog">
              <ArrowRightLeft size={15} />
              查看当前目录
            </a>
          )}
          <button onClick={toggle}>
            {client.empty ? (
              <>
                <ArrowLeft />
                返回示例
              </>
            ) : (
              <>
                <FolderPlus />
                练习首次接入
              </>
            )}
          </button>
        </div>
      </div>
      <PolicyArt revised={!!client.published} />
    </section>
  )
}
