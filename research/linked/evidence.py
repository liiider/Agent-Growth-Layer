"""Read visible work histories only. The same table resolves each reader's findings."""

from collections import defaultdict
from functools import cache
from itertools import product
from typing import Any

from research.handoff import desk, kernel, packets, shop

from .study import Row, require

OPEN = "受理员"
REVIEW = "复核员"
ROLES = (OPEN, REVIEW)
COMMON = {"客户", "业务摘要", "核实结论"}
CHANNELS = {OPEN: COMMON | {"沟通附件"}, REVIEW: COMMON | {"复核底稿"}}
FORMAL = {"人工放行", "质检通过", "商家同意", "重复已排除", "特殊批准"}
STATES = {"是": "1", "否": "0", "未知": "?", "冲突": "?"}
Group = tuple[str, ...]
Labels = list[list[Any]]


def fields(topic: str) -> list[str]:
    return shop.topics()[topic]["fields"]


def allowed(role: str, field: str) -> bool:
    return role == REVIEW if field in FORMAL else field != "客户同意" or role == OPEN


@cache
def outcomes(topic: str, version: int) -> dict[str, str]:
    rules = shop.manual(shop.current(topic, version))
    return {s: kernel.ordered(rules, s.__getitem__) for s in
            map("".join, product("01", repeat=len(fields(topic))))}


def next_step(topic: str, version: int, facts: str, role: str) -> str:
    """Return a definite clause or the first decision-relevant check in scope."""
    require(len(facts) == len(fields(topic)) and set(facts) <= set("01?"), "Bad facts")
    possible = {s: result for s, result in outcomes(topic, version).items()
                if all(x == "?" or x == v for x, v in zip(facts, s, strict=True))}
    if len(set(possible.values())) == 1:
        return next(iter(possible.values()))
    pivotal = [name for i, name in enumerate(fields(topic))
               if facts[i] == "?" and any(s[i] == "0" and possible[s[:i]+"1"+s[i+1:]] != result
                                          for s, result in possible.items())]
    return next(("补查-" + f for f in pivotal if allowed(role, f)), "转交-" + pivotal[0])


def labels_ok(labels: Any, n: int, lines: int) -> bool:
    if not isinstance(labels, list) or len(labels) != n:
        return False
    for item in labels:
        if not isinstance(item, list) or len(item) != 2:
            return False
        state, refs = item
        if not isinstance(state, str) or state not in STATES or not isinstance(refs, list):
            return False
        if any(type(i) is not int or not 1 <= i <= lines for i in refs):
            return False
        if len(refs) != len(set(refs)) or (state == "未知") != (not refs):
            return False
        if state == "冲突" and len(refs) < 2:
            return False
    return True


def unpack(answer: str, topic: str, lines: int) -> Labels | None:
    values = desk.decode(answer)
    names = fields(topic)
    if set(values) != set(names):
        return None
    labels = [values[name] for name in names]
    return labels if labels_ok(labels, len(names), lines) else None


def bits(labels: Labels) -> str:
    return "".join(STATES[state] for state, _ in labels)


def group(row: Row) -> Group:
    return tuple(row[k] for k in ("topic", "role", "field", "channel", "before", "after",
                                 "source"))


def qualifies(r: Row) -> bool:
    target = OPEN if r["role"] == REVIEW else REVIEW
    return bool(
        r["channel"] in CHANNELS[target] and r["available"] is not None
        and r["available"] <= r["submitted"] <= r["repair_time"] <= r["submitted"] + 168
        and r["observed_until"] >= r["submitted"] + 168
        and r["returned"] and r["reason"] == r["field"] and r["before"] != r["after"]
        and r["ack"] == r["after"] and not r["reversed"]
        and (not r["other_changes"] or r["isolated"])
        and r["proof"] and r["quote"]
    )


def screen(logs: list[Row], votes: bool = False) -> list[Row]:
    groups: dict[Group, list[Row]] = defaultdict(list)
    for row in logs:
        groups[group(row)].append(row)
    result = []
    for _, rows in sorted(groups.items()):
        invalid = any(r["reversed"] or (r["ack"] is not None and r["ack"] != r["after"])
                      for r in rows)
        if invalid and not votes:
            continue
        fresh = [r for r in rows if votes or qualifies(r)]
        if len({r["id"] for r in fresh}) < 2 or len({r["agent"] for r in fresh}) < 2:
            continue
        first = min(fresh, key=lambda r: (r["repair_time"], r["id"]))
        result.append({**first, "supports": sorted({r["id"] for r in fresh})})
    return result


def lesson(r: Row) -> str:
    return (f"历史示范（只学查证方法）。{shop.topics()[r['topic']]['name']}，"
            f"核对{r['field']}，凭证为{r['channel']}。无证记未知，同级矛盾记冲突。"
            f"旧单原话「{r['quote']}」，核实「{r['proof']}」，"
            f"当时从{r['before']}纠正为{r['after']}。本单重新判断。")


def choose(pool: list[Row], topic: str, role: str, version: int,
           gaps: dict[str, int]) -> Row | None:
    active = {r["source"] for r in shop.current(topic, version) if not r["paused"]}
    eligible = [r for r in pool if r["topic"] == topic and r["role"] != role
                and r["channel"] in CHANNELS[role] and r["source"] in active
                and len(lesson(r)) <= 180]
    return min(eligible, key=lambda r: (
        -gaps.get(r["field"], 0), -len(r["supports"]), fields(topic).index(r["field"]),
        r["channel"], r["before"], r["after"], r["id"],
    ), default=None)


INSTRUCTIONS = """你是中文工单事实提取员。只提取本单各字段，不做分流。只用本单行号作依据，不用工具。
每个字段取是、否、未知、冲突。明确肯定或否定才填是或否。没提、猜测、申请中填未知。
核实结论和复核底稿高于业务摘要，业务摘要高于客户和沟通附件。同级明确更正以后者为准，
否则同级有效记录相互矛盾填冲突。普通事实可用明确陈述，正式字段必须有业务摘要、核实结论
或复核底稿支持。只认所给的本岗位资料，历史案例、制度和队列均不能作为本单事实。
只返回一个JSON对象，无解释。逐个使用全部原字段名作键，值为[状态字符串,[整数行号]]。
是或否只引直接支持的行，冲突引用双方行，未知行号必须是空数组。"""


def concise(topic: str, ver: int) -> str:
    board = shop.current(topic, ver)
    records = shop.confirmations(board)
    parts = []
    for rule in board:
        src = rule["source"]
        status = "停用" if rule["paused"] else "生效"
        dest = shop.offer({"role": OPEN}, board, records, src)["desk"]
        parts.append(f"{src} {status} {rule['condition']}{rule['action']} {dest}".strip())
    return "\n".join(parts)


def prompt(row: Row, arm: str, version: int, example: str) -> str:
    topic, role = row["topic"], row["role"]
    require(role in ROLES and arm in set("EABGCD") and version in (1, 2), "Invalid arm")
    lines = []
    for i, (channel, text) in enumerate(row["lines"], 1):
        require(channel in CHANNELS[role] and text and "\n" not in text, "Invalid visibility")
        lines.append(f"{i}. [{channel}] {text}")
    names = fields(topic)
    parts = [INSTRUCTIONS, f"业务：{shop.topics()[topic]['name']}。岗位：{role}。",
             "字段：" + "、".join(names), "正式字段：" + "、".join(f for f in names if f in FORMAL)]
    if arm == "A":
        parts.extend(packets.documents(topic, version).values())
    elif arm != "E":
        parts.append(concise(topic, version))
    if arm in ("G", "C", "D") and example:
        parts.append(example)
    return "\n".join([*parts, "本单材料", *lines])
