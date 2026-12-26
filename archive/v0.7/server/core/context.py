"""Assemble one bounded payload from an already versioned workspace snapshot."""

import json
from collections import defaultdict, deque
from collections.abc import Iterable, Mapping
from datetime import datetime

from server.core.terms import terms
from server.models.context import Asset, ContextRequest, Line, Member, Packet, Version

_GROUPS = {
    "policy": "policies", "task": "tasks", "state": "facts", "tool": "tools",
    "knowledge": "evidence", "memory": "evidence",
}


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class _Payload:
    """Pay for each field and its JSON delimiters exactly once, including escaping."""

    def __init__(self, query: ContextRequest):
        self.head = _json({"subject": query.subject, "goal": query.goal})[:-1]
        self.size = len(self.head.encode()) + 1
        self.groups: dict[str, list[str]] = {}
        self.keys: list[str] = []

    def put(self, item: Asset, detail: bool, limit: int | None = None) -> bool:
        body = item.summary
        if detail and item.detail:
            body += "\n" + item.detail
        group = _GROUPS[item.kind]
        value = _json({item.slot: item.value, "_summary": body}) if item.slot and item.value else (
            _json(body)
        )
        field = f"{_json(item.key)}:{value}"
        cost = 1 + len(field.encode())
        if group not in self.groups:
            cost += len(group) + 5  # two quotes, colon and a pair of braces
        if limit is not None and self.size + cost > limit:
            return False
        self.groups.setdefault(group, []).append(field)
        self.keys.append(item.key)
        self.size += cost
        return True

    def text(self) -> str:
        parts = [f'"{key}":{{{",".join(fields)}}}' for key, fields in self.groups.items()]
        return ",".join([self.head, *parts]) + "}"


class _Snapshot:
    def __init__(
        self, who: Member, query: ContextRequest, versions: Iterable[Version], now: datetime,
    ):
        if not who.allows(query.workflow, query.subject):
            raise PermissionError("Outside workspace grant.")
        self.rows: dict[str, Version] = {}
        self.reason: dict[str, str] = {}
        self.path: dict[str, tuple[str, ...]] = {}
        self.slots: dict[str, list[Asset]] = defaultdict(list)
        self.issues: list[str] = []
        self.roots: list[Asset] = []
        self.active: dict[str, Asset] = {}
        self.required: list[str] = []
        facts: dict[str, list[str]] = defaultdict(list)
        for v in versions:
            a = v.asset
            if (
                v.workspace != who.workspace or a.workflow != query.workflow
                or a.subject not in (None, query.subject) or not who.sees(a)
            ):
                continue
            if a.key in self.rows:
                raise ValueError("Expected a single current version per source.")
            self.rows[a.key] = v
            if v.withdrawn:
                self.reason[a.key] = "withdrawn"
            elif a.expires_at is not None and a.expires_at <= now:
                self.reason[a.key] = "expired"
            elif a.kind == "tool" and "high" in (who.minimum_risk, query.risk):
                self.reason[a.key] = "risk"
            elif a.kind == "state" and a.slot and a.value:
                facts[a.slot].append(a.value)
        for key in sorted(self.rows):
            item = self.rows[key].asset
            if item.kind in {"policy", "task"}:
                self.roots.append(item)
            if key in self.reason:
                continue
            if any(facts.get(k) != [v] for k, v in item.when.items()):
                self.reason[key] = "condition"
                continue
            self.active[key] = item
            if item.slot:
                self.slots[item.slot].append(item)

    def require(self, item: Asset, trail: tuple[str, ...] = ()) -> None:
        if item.key in trail or len(trail) >= 32:
            self.issues.append("dependency")
            return
        if item.key in self.path:
            return
        path = (*trail, item.key)
        self.path[item.key] = path
        self.required.append(item.key)
        self.reason[item.key] = "required" if trail else item.kind
        for slot in (*item.requires, *item.when):
            candidates = self.slots.get(slot, ())
            if len(candidates) != 1:
                self.issues.append(("conflict:" if candidates else "missing:") + slot)
            else:
                self.require(candidates[0], path)

    def prepare(self) -> None:
        if not any(item.kind == "policy" for item in self.roots):
            self.issues.append("policy")
        for item in self.roots:
            if item.key not in self.active:
                self.issues.append(f"{self.reason[item.key]}:{item.key}")
            else:
                self.require(item)

    def trace(self, selected: set[str], details: set[str]) -> tuple[Line, ...]:
        return tuple(
            Line(
                key=key, kind=self.rows[key].asset.kind, title=self.rows[key].asset.title,
                revision=self.rows[key].revision, reason=self.reason.get(key, "irrelevant"),
                path=self.path.get(key, ()), included=key in selected,
                detailed=key in selected and key in details,
            ) for key in sorted(self.rows)
        )


def _candidates(
    snap: _Snapshot, query: ContextRequest, usage: Mapping[str, int],
) -> list[str]:
    # Never follow a reference to a hidden, expired or inapplicable source.
    if query.expand:
        queue = deque((key, 0) for key in snap.required)
        while queue:
            key, depth = queue.popleft()
            if depth >= 2:
                continue
            for nxt in snap.active[key].links:
                if nxt not in snap.active or nxt in snap.path or snap.active[nxt].slot:
                    continue
                snap.path[nxt] = (*snap.path[key], nxt)
                snap.reason[nxt] = "link"
                queue.append((nxt, depth + 1))
    wanted = set(terms(query.goal))
    ranked: list[tuple[int, int, int, int, str]] = []
    for key, item in snap.active.items():
        if key in snap.required or item.slot:
            continue
        matches = len(wanted.intersection(terms(item.title + " " + item.summary)))
        if key in query.details and item.detail:
            priority = 0
            snap.reason[key] = "detail"
        elif item.kind == "tool":
            priority = 1
            snap.reason[key] = "tool"
        elif key in snap.path:
            priority = 2
        elif matches:
            priority = 3
            snap.reason[key] = "relevant"
        else:
            continue
        snap.path.setdefault(key, (key,))
        earned = max(0, min(3, usage.get(snap.rows[key].revision, 0)))
        ranked.append((priority, len(snap.path[key]), -matches - earned, -matches, key))
    return [row[-1] for row in sorted(ranked)]


def assemble(
    member: Member, query: ContextRequest, versions: Iterable[Version],
    now: datetime, usage: Mapping[str, int],
) -> Packet:
    snap = _Snapshot(member, query, versions, now)
    snap.prepare()
    full, output = _Payload(query), _Payload(query)
    details = {a.key for a in snap.active.values() if a.detail and a.key in query.details}
    for item in snap.active.values():
        full.put(item, True)
    for key in snap.required:
        output.put(snap.active[key], key in details)
    if output.size > query.budget:
        snap.issues.append("budget")
    if snap.issues:
        return Packet(
            status="blocked", text="", used=0, full=full.size, budget=query.budget,
            selected=(), tools=(), trace=snap.trace(set(), set()),
            issues=tuple(dict.fromkeys(snap.issues)),
        )
    seen = {snap.active[key].summary for key in output.keys}
    for key in _candidates(snap, query, usage):
        item = snap.active[key]
        if item.summary in seen and item.kind != "tool" and key not in details:
            snap.reason[key] = "duplicate"
        elif snap.reason[key] == "link" and snap.path[key][-2] not in output.keys:
            snap.reason[key] = "parent"
        elif not output.put(item, key in details, query.budget):
            snap.reason[key] = "budget"
        else:
            seen.add(item.summary)
    return Packet(
        status="ready", text=output.text(), used=output.size, full=full.size,
        budget=query.budget, selected=tuple(output.keys),
        tools=tuple(k for k in output.keys if snap.active[k].kind == "tool"),
        trace=snap.trace(set(output.keys), details), issues=(),
    )
