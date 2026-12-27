import { useState } from 'react'
import {
  CheckCircle2,
  ChevronRight,
  ExternalLink,
  KeyRound,
  Network,
  Users,
} from 'lucide-react'
import { connectors } from '../../shared/api'
import type { Kind, Workspace } from '../../shared/api'
import { Heading } from '../../shared/ui'

const slots = {
  ragflow: 'HANDBOOK',
  mem0: 'MEMORY',
  dify: 'CHAT',
  langfuse: 'TRACE',
}

function Preparation({ collector }: { collector: boolean }) {
  const [kind, setKind] = useState<Kind>('ragflow')
  const slot = slots[kind]
  const prefix = 'AGL_' + slot
  const variables = [
    ...(!collector ? [['AGL_COLLECTOR_KEY', '']] : []),
    ['AGL_LINK_' + slot, kind + ' https://' + kind + '.example.org'],
    [prefix + '_SYNC', ''],
    [prefix + '_READ_ADMIN', ''],
    ...(kind === 'ragflow'
      ? [[prefix + '_ADMIN_READER', prefix + '_READ_ADMIN']]
      : []),
  ]

  return (
    <div>
      <span className="metric-icon">
        <KeyRound size={18} />
      </span>
      <div>
        <h2>准备第一个连接</h2>
        <p>
          选择来源类型，请运维把对应配置加入服务端的 <code>studio.env</code>
          。替换示例地址，在服务器上填写留空的密钥。
        </p>
        <select
          aria-label="准备接入的来源"
          value={kind}
          onChange={(event) => setKind(event.target.value as Kind)}
        >
          {Object.entries(connectors).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
        <pre className="env-example">
          {variables.map(([key, value]) => (
            <span key={key}>
              <code>{key}</code>={value}
              {'\n'}
            </span>
          ))}
        </pre>
        <p>
          同步账号和管理员各用独立的只读凭据。
          {kind === 'ragflow' &&
            '最后一行指定管理员的读取凭据，用于列出可选数据集。'}
        </p>
        <p>
          在配置目录执行{' '}
          <code>docker compose up -d --wait --force-recreate</code>
          ，然后重新登录。
        </p>
        <a
          href="https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.md#接入第一个来源"
          target="_blank"
          rel="noopener noreferrer"
        >
          查看部署说明
          <ExternalLink size={14} />
        </a>
      </div>
    </div>
  )
}

export function FirstSource({
  data,
  start,
}: {
  data: Workspace
  start: () => void
}) {
  const ready = data.links.length > 0 && data.collector_ready
  return (
    <>
      <Heading
        title="接入第一个来源"
        intro="从一份手册或一组记忆开始。接入后可以将同一份资料关联到多个 Agent。"
      />
      <section className="panel first-source">
        <div className="connected">
          <CheckCircle2 size={18} />
          <span>{data.sample ? '模拟连接' : '已连接'}</span>
          <code>{data.directory}</code>
        </div>
        {!data.links.length ? (
          <Preparation collector={data.collector_ready} />
        ) : (
          <div>
            <span className="metric-icon">
              <Network size={18} />
            </span>
            <div>
              <h2>{data.links.length} 个已登记连接</h2>
              <p>
                {data.links
                  .map((link) => connectors[link.kind] + ' · ' + link.name)
                  .join('，')}
              </p>
              {ready ? (
                <>
                  <p>
                    选择一个连接，指定范围，再分配读取权限。最后确认才会开始同步。
                  </p>
                  <button className="primary" onClick={start}>
                    接入来源
                    <ChevronRight />
                  </button>
                </>
              ) : (
                <p role="alert">
                  请运维在服务端设置独立同步账号的
                  AGL_COLLECTOR_KEY，重新加载服务后再登录。
                </p>
              )}
            </div>
          </div>
        )}
        <div>
          <span className="metric-icon">
            <Users size={18} />
          </span>
          <div>
            <h2>邀请同事查阅</h2>
            <p>
              可以先用自己的账号接入。团队共用时，请添加已有共享目录权限的成员。
            </p>
            <a href="#members">管理工作区成员</a>
          </div>
        </div>
      </section>
    </>
  )
}
