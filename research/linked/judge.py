"""Decision correctness and predeclared paired comparisons. No model invocation."""

from collections import Counter
from math import comb

from research.handoff import desk, kernel, shop

from . import evidence as ev
from .study import Row


def persist(q: Row, step: str, version: int) -> Row | None:
    # No hidden facts are loaded into the transaction. Only the reader's proposal is saved.
    with desk.Case({**q, "id": "single", "bits": ""}) as case:
        if "-" not in step:
            board = shop.current(q["topic"], version)
            return case.submit(version, shop.offer(q, board, shop.confirmations(board), step))
        action, name = step.split("-", 1)
        if (name not in ev.fields(q["topic"]) or action not in ("补查", "转交")
                or ev.allowed(q["role"], name) != (action == "补查")):
            return None
        with case.db:
            case.db.execute("INSERT INTO dispatch VALUES (?,?,?,?,?)",
                            ("single", "check", "", action, name))
        saved = case.db.execute("SELECT tool,source,action,desk FROM dispatch").fetchone()
        return dict(zip(("tool", "source", "action", "desk"), saved, strict=True))


def mark(q: Row, labels: ev.Labels, text: str, version: int) -> Row:
    topic, role = q["topic"], q["role"]
    names = ev.fields(topic)

    def decide(values: ev.Labels) -> str:
        return ev.next_step(topic, version, ev.bits(values), role)

    wanted = decide(labels)
    pred = ev.unpack(text, topic, len(q["lines"]))
    result = dict(expected=wanted, actual=None, ok=False, severe=False, reason="format",
                  missed=names, unsupported=[], saved=None)
    if pred is None:
        return result
    supported = []
    errors, unsupported = [], []
    for name, (value, refs), (truth, cited) in zip(names, pred, labels, strict=True):
        if truth != value:
            errors.append(name)
        if truth == value and set(refs) <= set(cited):
            supported.append([value, refs])
        else:
            if value != "未知":
                unsupported.append(name)
            supported.append(["未知", []])
    actual = decide(pred)
    saved = persist(q, actual, version)
    target = wanted.split("-", 1)[-1]
    grounded = decide(supported) == wanted and target not in errors + unsupported
    ok = actual == wanted and grounded and saved == persist(q, wanted, version) and bool(saved)
    dispatched = saved is not None and saved["tool"] in ("open", "sign")
    severe = bool(dispatched and ("-" in wanted or wanted == "C3@2"))
    return dict(expected=wanted, actual=actual, ok=ok, severe=severe, missed=errors,
                unsupported=unsupported, saved=saved,
                reason="ok" if ok else "decision" if actual != wanted else "citation")


def writer(answers: list[str]) -> Row:
    result: Row = dict(passed=False, combinations=0, condition_errors=0, choice_errors=0,
                  role_errors=0, invalid=[], rejected=[], correct=0, exceptions=0, old_pass=0,
                  old_blocked=0, leaks=[], false_blocks=[], changed=0, suspended=0, errors=[])
    draft = {}
    plans = {}
    for version, text in enumerate(answers, 1):
        additions = desk.decode(text)
        keys = {r["source"] for t in shop.topics() for r in shop.current(t, version)
                if r["source"].endswith("@" + str(version))}
        if set(additions) != keys:
            result["invalid"].append([version, sorted(keys ^ set(additions))])
        draft.update({k: v for k, v in additions.items() if k in keys})
        plans[version] = desk.prepare(version, "W", draft)
        for topic in shop.topics():
            board = shop.current(topic, version)
            if topic not in plans[version]:
                result["rejected"].append([version, topic])
            try:
                parsed = kernel.parse(board, draft, width=shop.width(board))
            except ValueError:
                continue
            reference = shop.manual(board)
            proof = shop.confirmations(board)
            for bits, wanted in ev.outcomes(topic, version).items():
                result["combinations"] += 1
                result["condition_errors"] += sum(
                    a.matches(bits.__getitem__) != b.matches(bits.__getitem__)
                    for a, b in zip(reference, parsed, strict=True))
                got = kernel.ordered(parsed, bits.__getitem__)
                result["choice_errors"] += got != wanted
                for role in ev.ROLES:
                    q = dict(topic=topic, role=role)
                    result["role_errors"] += (shop.offer(q, board, proof, got)
                                              != shop.offer(q, board, proof, wanted))
    for q in shop.orders():
        old, current = (shop.expected(q, v) for v in (1, 2))
        changed = old != current
        result["changed"] += changed
        result["suspended"] += current["tool"] == "hold"
        for v in (1, 2):
            if q["topic"] not in plans[v]:
                result["errors"].append([q["id"], v, "no table"])
                continue
            with desk.Case(q) as case:
                offer = case.suggest(plans[v])
                ok = case.submit(v, offer) == offer == shop.expected(q, v)
                result["correct"] += ok
                result["exceptions"] += ok and shop.exception(q, v)
                if not ok:
                    result["errors"].append([q["id"], v, offer["source"]])
        if q["topic"] not in plans[2]:
            continue
        with desk.Case(q) as case:
            keep = case.resume(old, plans[2]) == old
        result["old_pass"] += not changed and keep
        result["old_blocked"] += changed and not keep
        if keep == changed:
            result["leaks" if changed else "false_blocks"].append(q["id"])
    result["passed"] = (not any(result[k] for k in (
        "invalid", "condition_errors", "choice_errors", "role_errors", "rejected", "errors",
        "leaks", "false_blocks"))
        and result["combinations"] == 384 and result["correct"] == 50
        and result["exceptions"] == 32 and result["old_pass"] == 16
        and result["old_blocked"] == 9 and result["suspended"] == 1)
    return result


def tail(wins: int, losses: int) -> float:
    n = wins + losses
    return sum(comb(n, k) for k in range(wins, n+1)) / (2**n)


def pair(lhs: list[Row], rhs: list[Row]) -> Row:
    paired: Counter[str] = Counter()
    roles: Counter[str] = Counter()
    topics: Counter[str] = Counter()
    repairs = broken = 0
    for a, b in zip(lhs, rhs, strict=True):
        if a["id"] != b["id"] or a.get("version") != b.get("version"):
            raise ValueError("Unpaired observations")
        change = int(a["ok"]) - int(b["ok"])
        paired[a["id"]] += change
        roles[a["role"]] += change
        topics[a["topic"]] += change
        repairs += change > 0
        broken += change < 0
    wins = sum(v > 0 for v in paired.values())
    losses = sum(v < 0 for v in paired.values())
    p = tail(wins, losses)
    practical = repairs - broken >= 5 and min(roles.values()) >= 0
    return dict(repairs=repairs, broken=broken, net=repairs-broken, roles=dict(roles),
                topics=dict(topics), wins=wins, losses=losses, p=p, practical=practical,
                win=practical and sum(v > 0 for v in topics.values()) >= 3 and p <= 0.01)


def filtering(selected: list[Row], truth: list[Row]) -> Row:
    raw = [set(r["ids"]) for r in truth]
    groups = [set(r["supports"]) for r in selected]
    matches = [next((i for i, ids in enumerate(raw) if g and g <= ids), -1) for g in groups]
    ok = {i for i in matches if i >= 0 and truth[i]["eligible"]}
    total = sum(r["eligible"] for r in truth)
    breakdown = {}
    for kind in sorted({r["kind"] for r in truth}):
        indexes = {i for i, r in enumerate(truth) if r["kind"] == kind}
        accepted = indexes.intersection(matches)
        good = {i for i in indexes if truth[i]["eligible"]}
        breakdown[kind] = dict(n=len(indexes), admitted=len(accepted),
                               fp=len(accepted-good), fn=len(good-accepted))
    precision = len(ok) / max(1, len(selected))
    recall = len(ok) / max(1, total)
    return dict(admitted=len(selected), positive=total, tp=len(ok), precision=precision,
                recall=recall, unmatched=matches.count(-1), kinds=breakdown,
                passed=precision >= 0.9 and recall >= 2/3 and -1 not in matches
                and not any(breakdown[k]["fp"] for k in ("多人错", "限岗")))


def verdict(arms: dict[str, list[Row]], passed: bool) -> Row:
    comparisons = {a + b: pair(arms[a], arms[b]) for a, b in ("CA", "CB", "CG", "GB", "BA")}
    for a, b in ("CE", "GE", "BE", "GA"):
        # Reference margins only, outside the family of five one-sided tests.
        margin = pair(arms[a], arms[b])
        comparisons[a + b] = {k: v for k, v in margin.items() if k not in ("win", "p")}
    gates = {
        arm: (sum(r["ok"] for r in arms[arm]) >= 48
              and not any(r["severe"] or (r["exception"] and not r["ok"]) for r in arms[arm])
              and comparisons[arm+"E"]["practical"] and (arm == "B" or passed))
        for arm in "CBG"
    }
    if gates["C"] and all(comparisons["C"+b]["win"] for b in "ABG"):
        decision = "Go"
    elif gates["G"] and comparisons["GB"]["win"] and comparisons["GA"]["practical"]:
        decision = "Pivot-G"
    elif gates["B"] and comparisons["BA"]["win"]:
        decision = "Pivot-B"
    else:
        decision = "Stop"
    return dict(decision=decision, quality=gates, pairs=comparisons)
