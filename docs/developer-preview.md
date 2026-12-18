# V0.5 本地开发者试用

目标是让项目记住一次有证据的纠正，在下一次同类任务中找回已审核的版本，并能查清它是否真的被使用。先看[验收结果与已知限制](testing/v0.5/README.md)。建议从没有敏感资料的试用项目开始。

## 1. 安装和绑定

使用 Python 3.11 或更新版本。在仓库根目录的独立虚拟环境里安装。仅需 CLI 或嵌入式 Python 时用 `python -m pip install .`。需要 MCP 时执行以下命令。

```powershell
python -m pip install ".[mcp]"
agl --version
```

也可以先运行 `python -m pip install -e ".[dev]"` 和 `python -m build`。构建生成 wheel 和源码包。解压源码包后可以运行其中的 `examples/embedded_growth.py`，完整回归测试需要仓库里的夹具、脚本和评测记录。将 wheel 与依赖 wheel 放进本地目录，另一环境就可以离线安装。确保目录里的依赖适用于目标平台与 Python 版本。

```powershell
python -m pip install --no-index --find-links .\wheelhouse "agent-growth-layer[mcp]==0.5.0"
```

切换到**目标项目根目录**。以下 PowerShell 示例创建一个空白试用项目。真实接入时直接进入项目目录即可。在同一个终端中依次执行各段。

```powershell
$trial = New-Item -ItemType Directory -Path ("data/preview-" + [guid]::NewGuid().ToString("N"))
Set-Location -LiteralPath $trial.FullName
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
agl init
agl status
agl doctor
agl skill install
```

- 默认范围为 `codex / software_engineering / code_change`。其他项目可以在首次初始化时传 `--agent-id`、`--domain`、`--intent`。目录、文件系统标识、项目 ID、范围和数据库互相校验。CLI 从当前目录启动，不向父目录查找。
- 数据保存在 `.agl/growth.db`，声明在 `.agl/project.json`。初始化只创建新目录，拒绝覆盖。不要提交本地数据库、原始输出、密钥或用户资料。不要交换两个项目的数据库。移动项目或重建原目录会影响绑定，当前版本没有自动迁移绑定的功能。
- 新项目可用 `agl init --retrieval-strategy bm25` 选择全文排序。已有绑定仅调整配置中的 `retrieval_strategy`、`retrieval_limit`、`prompt_budget`，随后运行 `agl doctor` 并重启 MCP。默认值分别为 `recency`、10、2048。可用 `agl index rebuild` 从业务表重建投影。缺少 FTS5 时恢复 `recency`。
- 这里的隔离防止项目错绑。拥有文件写权限或任意命令执行权限的进程仍可访问本机数据。仅在可信环境使用，维护命令留给项目维护者。

## 2. 任务前后

以下记录为演示夹具。它刻意报告一次没有执行的测试，不会启动真实测试。真实任务要由宿主执行项目约定命令，保留退出码、失败说明和可追溯的输出。宿主决定是否采用指导。只把实际提供给任务的规则写入 `injected_rules`。确定没有提供时传空数组，不清楚时省略此字段。

```powershell
$guide = agl guide --task-id change-a --run-id run-a --message "Check a patch" --risk-level medium | ConvertFrom-Json
$guide.prompt
$guide.rules
$record = @{
    task_id = "change-a"
    run_id = "run-a"
    guidance_id = $guide.id
    injected_rules = @()
    user_input = "Summarize verification"
    agent_output = "Fixture. The requested suite was not run."
    result_status = "corrected"
    feedback = "Give the test command, exit code and failure details before delivery."
} | ConvertTo-Json -Depth 8 | agl learn | ConvertFrom-Json
$record
agl experiences
agl experiences $record.experience_id
agl evidence run run-a
```

`extraction_status` 为 `succeeded` 后才使用 `cognition_ids`。学习只创建候选。实际回复可能成为候选文本，提交前务必脱敏。写入时每个事件使用独立的 `event_id`。同一个运行中的指导和经验各自可以用 `run_id` 幂等重试。重试保持原参数，新尝试使用新的运行 ID。

并发重发 `agl learn` 或 `record_experience` 时，同一事件的 `experience_id` 保持一致。先收到的响应可能仍显示 `queued` 或 `processing`。等首次提取完成后，用原参数重发即可获取最终状态和候选 ID。不要把空列表当作提取成功，也不要另建事件来重复学习。若一直未完成，请保留运行 ID 和数据库副本以便排查。重发事件不会重启已中断的提取。

事后可以追加反馈。已有经验上的反馈用于追踪与评估。要提炼可复用的纠正，应在 `learn` 时就提供 `feedback`。

```powershell
@{
    event_id = "note-a"
    experience_id = $record.experience_id
    feedback_type = "human_corrected"
    content = "Fixture. An unexecuted check cannot count as a pass."
} | ConvertTo-Json | agl feedback
```

## 3. 维护者考试和审核

下面的样本只演示接口。维护者应检查真实执行输出、反例及证据，不能把示例分数当作人的签收。项目 CLI 会强制单独审核。提供的文字检查只做字面匹配，其结果取决于样例和验收条件。

```powershell
$draft = @{
    event_id = "draft-a"
    name = "Report executed tests"
    cognition_ids = @($record.cognition_ids)
} | ConvertTo-Json -Depth 8 | agl build | ConvertFrom-Json

$exam = @{
    event_id = "exam-a"
    skill_version = $draft.version
    evaluator = "checks"
    cases = @(
        @{
            input = "Summarize the example failure"
            actual_output = "python -m pytest exited 1. One assertion failed."
            expected_behavior = @("python -m pytest", "exited 1", "assertion failed")
            forbidden_behavior = @("all tests passed")
        }
    )
} | ConvertTo-Json -Depth 8 | agl exam $draft.id | ConvertFrom-Json
$exam
agl evidence skill $draft.id --version $draft.version
```

没有输出、存在矛盾或未达标时不得批准。修改样本后换新事件 ID 复考。只有维护者核对通过且状态为 `needs_review` 时，才在试用库执行下段。真实审核用实际审核者标识并记录决定。

```powershell
if ($exam.passed -and $exam.new_status -eq "needs_review") {
    @{
        event_id = "approve-a"
        skill_version = $exam.skill_version
        exam_id = $exam.exam_id
        decision = "approve"
        reviewer = "example-fixture"
        notes = "Isolated tutorial only."
    } | ConvertTo-Json | agl review $draft.id
}
agl skills --status verified --query tests
```

## 4. 新会话、报告与撤回

从同一项目启动新会话。让宿主读取指导、完成另一项代码任务、执行约定测试并按第 2 步回传实际结果。下段仅请求指导，所以 `run-b` 会列在缺少经验的运行中。

```powershell
agl guide --task-id change-b --run-id run-b --message "Report the test results" --risk-level medium
agl evidence run run-b
agl report
@{ groups = @{ before = @("run-a"); after = @("run-b") } } | ConvertTo-Json -Depth 6 | agl report --stdin
```

报告区分收到的指导、确认注入和实际行为。缺少执行引用、未确认注入、超时和失败分列。没有可评分样本时比例为 null。[报告口径](api.md#evaluate-recorded-runs)说明如何记录人工编辑和重复错误。

在原试用终端里，维护者可按如下方式隔离演示规则。隔离后新请求不能使用它，原有证据仍可查。对旧请求重试可能返回冲突，必须开始新运行。

```powershell
agl quarantine $draft.id --version $draft.version --reviewer example-fixture --event-id hold-a
agl guide --task-id change-c --run-id run-c --message "Report the test results"
agl evidence run run-b
agl evidence skill $draft.id --version $draft.version
```

## 5. 接入 Codex

`agl skill install` 将发行包中的 [SKILL.md](../skills/agent-growth/SKILL.md) 安装到当前项目的 `.agents/skills/agent-growth/SKILL.md`。重复安装相同文件保持不变，已有不同内容时会拒绝覆盖。新会话可以明确指定 `$agent-growth`。可按 [Codex Skill 文档](https://learn.chatgpt.com/docs/build-skills)核对发现路径。

如需 MCP，在受信任项目的 `.codex/config.toml` 中合并以下示例。把两个路径改为实际的绝对路径，可用 `(Get-Command agl).Source` 查看可执行文件。不要把本机私有路径提交到公用仓库。详见 [MCP 配置](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)和[项目配置优先级](https://learn.chatgpt.com/docs/config-file/config-basic)。

```toml
[mcp_servers.agent_growth]
command = 'D:\tools\agl-env\Scripts\agl.exe'
args = ["mcp"]
cwd = 'D:\work\my-project'
```

启动宿主后检查是否发现以下工具。配置变更后重新启动。MCP 使用标准输入输出，直接从终端启动时会等待协议消息。工具调用不接受数据库路径、项目选择器或其他范围。每个项目使用单独进程。

| 工具 | 用途 |
| --- | --- |
| `get_guidance` | 提交任务 ID、运行 ID、简短消息和风险，取得指导 ID、可渲染内容及版本 |
| `record_experience` | 按真实运行记录结果、注入项、执行引用和纠正 |
| `submit_feedback` | 用独立事件追加反馈 |
| `search_skills` | 按名称和状态查询项目技能，查询结果不授予注入资格 |
| `get_evidence` | 按 `kind` 和 `id` 检查脱敏来源，技能可指定 `version` |
| `get_growth_report` | 默认最近 25 次运行或传入 `groups` 比较指定任务 |

技能指引不会自动挂载宿主钩子。没有调用工具或 SDK 的任务不会自动记账。MCP 不提供审批、隔离、切换目录或执行任意命令的工具。宿主若另有终端权限，仍须由宿主约束可用命令。

## 常见问题

| 表现 | 处理 |
| --- | --- |
| 退出码 1 | 考试未通过。检查 `failures` 和 `completed`，不得直接改状态 |
| 退出码 2 | 检查 JSON 字段、UTF-8、项目绑定和 `agl doctor`。仅在新目录首次执行 `agl init` |
| 退出码 3 | 事件内容冲突或版本失效。先查记录，再决定是否创建新运行 |
| 退出码 4 | 当前项目下找不到该对象。核对 ID 和项目根目录 |
| 退出码 5 | 检查权限和数据库占用。仅在确认是锁等待超时时原样重试 |
| 无法启动 MCP | 在实际使用的环境安装 `.[mcp]`，核对可执行文件和 `cwd` |

CLI 的正常结果为 UTF-8 JSON。MCP 进程把标准输出保留给协议消息。嵌入式用法见[独立示例](../examples/embedded_growth.py)，旧服务库按[升级步骤](quickstart.md#upgrading-an-existing-database)先在副本验证。
