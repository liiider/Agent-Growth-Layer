# 公开数据集检索测试

检验一次纠正能否帮助新任务，请使用[成长评测 V2.1.1](PROTOCOL.md)。可查看[独立盲审](review/README.md)和[公允性审计](FAIRNESS.md)。[首版中文成长测试](GROWTH.md)和[双向跨模型对照](TRANSFER.md)保留为探索性测试。

[查看 Qwen 和 Gemma 的公开题校准结果](results/v2.1.1/README.md)。两款模型平均正确率提高，整条规则稳定通过均为 0/12。保留集尚未启用。

这套工具为 AGL 的检索改动提供固定对照。用 Python 3.11 及以上版本和支持 FTS5 的 SQLite，在仓库根目录运行。默认读取本地文件，索引只放在内存里，不访问 AGL 数据库，也不调用模型。

## 运行

```powershell
# 首次准备缺失文件并跑每套的前 10 题。已有数据时无需 --download
python -m benchmark --download

# 快速回归，或只测一套
python -m benchmark
python -m benchmark --dataset musique --limit 50

# 全量运行并保存逐题 JSON，输出路径必须尚不存在
python -m benchmark --full --output data/benchmarks/run-001.json
```

只准备一套可使用 `--dataset locomo --download`。可选值见下表。每次读取前校验 [sources.json](sources.json) 中的 SHA-256。下载只写入缺失且校验通过的文件，已有文件不匹配时停止。上游变更后先核对新版本再更新清单。8 个源文件共 323,158,530 字节，保存在被 Git 和 Docker 忽略的 `data/benchmarks/`。全量加载 LongMemEval-S 需要额外内存，`--limit` 只限制评测题数，不缩小原始文件或共享语料库。

## 数据与题型

| 参数 | 原题数 | 一次检索的范围 | 任务示例（概述） |
|---|---:|---|---|
| `hotpotqa` | 1,000 | 9,811 条百科段落 | 从电影查演员，再查其代表角色。包含桥接与比较题。 |
| `2wikimultihopqa` | 1,000 | 6,119 条百科段落 | 先定位人物的亲属再查日期，或分别查找两条关系链做比较。 |
| `musique` | 1,000 | 11,656 条百科段落 | 组合 2 至 4 步事实。先确定被比较的球员，再查签约时间。 |
| `locomo` | 1,986 | 10 组长对话，各自独立，共 272 次会话、5,882 轮发言 | 找出某人何时参加活动，或综合早先几次聊天还原事件。 |
| `longmemeval` | 500 | 每题独立的用户与助手历史，以会话为检索单位 | 个人偏好、助手建议、时间顺序、跨会话事实以及信息更新。 |

三套多跳题采用 [SAG2 指定的数据版本](https://github.com/Zleap-AI/SAG-Benchmark/blob/main/sag2/dataset/README.md)，来自 [HippoRAG 2 固定修订](https://huggingface.co/datasets/osunlp/HippoRAG_2/tree/5ec05b38deecc3318bb432c69865959c56058990)。按标题与完整段落对齐证据，HotpotQA 直接拼接句子，2Wiki 用空格连接，MuSiQue 按支持标记选段。检索范围是整套语料，不能只查题目自带的小候选集。

两套记忆题使用 [SAG-Mem 指定的原始文件及校验值](https://github.com/Zleap-AI/SAG-Mem-Benchmark#datasets)，也是 [Mem0 评测工程](https://github.com/mem0ai/memory-benchmarks)覆盖的数据集。这里统计完整文件，不复用其他项目的抽样数量。上游说明见 [LoCoMo](https://github.com/snap-research/LoCoMo)、[LongMemEval](https://github.com/xiaowu0162/LongMemEval) 和 [清洗版数据](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned)。第三方数据使用与分发遵循各自上游条款。仓库只维护工具和来源清单，不打包原始语料。

## 本地基线与复核

SQLite 3.49.1，`sqlite-fts5-bm25-v1`。对英文问题分词、去掉常见功能词，最多取 48 个不同词项做 OR 查询。按 BM25 排序，同分按文档位置。LoCoMo 仅索引说话人与文本，LongMemEval 仅索引角色与消息正文，相同会话 ID 的重复正文只计一次。答案、证据 ID、支持标记、含答案提示的会话 ID 和图片均不进入检索。

| 数据集 | 计分题数 | Recall@5 | Recall@10 | 全部证据进入前 5 |
|---|---:|---:|---:|---:|
| HotpotQA | 1,000 | 73.40% | 86.90% | 50.70% |
| 2WikiMultiHopQA | 1,000 | 66.33% | 71.03% | 33.30% |
| MuSiQue | 1,000 | 45.68% | 52.89% | 10.40% |
| LoCoMo | 1,527 | 48.60% | 56.02% | 44.79% |
| LongMemEval-S | 470 | 91.71% | 95.57% | 83.62% |

- Recall@K 为逐题的命中证据数除以该题全部标注证据数，再取题均值。`all@K` 为前 K 条找齐全部证据的题目比例。各套检索单位和范围不同，分别报告，不算跨数据集总分。
- 共 5,486 题，4,997 题计分。LoCoMo 的 446 道第 5 类对抗题、4 道无证据题、9 道证据 ID 无法完整对应的题目单列。LongMemEval 的 30 道 `_abs` 拒答题单列。保留原始文件和跳过原因，不改标注，也不按成功计入。此处不评价拒答能力。
- JSON 包含文件摘要、SQLite 版本、限制、每套的 `by_category` 和 `cases`。按题目 ID 查失败案例。`gold` 和 `ranked` 是各自检索范围内从 0 开始的文档位置。LoCoMo 的题目 ID 为样本 ID 加冒号与从 0 开始的题号。
- 本地对照仅衡量英文证据检索。它没有复现 SAG2 的模型重排、SAG-Mem 或 Mem0 的答案评判，也没有调用 AGL 的技能选择。不能据此推断 Agent 重复错误率、审核可靠性或中文规则召回。

## 用于后续 AGL 对照

在同一批数据上用 `evaluate(batches(root, name), limit=None, retrieve=your_search)` 替换检索器。先调用 `verify(root, name)` 校验文件。`your_search(docs, queries)` 每批接收纯文本列表和问题列表，按问题顺序返回文档位置列表，每题最多计前 10 个不同位置。不得跨批复用上一个用户的索引。可直接与 [retrieval.py](retrieval.py) 中的 `search` 对照。

优先观察 MuSiQue 的四跳题和 2Wiki 的桥接比较题。另用项目自有的[行为验证计划](../docs/testing/user-value-validation-plan.md)检查技能适用性、风险隔离和实际任务表现。单元测试使用本地构造的小样本，无需下载数据。

```powershell
python -m pytest tests/test_public_benchmark.py
```
