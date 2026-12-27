import {
  CheckCircle2,
  ExternalLink,
  KeyRound,
  Network,
  Users,
} from 'lucide-react'
import { Heading } from '../../shared/ui'

export function FirstSource({ directory }: { directory: string }) {
  return (
    <>
      <Heading
        title="接入第一个来源"
        intro="工作区已连接到 OpenViking。登记一个来源后，就能在这里管理同步和查看进度。"
      />
      <section className="panel first-source">
        <div className="connected">
          <CheckCircle2 size={18} />
          <span>已连接</span>
          <code>{directory}</code>
        </div>
        <div>
          <span className="metric-icon">
            <Users size={18} />
          </span>
          <div>
            <h2>确认谁需要查阅资料</h2>
            <p>
              可以先用自己的账号接入。团队共用时，请添加已有共享目录权限的成员。
            </p>
            <a href="#members">管理工作区成员</a>
          </div>
        </div>
        <div>
          <span className="metric-icon">
            <KeyRound size={18} />
          </span>
          <div>
            <h2>在服务端登记连接</h2>
            <p>
              请运维人员在 <code>studio.env</code>{' '}
              或密钥服务中设置独立的同步账号和来源凭据。 以 RAGFlow
              手册为例，启用以下设置后重新加载服务。
            </p>
            <dl>
              <dt>同步账号密钥</dt>
              <dd>
                <code>AGL_COLLECTOR_KEY</code>
              </dd>
              <dt>来源地址</dt>
              <dd>
                <code>AGL_LINK_HANDBOOK</code>
              </dd>
              <dt>来源同步凭据</dt>
              <dd>
                <code>AGL_HANDBOOK_SYNC</code>
              </dd>
              <dt>成员读取凭据</dt>
              <dd>
                <code>AGL_HANDBOOK_READ_ALICE</code>
              </dd>
            </dl>
            <a
              href="https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.md#接入第一个来源"
              target="_blank"
              rel="noopener noreferrer"
            >
              查看连接示例 <ExternalLink size={14} />
            </a>
          </div>
        </div>
        <div>
          <span className="metric-icon">
            <Network size={18} />
          </span>
          <div>
            <h2>重新登录，选择同步范围</h2>
            <p>
              在“来源管理”选择“接入来源”，填写数据集 ID，关联 Agent
              并分配每位成员的读取权限。
            </p>
          </div>
        </div>
      </section>
    </>
  )
}
