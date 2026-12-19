# 逐组短答与独立计分

[主要结论](answers.md) · [固定评估](answers-plan.md) · [复算](reproduce.md)

公开 JSON 只含位置或摘要、计数和时间。以下链接指向对应公开记录。用[本机核对程序](../../../scripts/value/local_answers.py)从每批固定输入重建提示，逐项比对请求、答复摘要、token 与时间，并由另一套英文词项提取代码重算精确匹配与最佳别名的词项重合。已核对首批 2,500 次、统一缩短 1,700 次、动态预算 2,500 次、同量补证 1,500 次。本机原始回答与原文不随仓库分发。

正确数按题，F1 取逐题均值。未答包括规范化后为空或 UNKNOWN 的输出。截断表示触及生成上限。两种情况可能重叠。输入输出都是模型报告的 token 数，时间是该组所有独立请求的墙钟秒数之和。

## 相同信息与变化来源

前三个计数分别表示片段与顺序完全相同、只改变次序、内容有变化。之后是修复与新错对数。两边都有指参考短语规范化后能在两组各至少一个节选里连续出现。仅后有、仅前有同理。不在任一侧及判断题未列。最后一列只看配对中答错一边是否触及生成上限。这些列相互重叠。短语出现不能证明模型使用了对应来源。

| 批次 | 变化 | 相同 / 顺序 / 内容 | 修复 / 新错 | 仅换序 | 两边都有 | 仅后有 | 仅前有 | 错答截断 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 首批 HotpotQA | S → T | 4 / 23 / 73 | 2 / 5 | 1 / 1 | 1 / 4 | 0 / 0 | 0 / 0 | 0 / 1 |
| 首批 2Wiki | S → T | 1 / 5 / 94 | 8 / 3 | 1 / 0 | 4 / 3 | 0 / 0 | 0 / 0 | 1 / 1 |
| 首批 MuSiQue | S → T | 2 / 14 / 84 | 4 / 3 | 0 / 0 | 3 / 2 | 1 / 0 | 0 / 1 | 0 / 0 |
| 首批 LoCoMo | S → T | 0 / 0 / 100 | 6 / 4 | 0 / 0 | 3 / 2 | 3 / 0 | 0 / 0 | 0 / 0 |
| 首批 LongMemEval-S | S → T | 8 / 13 / 79 | 0 / 2 | 0 / 0 | 0 / 2 | 0 / 0 | 0 / 0 | 0 / 0 |
| 同量 2Wiki | V → M | 85 / 99 / 216 | 19 / 17 | 2 / 7 | 13 / 14 | 2 / 0 | 0 / 0 | 1 / 3 |
| 同量 2Wiki | S → M | 10 / 88 / 302 | 30 / 22 | 4 / 5 | 17 / 20 | 9 / 0 | 0 / 0 | 5 / 5 |
| 同量 MuSiQue | V → M | 14 / 31 / 55 | 0 / 3 | 0 / 2 | 0 / 2 | 0 / 0 | 0 / 1 | 0 / 0 |
| 同量 MuSiQue | S → M | 4 / 19 / 77 | 4 / 1 | 0 / 1 | 2 / 1 | 1 / 0 | 0 / 0 | 0 / 0 |

## 首批五种资料来源

| 来源 | 组 | 题数 | 正确 | F1 % | 未答 | 截断 | 输入 | 输出 | 模型秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [HotpotQA](hotpotqa-answers.json) | A | 100 | 8 | 9.79 | 79 | 1 | 9192 | 253 | 114.635 |
| [HotpotQA](hotpotqa-answers.json) | R | 100 | 40 | 47.32 | 7 | 4 | 64452 | 551 | 769.538 |
| [HotpotQA](hotpotqa-answers.json) | S | 100 | 54 | 58.90 | 3 | 4 | 66139 | 540 | 790.007 |
| [HotpotQA](hotpotqa-answers.json) | P | 100 | 51 | 58.09 | 5 | 2 | 64362 | 499 | 771.469 |
| [HotpotQA](hotpotqa-answers.json) | T | 100 | 51 | 58.16 | 4 | 4 | 63693 | 546 | 758.715 |
| [2Wiki](2wikimultihopqa-answers.json) | A | 100 | 3 | 3.00 | 94 | 0 | 8813 | 206 | 106.473 |
| [2Wiki](2wikimultihopqa-answers.json) | R | 100 | 20 | 28.56 | 20 | 12 | 57797 | 757 | 692.629 |
| [2Wiki](2wikimultihopqa-answers.json) | S | 100 | 28 | 35.21 | 14 | 16 | 61486 | 887 | 749.081 |
| [2Wiki](2wikimultihopqa-answers.json) | P | 100 | 36 | 41.46 | 11 | 13 | 61652 | 796 | 743.556 |
| [2Wiki](2wikimultihopqa-answers.json) | T | 100 | 33 | 38.77 | 12 | 16 | 60968 | 885 | 739.646 |
| [MuSiQue](musique-answers.json) | A | 100 | 0 | 0.00 | 100 | 0 | 9247 | 200 | 109.615 |
| [MuSiQue](musique-answers.json) | R | 100 | 15 | 20.41 | 33 | 6 | 63893 | 551 | 742.006 |
| [MuSiQue](musique-answers.json) | S | 100 | 18 | 24.22 | 33 | 4 | 69677 | 518 | 809.470 |
| [MuSiQue](musique-answers.json) | P | 100 | 20 | 27.33 | 38 | 3 | 70167 | 486 | 813.435 |
| [MuSiQue](musique-answers.json) | T | 100 | 19 | 27.09 | 35 | 3 | 69559 | 483 | 803.919 |
| [LoCoMo](locomo-answers.json) | A | 100 | 0 | 0.00 | 100 | 0 | 8338 | 200 | 101.716 |
| [LoCoMo](locomo-answers.json) | R | 100 | 17 | 31.15 | 32 | 1 | 24599 | 522 | 296.163 |
| [LoCoMo](locomo-answers.json) | S | 100 | 22 | 36.38 | 23 | 1 | 26143 | 571 | 316.352 |
| [LoCoMo](locomo-answers.json) | P | 100 | 19 | 36.58 | 20 | 1 | 28097 | 562 | 336.883 |
| [LoCoMo](locomo-answers.json) | T | 100 | 24 | 41.22 | 18 | 2 | 28343 | 611 | 343.912 |
| [LongMemEval-S](longmemeval-answers.json) | A | 100 | 0 | 0.00 | 99 | 0 | 8884 | 201 | 105.234 |
| [LongMemEval-S](longmemeval-answers.json) | R | 100 | 21 | 28.98 | 42 | 0 | 73031 | 358 | 834.862 |
| [LongMemEval-S](longmemeval-answers.json) | S | 100 | 22 | 29.44 | 46 | 1 | 72977 | 364 | 833.902 |
| [LongMemEval-S](longmemeval-answers.json) | P | 100 | 21 | 28.33 | 44 | 1 | 73452 | 390 | 842.011 |
| [LongMemEval-S](longmemeval-answers.json) | T | 100 | 20 | 28.19 | 43 | 0 | 73426 | 387 | 840.475 |

## 统一缩短，限实际采用的 340 题

五组按相同题目配对。LongMemEval-S 的 100 题均未采用，新增调用为零。重新生成 T 的 340 项与同提示的首批 T 完全一致。被保留的旧回答仅在[全量比较](answers.md)计入，不算新的模型调用。

| 来源 | 组 | 题数 | 正确 | F1 % | 未答 | 截断 | 输入 | 输出 | 模型秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [HotpotQA](hotpotqa-cost.json) | B | 80 | 44 | 59.13 | 2 | 3 | 52642 | 416 | 610.053 |
| [HotpotQA](hotpotqa-cost.json) | L | 80 | 41 | 58.57 | 2 | 1 | 43484 | 390 | 502.620 |
| [HotpotQA](hotpotqa-cost.json) | I | 80 | 44 | 61.72 | 4 | 1 | 42139 | 367 | 483.858 |
| [HotpotQA](hotpotqa-cost.json) | D | 80 | 41 | 57.11 | 5 | 1 | 42395 | 382 | 489.165 |
| [HotpotQA](hotpotqa-cost.json) | T | 80 | 40 | 56.96 | 3 | 3 | 51348 | 422 | 594.344 |
| [2Wiki](2wikimultihopqa-cost.json) | B | 100 | 28 | 35.21 | 14 | 16 | 61486 | 887 | 727.418 |
| [2Wiki](2wikimultihopqa-cost.json) | L | 100 | 28 | 33.09 | 15 | 10 | 46291 | 723 | 545.468 |
| [2Wiki](2wikimultihopqa-cost.json) | I | 100 | 34 | 39.72 | 12 | 13 | 47630 | 814 | 565.210 |
| [2Wiki](2wikimultihopqa-cost.json) | D | 100 | 31 | 36.64 | 12 | 14 | 47375 | 825 | 563.297 |
| [2Wiki](2wikimultihopqa-cost.json) | T | 100 | 33 | 38.77 | 12 | 16 | 60968 | 885 | 721.912 |
| [MuSiQue](musique-cost.json) | B | 60 | 11 | 24.02 | 21 | 3 | 41137 | 315 | 509.652 |
| [MuSiQue](musique-cost.json) | L | 60 | 12 | 26.63 | 21 | 3 | 33671 | 322 | 422.838 |
| [MuSiQue](musique-cost.json) | I | 60 | 13 | 29.90 | 20 | 4 | 34202 | 362 | 428.766 |
| [MuSiQue](musique-cost.json) | D | 60 | 12 | 29.18 | 19 | 5 | 34246 | 382 | 435.499 |
| [MuSiQue](musique-cost.json) | T | 60 | 12 | 28.79 | 20 | 3 | 41728 | 315 | 522.806 |
| [LoCoMo](locomo-cost.json) | B | 100 | 22 | 36.38 | 23 | 1 | 26143 | 571 | 332.890 |
| [LoCoMo](locomo-cost.json) | L | 100 | 20 | 34.70 | 30 | 3 | 22587 | 564 | 293.901 |
| [LoCoMo](locomo-cost.json) | I | 100 | 19 | 34.77 | 23 | 2 | 24542 | 568 | 318.506 |
| [LoCoMo](locomo-cost.json) | D | 100 | 21 | 36.22 | 20 | 1 | 24359 | 570 | 316.479 |
| [LoCoMo](locomo-cost.json) | T | 100 | 24 | 41.22 | 18 | 2 | 28343 | 611 | 367.352 |

## 按本单决定长度

| 来源 | 组 | 题数 | 正确 | F1 % | 未答 | 截断 | 输入 | 输出 | 模型秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [HotpotQA](hotpotqa-adaptive.json) | B | 100 | 55 | 71.23 | 5 | 4 | 65073 | 593 | 783.079 |
| [HotpotQA](hotpotqa-adaptive.json) | H | 100 | 52 | 69.47 | 4 | 4 | 60647 | 624 | 724.096 |
| [HotpotQA](hotpotqa-adaptive.json) | L | 100 | 52 | 67.98 | 5 | 5 | 49666 | 616 | 603.172 |
| [HotpotQA](hotpotqa-adaptive.json) | I | 100 | 54 | 69.93 | 3 | 5 | 48797 | 616 | 587.533 |
| [HotpotQA](hotpotqa-adaptive.json) | D | 100 | 53 | 69.01 | 4 | 3 | 48553 | 551 | 586.995 |
| [2Wiki](2wikimultihopqa-adaptive.json) | B | 100 | 24 | 33.40 | 17 | 17 | 58769 | 906 | 726.319 |
| [2Wiki](2wikimultihopqa-adaptive.json) | H | 100 | 24 | 35.06 | 16 | 13 | 44640 | 819 | 550.475 |
| [2Wiki](2wikimultihopqa-adaptive.json) | L | 100 | 22 | 30.47 | 25 | 9 | 32521 | 713 | 407.727 |
| [2Wiki](2wikimultihopqa-adaptive.json) | I | 100 | 23 | 33.95 | 16 | 9 | 33653 | 741 | 421.472 |
| [2Wiki](2wikimultihopqa-adaptive.json) | D | 100 | 24 | 35.43 | 14 | 13 | 34193 | 864 | 433.645 |
| [MuSiQue](musique-adaptive.json) | B | 100 | 13 | 20.88 | 28 | 2 | 68576 | 484 | 863.044 |
| [MuSiQue](musique-adaptive.json) | H | 100 | 13 | 20.66 | 29 | 1 | 67346 | 476 | 848.065 |
| [MuSiQue](musique-adaptive.json) | L | 100 | 16 | 23.07 | 35 | 4 | 49716 | 520 | 630.449 |
| [MuSiQue](musique-adaptive.json) | I | 100 | 19 | 26.23 | 33 | 5 | 49651 | 557 | 632.572 |
| [MuSiQue](musique-adaptive.json) | D | 100 | 16 | 24.96 | 32 | 7 | 49401 | 596 | 638.004 |
| [LoCoMo](locomo-adaptive.json) | B | 100 | 17 | 32.68 | 23 | 1 | 26321 | 542 | 343.463 |
| [LoCoMo](locomo-adaptive.json) | H | 100 | 17 | 32.54 | 23 | 1 | 24415 | 552 | 316.567 |
| [LoCoMo](locomo-adaptive.json) | L | 100 | 15 | 31.58 | 25 | 2 | 21064 | 547 | 277.485 |
| [LoCoMo](locomo-adaptive.json) | I | 100 | 16 | 34.63 | 20 | 2 | 22616 | 570 | 296.971 |
| [LoCoMo](locomo-adaptive.json) | D | 100 | 18 | 34.30 | 19 | 4 | 22812 | 658 | 307.388 |
| [LongMemEval-S](longmemeval-adaptive.json) | B | 100 | 14 | 21.51 | 38 | 1 | 74089 | 360 | 895.322 |
| [LongMemEval-S](longmemeval-adaptive.json) | H | 100 | 14 | 21.10 | 40 | 1 | 54674 | 357 | 659.313 |
| [LongMemEval-S](longmemeval-adaptive.json) | L | 100 | 14 | 21.59 | 37 | 1 | 68647 | 361 | 832.156 |
| [LongMemEval-S](longmemeval-adaptive.json) | I | 100 | 15 | 20.10 | 46 | 1 | 68590 | 342 | 830.132 |
| [LongMemEval-S](longmemeval-adaptive.json) | D | 100 | 15 | 22.59 | 38 | 1 | 68686 | 360 | 836.338 |

## 同量补证

| 来源 | 组 | 题数 | 正确 | F1 % | 未答 | 截断 | 输入 | 输出 | 模型秒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [2Wiki](2wikimultihopqa-effect.json) | S | 400 | 117 | 38.17 | 54 | 64 | 231756 | 3575 | 2784.546 |
| [2Wiki](2wikimultihopqa-effect.json) | V | 400 | 123 | 39.33 | 51 | 65 | 232828 | 3685 | 2793.732 |
| [2Wiki](2wikimultihopqa-effect.json) | M | 400 | 125 | 39.78 | 50 | 72 | 236181 | 3867 | 2845.927 |
| [MuSiQue](musique-effect.json) | S | 100 | 12 | 19.44 | 38 | 4 | 68192 | 542 | 788.574 |
| [MuSiQue](musique-effect.json) | V | 100 | 18 | 25.82 | 40 | 5 | 68245 | 530 | 788.032 |
| [MuSiQue](musique-effect.json) | M | 100 | 15 | 22.73 | 41 | 6 | 68937 | 563 | 800.235 |
