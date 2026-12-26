# 只给当前项目接入 AGL

用户明确要求安装时执行。默认只试用公开的虚构工单，不要索取企业凭据。所需条件为本地终端、可写的项目目录、Git、Python 3.11 以上及依赖来源。只有聊天权限时说明限制，不声称已经安装。

## 1. 在独立目录安装

从用户指定的项目根目录开始。已有同名目录、技能或服务时先核对归属和版本。相同版本可直接复验。不同版本或已接企业数据的环境不可覆盖、重置或改用样例数据。保持用户原有权限和配置，不做全局安装。

```sh
git clone --depth 1 --single-branch --branch starter-v0.6.0-preview.1 https://github.com/liiider/Agent-Growth-Layer.git .agl-handoff/source
cd .agl-handoff/source
python -m venv .venv
```

类 Unix 系统如需使用 `python3`，在创建环境时替换即可。接下来的命令都在这个源码目录执行，用虚拟环境内的解释器。Windows 示例为

```powershell
.\.venv\Scripts\python.exe -m pip install --no-compile -e ".[mcp]"
.\.venv\Scripts\python.exe -m starter doctor
.\.venv\Scripts\python.exe -m starter get Q196
.\.venv\Scripts\python.exe -m starter mcp-config
```

macOS 和 Linux 将解释器路径换为 `./.venv/bin/python`。切换终端后重新定位到该源码目录。不要把克隆目录、工作库、凭据或机器专属路径提交到用户的仓库。

## 2. 先验证数据，再注册工具

- `doctor` 需返回 `ready` 和 `read-only`。从 `get Q196` 取实际的 `run_id`。新开进程执行 `-m starter recheck <run_id>`，同一身份、工单未变时应返回相同上下文。
- 用随附样例执行 `-m starter get Q999`，应退出 4，且响应没有 `context`。预期拒绝要与环境故障区分。若拒绝失败，停止接入。
- 在用户允许的范围内，把 `mcp-config` 的 `agl-context` 条目合并进客户端的**项目级**配置。使用实际返回的绝对路径、参数和工作目录。保留现有条目，不把令牌写进文件。项目不支持指定工作目录或写配置被禁止时，只提供已验证的命令行方式和待配置项。
- Codex 在受信任的项目里可用 `.codex/config.toml`。将下方两处占位替换成 `mcp-config` 的实际值。不得代替用户信任项目。参见 [Codex 项目设置](https://learn.chatgpt.com/docs/config-file/config-basic) 和 [MCP 设置](https://learn.chatgpt.com/docs/extend/mcp)。

```toml
[mcp_servers.agl-context]
command = '虚拟环境解释器的绝对路径'
args = ["-B", "-m", "starter", "mcp"]
cwd = '当前项目下 .agl-handoff/source 的绝对路径'
```

## 3. 让新会话知道何时调用

从克隆目录的 `skills/agl-handoff/` 复制这份技能及其 `references/` 到**用户项目**的 `.agents/skills/agl-handoff/`，无需复制整个仓库。仅在支持项目技能且用户授权时执行。已安装同一份技能时跳过。其他客户端可以在用户允许的项目指令文件中追加下面一段，保留其他规则。

> 用户请求接手、续办、复查工单时，按本项目 `.agl-handoff/source/skills/agl-handoff/SKILL.md` 读取当前资料。换人按单号取数，同一身份沿用建议前复查运行号。无权、冲突或暂停就停止沿用旧建议。只读，不办理业务。当前数据源为模拟工单。

重新加载客户端或新开会话后确认工具列表。若发现 `get_context` 和 `recheck_context`，用前一个读取 Q196，再用后一个复查刚返回的运行号。禁止仅凭写入配置就认定连接成功。不能重载或看不到工具时明确报告“命令行已验证，MCP 待确认”。不要用 CLI 成功掩盖 MCP 失败。

## 4. 给用户的交接

说明实际安装目录、数据源、项目范围、两个读操作和越权拒绝的结果。给用户一句新会话可以直接说的话，例如“接手模拟工单 Q196，说明下一步和依据，先不要执行”。如需真人确认信任或重启，指出尚未生效的环节。

进入真实系统前，由管理员按[业务接入说明](https://github.com/liiider/Agent-Growth-Layer/blob/starter-v0.6.0-preview.1/starter/README.md)绑定授权身份和数据源，另行验证权限。停用时只禁用本项目的 AGL 条目并移除对应触发指令，工作记录按组织要求保留。
