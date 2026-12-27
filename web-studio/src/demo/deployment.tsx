import { useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowLeft, Download, ExternalLink, LockKeyhole } from 'lucide-react'
import compose from '../../../deploy/compose.yaml?raw'
import { Dialog, ErrorNote } from '../shared/ui'

const identity = '[A-Za-z0-9_][A-Za-z0-9_.\\-]{0,127}'

function serviceOrigin(value: string) {
  if (!/^https:\/\/[A-Za-z0-9.:[\]-]+\/?$/.test(value) || !URL.canParse(value))
    return
  const url = new URL(value)
  if (url.hostname && url.port !== '0' && !url.username && !url.password)
    return url.origin
}

function validDirectory(value: string) {
  const prefix = 'viking://resources/'
  return (
    value.startsWith(prefix) &&
    value
      .slice(prefix.length)
      .split('/')
      .every(
        (part) =>
          /^[\p{L}\p{N}_ ().,@+-]+$/u.test(part) &&
          !/^[. ]|[. ]$/.test(part) &&
          new TextEncoder().encode(part).length <= 255,
      )
  )
}

function DownloadFile({ name, text }: { name: string; text: string }) {
  return (
    <a
      className="download-config"
      download={name}
      href={'data:text/plain;charset=utf-8,' + encodeURIComponent(text)}
    >
      <Download size={16} />
      {name}
    </a>
  )
}

// Generate only the initial non-secret settings. No endpoint is contacted from the demo.
export function Deployment({ close }: { close: () => void }) {
  const [endpoint, setEndpoint] = useState('')
  const [account, setAccount] = useState('')
  const [admin, setAdmin] = useState('')
  const [directory, setDirectory] = useState('')
  const [error, setError] = useState('')
  const [settings, setSettings] = useState('')

  function generate(event: FormEvent) {
    event.preventDefault()
    const origin = serviceOrigin(endpoint)
    if (!origin) {
      setError(
        '请使用容器可达的 HTTPS 根地址，去掉路径、账号、密钥和查询参数。',
      )
      return
    }
    if (admin === 'agl-collector') {
      setError('请使用独立于默认同步账号的普通用户 ID。')
      return
    }
    if (directory && !validDirectory(directory)) {
      setError('请输入有效的 viking://resources/ 子目录。')
      return
    }
    setError('')
    const fields = [
      'AGL_OV_URL=' + origin,
      'AGL_ACCOUNT=' + account,
      'AGL_ADMIN_USER=' + admin,
    ]
    if (directory) fields.push('AGL_DIRECTORY=' + directory)
    setSettings(fields.join('\n') + '\n')
  }

  return (
    <Dialog title="部署自己的工作区" onClose={close} wide>
      {settings ? (
        <>
          <div className="form-body">
            <h3>1. 将两个文件保存到同一个新目录</h3>
            <div className="config-downloads">
              <DownloadFile
                name="compose.yaml"
                text={compose.replaceAll('\r\n', '\n')}
              />
              <DownloadFile name="studio.env" text={settings} />
            </div>
            <h3>2. 在该目录启动 Docker Compose</h3>
            <pre>docker compose up -d --wait</pre>
            <div>
              <h3>3. 登录本地 Studio</h3>
              <p>
                打开 <code>http://127.0.0.1:8765</code>，用 {admin}{' '}
                的个人密钥登录。登录时会核对服务、身份和目录权限，再按向导接入第一个来源。
              </p>
            </div>
            <a
              href="https://github.com/liiider/Agent-Growth-Layer/blob/main/docs/deployment.md"
              target="_blank"
              rel="noopener noreferrer"
            >
              部署与升级说明 <ExternalLink size={14} />
            </a>
          </div>
          <footer>
            <button onClick={() => setSettings('')}>
              <ArrowLeft />
              修改配置
            </button>
            <button className="primary" onClick={close}>
              完成
            </button>
          </footer>
        </>
      ) : (
        <form onSubmit={generate} autoComplete="off">
          <div className="form-body">
            <div className="note">
              <LockKeyhole size={16} />
              <span>
                在本页生成 Docker
                启动文件。信息仅在当前页面处理，不连接服务。请勿填写密钥。
              </span>
            </div>
            <label>
              OpenViking 地址
              <input
                required
                maxLength={255}
                value={endpoint}
                placeholder="https://openviking.example.org"
                onChange={(event) => setEndpoint(event.target.value)}
              />
            </label>
            <p>
              请使用容器可访问的 HTTPS 根地址。已有服务需启用个人 API 密钥和目录
              ACL。
            </p>
            <div className="fields">
              <label>
                账号 ID
                <input
                  required
                  pattern={identity}
                  value={account}
                  placeholder="company"
                  onChange={(e) => setAccount(e.target.value)}
                />
              </label>
              <label>
                管理员用户 ID
                <input
                  required
                  pattern={identity}
                  value={admin}
                  placeholder="alice-ov"
                  onChange={(e) => setAdmin(e.target.value)}
                />
              </label>
            </div>
            <label>
              授权目录（可选）
              <input
                maxLength={1024}
                value={directory}
                placeholder="viking://resources/support"
                onChange={(e) => setDirectory(e.target.value)}
              />
            </label>
            <p>
              默认使用 viking://resources/support。指定一位有该目录读取权的
              OpenViking 普通用户作为管理员。
            </p>
            <ErrorNote text={error} />
          </div>
          <footer>
            <button type="button" onClick={close}>
              取消
            </button>
            <button className="primary">生成启动文件</button>
          </footer>
        </form>
      )}
    </Dialog>
  )
}
