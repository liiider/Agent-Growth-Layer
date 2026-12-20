# 给 Agent 接入 GitHub PR 复核

## 只读试用

仅在用户要求安装的项目中操作。使用 Git、Python 3.11+ 和受信任的依赖源。在独立、可信目录安装 AGL，勿在待检查的 PR 工作树中运行。先核对已有目录及服务归属，保留既有环境、工作记录和凭据。同名冲突时另选空目录，避免覆盖。

```sh
git clone --depth 1 --single-branch --branch codex/enterprise-context-v0.7 https://github.com/liiider/Agent-Growth-Layer.git .agl-pr-kit
cd .agl-pr-kit
python -m venv .venv
```

在这个目录继续。Windows 使用以下命令，macOS / Linux 将解释器换成 `./.venv/bin/python`，下文的 `agl-pr` 换成 `./.venv/bin/agl-pr`。保留 `--home` 的相同绝对位置。Python 入口为 `-I -m agent_growth.pr`。

```powershell
.\.venv\Scripts\python.exe -I -m pip install --no-compile ".[mcp]"
.\.venv\Scripts\agl-pr.exe --home .agl/review discover mainmatter/mainmatter.com 2921 --guide README.md
```

`discover` 只生成候选。在返回的 `reference` 上查看仓库的工作流定义。按使用者已批准的范围选取候选，核对工作流编号、文件版本、作业名、实际检出方式和岗位。遇到意外定义、未确认的事项或无法审阅的配置，保留候选，停止启用。不要运行 PR 代码或让 PR 文本修改清单。

**下面的确认仅用于用户明确选定的公开复验。** 本次清单为工作流 `373261`、路径 `.github/workflows/ci.yml`、文件版本 `4eb4cbdcfcb4e505094fbd3f827f3d6b4e64f1b0`，三项都是 `target=head`。在[这份定义](https://github.com/mainmatter/mainmatter.com/blob/66e8d9a02341146ab5633d6b8d234ab2a09e301b/.github/workflows/ci.yml)上序号 3、4、5 分别是 Performance、Crawl Links、Gravity。核实无误后，将 `REVISION` 替换为本次发现返回的整段 `revision`。序号随来源变化，以实际核对结果为准。

```powershell
.\.venv\Scripts\agl-pr.exe --home .agl/review confirm REVISION --actor auditor --role reviewer --subjects 2921 --select 3 4 5
.\.venv\Scripts\agl-pr.exe --home .agl/review get 2921
.\.venv\Scripts\agl-pr.exe --home .agl/review recheck RUN_ID
.\.venv\Scripts\agl-pr.exe --home .agl/review get 2922
.\.venv\Scripts\agl-pr.exe --home .agl/review mcp-config
```

`RUN_ID` 使用刚取得的运行号。首次读取和复查均应有三项依据。若复查报变更，按编号重取并解释差异。限定范围外的 2922 应退出 4，没有正文。退出 0 且 `ready` 表示可读，检查失败也能有完整简报。退出 1 表示暂停，2 为参数或项目问题，3 为证据不可用或冲突，4 为不可见，5 为本地存储问题。不可在出错时绕开 AGL 直接信任旧结论。

### 两个新会话如何交接

维护者将同一份核准清单放在两个受保护的目录，各自绑定真实身份、岗位、编号范围和只读权限。只向对应使用者的客户端注册其本人目录。试用时可用下面两条独立请求，换成自己的 PR 编号。

| 会话 | 发给智能体的请求 |
| --- | --- |
| 开发者 | 读取 #2921 的最新检查。先列出失败、等待和仍需查证的项，给出作业链接。仅作只读核对。 |
| 复核人 | 在我自己的权限下接手 #2921。重新核对提交、清单和作业轮次。报告确认了几项、缺哪项，区分直接与间接证据。 |

换人仅传编号。同一人另开会话要核实自己已有的简报时，才传本人的运行号给 `recheck_context`。`binding=unique_branch` 表示 GitHub 运行里没有直接列出 PR 编号，依据是同库、分支、提交和时间唯一匹配。要求直接关联的团队需另行核实这类记录。已合并或已关闭的 PR 仅用于复盘。

## 注册、复验、停用

1. 仅在用户授权范围内，将 `mcp-config` 返回的 `agl-pr` 条目合并进**当前项目**的 MCP 配置。对应的命令是已安装解释器，参数包含 `-I -m agent_growth.pr --home 绝对目录 mcp`。保留原配置。不要在配置、日志或对话中写入令牌。
2. 支持项目技能的客户端，可将完整 `skills/agl-handoff/` 放入用户项目的 `.agents/skills/agl-handoff/`。保留本地改动。没有技能机制时，在获准的项目说明里写明按 PR 号读取、同身份复查、遇到拒绝停止。不要提交本机环境、私有清单或数据库。
3. 重新加载后，在新会话中确认 `agl-pr` 服务只提供 `get_context` 和 `recheck_context`，实际读一次，再复查该次返回的运行号。仅完成命令行验证时报告 MCP 待验证。另一岗位使用独立目录和自己的身份，按编号重取，不传旧运行号。
4. 停用时关闭该服务，禁用本项目的注册条目和相关触发说明。撤销专用令牌或取消注入，按组织制度保管原工作目录。无需更改仓库工作流、权限或分支规则。

## 接自己的仓库

- 在新目录执行 `discover OWNER/REPO PR号`。可选 `--guide README.md` 将根目录 Markdown 固定到当时的目标提交。公开模式不使用凭据。需要认证时，由宿主注入仅该用户持有的 `AGL_GITHUB_TOKEN`，发现时声明 `--user-id 用户数字ID`。每次向 GitHub 核对当前用户。最小权限为 Pull requests、Actions、Contents 只读。不能借用共享管理员凭据。
- 准备受信任的 `pr.json`，按人分发同一批核准的检查项和指引，分别设置 `workspace`、`actor`、`role`、`user`、`subjects` 和 `budget`。两种岗位为 `developer` 和 `reviewer`。未限定编号时使用该账号在此仓库的读取范围，空列表禁止全部。默认正文 8192 字节。配置文件和工作库应在 Agent 无权修改的宿主侧。拥有任意本机命令执行能力的调用方可绕过同账户的文件保护，生产环境需隔离账户和权限。
- 改清单时在新目录重新发现、核准。维护者可将核准后的 `pr.json` 原子更新到原宿主目录。同一身份改要求会重新核验全部检查项，换身份须重启并按编号重新读取。默认不执行动态检出、矩阵推断或 PR 脚本。未覆盖的检查交给原流程。
- 本地使用案例可参阅[交付分支](https://github.com/liiider/Agent-Growth-Layer/tree/codex/enterprise-context-v0.7)的 `docs/architecture/README.md` 和 `docs/testing/v0.7/README.md`。
