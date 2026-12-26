"""Build one writer or reader input from fictional, currently authorized records."""

import hashlib
import json
from functools import cache

from . import shop
from .kernel import Row

MODEL = "gpt-6.2-sol"
READER = """只使用下列虚构柜台资料。禁用工具、文件、外部信息与其它会话。只返回一行 JSON。
按本业务字母和条款序号从小到大，选择首条适用依据。@后是版本。遇例外跳过该条，停用则原地暂停。
队列只认所选版本下两位不同员工独立核实过的一致结案。历史状态仅作记录，本单要重看当前事实。
答复字段为 tool、source、action、desk。受理员用 open，复核员用 sign，source 写完整条款含版本，
action 和 desk 分别逐字抄处理方式与队列。若停用或资料不足，用 hold，action 为暂停，desk 为空串。
停用写所命中依据。完全无法判断时 source 也为空串。不得猜队列。没有理由或其它文字。"""
WRITER = """只按下列虚构制度整理条件。不能查工具、文件、其它会话或输出代码。只返回一个 JSON 对象。
每个给出的完整条款编号（含@版本）作为键，值为两个字符串数组 [适用模式列表,排除模式列表]。
按每个业务所列的字段顺序，每个模式为等长字符串。1 是真，0 是假，- 是不要求。
模式内所有要求必须同时成立。命中任一适用模式且未命中任何排除模式，该条才适用。没有排除时用空数组。
只编写本条自身的条件。优先级由外部处理，无需排除更早条款。剩余情况写全 - 的一个模式。
即使渠道停用也保留条件。不得省略条款或增加解释。例子（两个字段） {"X1@1":[["1-"],["-1"]]}。"""


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def compact(data: object) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def writer(epoch: int) -> str:
    parts = [WRITER]
    for topic, record in shop.topics().items():
        parts.append(record["name"] + "。顺序为 " + "、".join(record["fields"]))
        for row in shop.current(topic, epoch):
            if row["source"].endswith("@" + str(epoch)):
                parts.append(row["source"] + " " + row["condition"])
    return "\n".join(parts)


def query(q: Row) -> str:
    topic = q["topic"]
    info = shop.topics()[topic]
    fields = zip(info["fields"], q["bits"], strict=True)
    facts = "，".join(k + ("=是" if v == "1" else "=否") for k, v in fields)
    return f"{topic} {info['name']}。{info['question']} 岗位={q['role']}。本单 {facts}。"


@cache
def documents(topic: str, epoch: int) -> dict[str, str]:
    data = shop.topics()[topic]
    board = shop.current(topic, epoch)
    docs = {}
    for row in board:
        source = row["source"]
        status = "停用" if row["paused"] else "生效"
        text = f"{source} {data['name']} {status}。{row['condition']}处理={row['action']}。"
        for r in shop.confirmations(board):
            if r["source"] == source:
                text += f" 已核实 {r['id']} 员工={r['operator']}"
                text += f" 状态={r['bits']} 队列={r['desk']}。"
        docs[source] = text
    return docs


def reader(q: Row, epoch: int, arm: str, hits: list[str]) -> str:
    docs = documents(q["topic"], epoch) if arm != "N" else {}
    if arm == "M":
        if len(set(hits)) != len(hits) or not 1 <= len(hits) <= 3 or not set(hits) <= docs.keys():
            raise ValueError("Wrong scope or stale result.")
        body = [docs[key] for key in sorted(hits)]
    elif arm == "F":
        body = [d for k in shop.topics() for d in documents(k, epoch).values()]
    elif arm == "I":
        body = list(docs.values())
    elif arm == "N":
        body = []
    else:
        raise ValueError("Unknown arm.")
    return "\n".join([READER, *body, query(q)])


def key(q: Row, epoch: int) -> str:
    return f"{epoch}-{q['id']}"
