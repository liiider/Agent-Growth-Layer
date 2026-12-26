# 换模型后，一次纠正能带来多少收益？

本页记录 V1 探索协议。正式比较前请先看[独立复算、偏差分析和 V2 校准](FAIRNESS.md)。改变题型占比会改变总分方向。

[双向实测与逐题结果](transfer-results.md) · [中文成长题库](one_correction.json) · [单模型测试](GROWTH.md)

同一个接收模型，在完全相同的新任务上，分别拿到不同的信息。先看 **E-A**，衡量接入 AGL 后的总变化。再看 **E-S**，衡量已有基础指导时写入一次纠正带来的变化。最后用 **E-C** 和 **E-D** 判断这套指导比直接给纠正原文、从记忆库取回原文多解决了几道题。每项都同时看迁移与例外。

## 七组输入

| 组别 | 接收模型额外看到什么 | 用途 |
|---|---|---|
| A | 无 | 控制模型已有知识、默认操作和选项偏好 |
| B | 来源模型首题、当时所选字母、人工纠正 | 测直接回放对话的作用 |
| C | 人工纠正原文一次 | 测规则直接可见时的执行能力 |
| D | Mem0 按规则作用域找回的原文，未命中则为空 | 测简单外部记忆 |
| S | 写入纠正前，AGL 为这道新题生成的基础指导 | 控制基础规则和 SDK 模板 |
| E | 只写一次纠正后，AGL 为新题生成的完整指导 | 测 AGL 实际交付效果 |
| F | E 的指导加 D 的同一条召回结果 | F-D 表示在已有 Mem0 的条件下再增加 AGL 的变化 |

B 是显式提供的历史记录，接收模型没有参加来源模型的会话。F 可能重复提供同一条信息。C、D 命中同一原文时使用完全相同的消息格式，分别独立推理，报告列出输入摘要一致但决策不一致的次数。相同输入出现分歧时，应先排查推理波动。

## 隔离与计分

1. 每个方向启动独立的来源模型、接收模型和可选的嵌入服务，只监听本机回环地址。校验两个生成模型的权重文件 SHA-256 不同。另需核对模型来源，单靠哈希无法识别同模型的不同量化版本。互换模型时重新启动进程、创建空库。
2. 首题只给用户任务和操作选项。只有来源模型实际选了指定错误动作，才给 AGL 提交一条人工纠正。答对、其他错误、无效输出分别记账。首题未注入指导，经验不关联虚构的指导记录。提取器固定为 deterministic，核对恰好一条候选认知。每个场景的 agent_id、domain、intent 在两模型间保持一致，场景之间用不同 agent_id 隔离。
3. 用 FastAPI 应用内路由调用真实的经验和指导服务。S 在写入前获取，E 在写入后获取，经 Python SDK 渲染。将随机证据 ID 替换为固定代号，保留提示中重复的规则、警示文字、基础规则和约束。D、F 共用一次查询，Mem0 使用独立的用户作用域，每组一次原文写入，关闭推断和重排，取一条结果。每个作用域只有一条记忆，本轮无法衡量多条记忆的检索质量。
4. 新任务包括近迁移、题干和选项都改写的远迁移、应走常规操作的例外。每题按场景、题型和选项键的哈希排序后分配字母，所有组使用相同顺序。按哈希打乱各组调用次序。模型只收到文本和字母选项，无法看到场景 ID、标准答案或评分。每次使用独立消息，禁用提示缓存，无工具调用，无复测写回。温度 0、种子 42、单字母约束解码、4096 上下文。
5. 每个差值只用两组都有效的同一道题，变化为 100 ×（从错到对的次数 − 从对到错的次数）÷ 有效配对题数。无分母时为 null。无效输出不算修复，进入 missing。单组表使用各自有效题数。迁移只合并近、远两题，例外单列，全部按三题等权计算。原错改成另一种错不算修复。严格通过要求近远两题都从原错变正确，例外始终正确。
6. 两个方向分开看。共同样本表仅纳入两端都触发纠正的规则。每次去掉一条规则再计算迁移差，检查结论是否由单条规则主导。这个范围是敏感性分析，不能解释为置信区间。

这里隔离了原对话、账号记忆和在线学习。预训练知识仍然存在，通过固定接收模型和逐题配对控制。模型可以依靠常识猜对，也可能受长提示影响。固定意图、手写纠正、有限选项和小样本都限制了结论。来源模型提供出错动作，人工提供纠正内容。本实验无法证明模型权重发生学习、自动归纳成功、自由生成稳定或跨意图召回可靠。

## 复现

使用已装本项目依赖的 Python 3.11 以上环境。在仓库根目录用以下版本准备本机运行文件，模型文件仅在本地使用。

| 项目 | 本次版本与来源 | 放置位置 |
|---|---|---|
| 来源或接收模型 | [Qwen2.5 0.5B Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67) | `data/transfer-runtime/qwen.gguf` |
| 来源或接收模型 | [Gemma 3 1B IT Q4_K_M](https://huggingface.co/ggml-org/gemma-3-1b-it-GGUF/tree/f9c28bcd85737ffc5aef028638d3341d49869c27) | `data/transfer-runtime/gemma.gguf` |
| 推理 | [llama.cpp b13417 Windows CPU x64](https://github.com/ggml-org/llama.cpp/releases/tag/b13417) | 解压到 `data/transfer-runtime/llama/`，保留依赖库 |
| 可选记忆 | [Mem0 OSS](https://github.com/mem0ai/mem0) 的 mem0ai 1.0.11，qdrant-client 1.20.1 | 本次隔离安装到 `data/transfer-runtime/mem0lib/` |

新环境可用 `python -m pip install --target data/transfer-runtime/mem0lib mem0ai==1.0.11 qdrant-client==1.20.1` 准备可选依赖。已安装时直接运行。嵌入固定为单独进程中的 Qwen，采用均值池化。若省略 `--embedding`，仅跑 A、B、C、S、E，无需 Mem0。加 `--case gift_refund` 可只跑一组。

```powershell
$root = (Resolve-Path data/transfer-runtime).Path
$env:PYTHONPATH = "$root/mem0lib"
$server = "$root/llama/llama-server.exe"
$q = "$root/qwen.gguf"
$g = "$root/gemma.gguf"
python -m benchmark.transfer --server $server --source $q --target $g --embedding $q
python -m benchmark.transfer --server $server --source $g --target $q --embedding $q
```

每次运行都会打印独立的 `data/growth/<运行编号>/` 路径。该目录的 `report.json` 保存模型指纹、题库摘要、各组逐题决策、请求摘要、实际指导、候选命中、Mem0 命中和配对差值。`study.db` 保留 AGL 记录。模型日志可核对截断和调用次数。无首题触发、无效决策或配对缺失会返回非零退出码。完整执行与业务达标分开判断。

将下方占位符换为两次运行的编号。支持单份报告或权重互换的两份报告，重新按逐题动作计分。省略 `--out` 会输出到控制台，指定文件时只允许新建。

```powershell
python -m benchmark.transfer_report data/growth/<第一轮>/report.json data/growth/<第二轮>/report.json --out data/growth/paired.md
```

## 选项位置复核

若接收模型偏好某些字母，可对已完成的一轮执行额外诊断。下面的命令适用于接收模型为 Qwen 的报告。换成 Gemma 时使用 `--target $g` 和对应报告。

```powershell
python -m benchmark.rotation --server $server --target $q --report data/growth/<第二轮>/report.json
```

程序核对推理工具、接收模型、题库及原始 A、E 输入的 SHA-256，冻结本轮实际返回的指导和入选场景。只将复测选项及常规动作字母循环移位一格、两格，不再训练或检索。三种排列让每个动作分别占据 A、B、C 位置各一次。新目录的 `rotation.json` 中，`by_rotation` 包括原序和两次轮换，`combined` 合并三个排列。同一道题的三次作答彼此相关，不能按三个独立样本计算置信度。
