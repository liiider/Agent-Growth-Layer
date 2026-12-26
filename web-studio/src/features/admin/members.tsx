import { useState } from 'react'
import type { FormEvent } from 'react'
import { UserPlus } from 'lucide-react'
import type { Workspace } from '../../shared/api'
import { message, request } from '../../shared/api'
import { Dialog, ErrorNote, Heading } from '../../shared/ui'

export function Members({
  data,
  edit,
  done,
}: {
  data: Workspace
  edit: (name: string) => void
  done: (notice: string) => void
}) {
  const [removing, setRemoving] = useState<string>()
  const [adding, setAdding] = useState(false)
  const [name, setName] = useState('')
  const [user, setUser] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  function close() {
    setRemoving(undefined)
    setAdding(false)
    setError('')
  }
  async function save(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    setBusy(true)
    try {
      if (removing) {
        await request(
          'admin/members/' + removing + '?revision=' + data.revision,
          'DELETE',
        )
        done('已移除成员并撤销工作区会话')
      } else {
        await request('admin/members', 'POST', {
          name,
          user,
          revision: data.revision,
        })
        done('已添加成员，请按来源分配读取权限')
      }
    } catch (err) {
      setError(message(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <>
      <Heading
        title="成员权限"
        intro="成员使用个人身份登录，读取范围由工作区映射和原系统授权共同决定。"
      >
        <button className="primary" onClick={() => setAdding(true)}>
          <UserPlus />
          添加成员
        </button>
      </Heading>
      <section className="panel">
        {Object.entries(data.members).map(([alias, id]) => {
          const access = Object.entries(data.sources).filter(([, source]) =>
            Object.hasOwn(source.readers, alias),
          )
          return (
            <div key={alias} className="line member">
              <div className="entity">
                <span className="avatar">{alias[0].toUpperCase()}</span>
                <div>
                  <strong>{alias}</strong>
                  <small>OpenViking · {id}</small>
                </div>
              </div>
              <div className="tags">
                {access.length ? (
                  access.map(([source]) => (
                    <button
                      key={source}
                      className="chip"
                      onClick={() => edit(source)}
                    >
                      {source}
                    </button>
                  ))
                ) : (
                  <small>未分配来源</small>
                )}
              </div>
              {id === data.admin_user ? (
                <small>管理员</small>
              ) : (
                <button
                  aria-label={'移除 ' + alias}
                  className="danger-text"
                  onClick={() => setRemoving(alias)}
                >
                  移除
                </button>
              )}
            </div>
          )
        })}
      </section>
      {Object.keys(data.sources).length > 0 && (
        <>
          <h2 className="section-title">按来源分配权限</h2>
          <section className="panel">
            {Object.entries(data.sources).map(([source, feed]) => (
              <div className="line" key={source}>
                <div>
                  <strong>{source}</strong>
                  <small>{Object.keys(feed.readers).length} 名读取成员</small>
                </div>
                <button onClick={() => edit(source)}>管理读取权限</button>
              </div>
            ))}
          </section>
        </>
      )}
      {(adding || removing) && (
        <Dialog title={adding ? '添加成员' : '移除成员'} onClose={close}>
          <form onSubmit={save}>
            <div className="form-body">
              {adding ? (
                <>
                  <label>
                    成员代号
                    <input
                      required
                      value={name}
                      maxLength={128}
                      placeholder="如 sales"
                      onChange={(event) => setName(event.target.value)}
                    />
                  </label>
                  <label>
                    OpenViking 用户 ID
                    <input
                      required
                      value={user}
                      maxLength={128}
                      onChange={(event) => setUser(event.target.value)}
                    />
                  </label>
                  <p>
                    请先确认该用户在 OpenViking 拥有 {data.directory}{' '}
                    的读取权限。新成员默认没有来源权限。
                  </p>
                </>
              ) : (
                <p>
                  移除 {removing}{' '}
                  将结束其当前会话并撤销工作区内的读取映射。原系统账号和资料会保留。
                </p>
              )}
              <ErrorNote text={error} />
            </div>
            <footer>
              <button type="button" onClick={close}>
                取消
              </button>
              <button
                type="submit"
                className={adding ? 'primary' : 'danger'}
                disabled={busy}
              >
                {adding ? '确认添加' : '确认移除'}
              </button>
            </footer>
          </form>
        </Dialog>
      )}
    </>
  )
}
