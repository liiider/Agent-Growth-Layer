# 企业接入套件交接记录

2026-12-20 · [智能体安装提示](../../README.md#把这段话发给你的智能体) · [竞品与性能](../competitive-assessment.md) · [接入指南](../../starter/README.md) · [发布页](https://github.com/liiider/Agent-Growth-Layer/releases/tag/starter-v0.6.0-preview.1)

## 验证范围

目标用户为企业技术团队。先在独立项目给 Agent 配两个只读工具，再选一条有授权接口的流程试点。交付分支 `codex/enterprise-starter`，试用标签 `starter-v0.6.0-preview.1`，内核沿用 [V0.6.0](https://github.com/liiider/Agent-Growth-Layer/commit/b4b71761d0587e7ba407cd6a133089e1bcf698d6)。验证使用[本次程序版本](https://github.com/liiider/Agent-Growth-Layer/commit/af4547870b4c89844b805d6a55a8cc3d2952ec34)，标签另含项目技能、说明和实测记录。

- [项目技能](../../skills/agl-handoff/SKILL.md)说明何时按单号重取、何时复查、何时停下。[安装说明](../../skills/agl-handoff/references/install.md)只在用户授权的项目内配置。
- [命令行](../../starter/__main__.py)和 [MCP](../../starter/mcp.py) 共用[只读接入层](../../starter/gateway.py)。企业通过 JSON 或 HTTPS 提供按身份授权的一致记录，给出进度、事实、有效期、版本和已算好的业务判断。客户系统仍负责聚合、鉴权、写入与独立回执。
- 可选的[离线页](../../starter/index.html)和[一页说明](../../output/pdf/AGL-overview.pdf)展示改派、暂停和继续三种选择。桌面包只带公开模拟材料和运行依赖。团队的业务配置、凭据、本地工作库和私有记录不应进入分发包。请限制 Agent 的文件与终端权限。

## 安装后实际验证了什么

| 检查 | 观察 |
| --- | --- |
| 项目本地安装 | 隔离目录内从源码克隆并在虚拟环境安装 `.[mcp]`，使用已缓存的依赖。项目技能通过格式检查。Codex CLI 在隔离的受信任项目中列出了启用的 `agl-context`。没有修改用户全局配置 |
| 命令行 | `python -m starter doctor` 为 `ready` 和 `read-only`。独立进程读取 Q196、复查该运行号均退出 0。Q999、Q503 均退出 4，返回 `not_found` 且没有正文 |
| 新会话 | 一次独立 Codex 会话只拿到技能说明和虚构工单任务，通过命令行实际读取、复查。面对前班“登记替换”的说法，改答 D2@2 合单调货，说明库存待确认。查 Q999 未泄露内容。这只验证一次显式使用 |
| MCP | 用项目 TOML 中的命令、路径和参数启动服务。Python MCP 客户端只发现 `get_context` 和 `recheck_context`，读 Q196 后复查一致，Q999 为错误且无上下文。展开原文时核对路径、标题与段落 |
| 两种数据源 | 用自定义维修字段映射和两个岗位跨进程接手，保修条件改变后改为核对报价。回环 HTTPS 服务使用本地测试证书，企业 CA、域名、授权和版本变更分别验证。错误凭据、证书不可信或主机名不符时拒绝读取 |
| SDK | [礼品卡示例](../../examples/context_handoff.py)跨进程受理、核销、复核，改查余额账本。重复确认只记一次。完整回放的 50 条记录与[逐单结果](../testing/v0.6/replay.json)一致 |

随附只读配置仅允许 Q196、Q112。Q503 在单独的 25 单模拟流程中应暂停，在这个配置里不可见。两套输入用途不同。命令行拒绝码按 Python 子进程记录，外层终端可能转换为通用失败码。

## 回归与未通过项

从 Git 导出干净的程序版本，在 Windows x64、Python 3.12.10 上运行。以下通过项均退出 0。

- `python -m coverage run -m pytest -p no:cacheprovider -q tests research/context_assembly` 共 **873 项通过**。Starlette 测试客户端对 HTTPX 有一条弃用警告。启用分支统计，限定服务端、Python SDK、接入套件及相关示例和验证模块，覆盖率 92.7%。只计本次主进程实际记录的模块，不能据此推断子进程和整个仓库的覆盖率。
- `python -m ruff check .`、新套件与打包脚本的 `pyright --level error`、Python 编译和源码包、wheel 构建通过。JavaScript SDK 构建、类型检查及 6 项测试通过。源码版 `starter` 依赖仓库工作目录，请保留克隆目录。单装 SDK 的 wheel 不提供这组命令。
- 首次全量回归有 1 项失败。原 CI 编译命令被改写，破坏了已有的工作流断言。[修复](https://github.com/liiider/Agent-Growth-Layer/commit/f893ba6)保留原检查并单独检查套件。上述 873 项是修复后的完整重跑。
- Windows 压缩包在中文和空格目录解压。包内清单 1,319 项校验一致。使用内置解释器运行 `demo.cmd --quiet`、CLI 和 MCP，通过模拟演练。Edge 离线页面检查覆盖 320 至 1440 像素宽度和 A4 打印。
- `docker compose config --quiet` 通过。Docker 守护进程不可用，未验证容器启动。没有验证 macOS、Linux 客户端、任意 Agent 自动触发、生产身份系统、并发容量或企业净收益。发布包未做代码签名。

## 用 Windows x64 重新构建

在源码仓库根目录使用 Python 3.12 x64 和全新的输出目录。从 [Python 官方发布页](https://www.python.org/downloads/release/python-31210/) 获取 Windows embeddable package (64-bit)，以下示例将原始 ZIP 放在 `data/`。打包脚本会核对其 SHA-256。用受信任的软件源或已审核的离线 wheel 缓存安装依赖。

```powershell
python -m pip install --no-compile --ignore-installed --target data/starter-vendor ".[mcp]"
python -m scripts.package_starter --vendor data/starter-vendor --embed data/python-3.12.10-embed-amd64.zip --output dist/AGL-Starter-win-x64.zip
Get-FileHash -Algorithm SHA256 .\dist\AGL-Starter-win-x64.zip
```

[打包脚本](../../scripts/package_starter.py)按文件清单装入公开工单，核对示例和依赖安装记录，跳过开发工具。脚本拒绝覆盖已有 ZIP。重建时依赖版本、时间戳可变化，校验下载包使用发布页的 `SHA256SUMS.txt`，校验展开文件使用包内同名清单。
