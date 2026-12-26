"""Contract tests for the sealed simulator; no study data, model calls or product fixtures."""

import unittest
from pathlib import Path

from research.handoff import shop
from research.linked import evidence as ev
from research.linked import study


def entry(n=1, **kw):
    item = dict(id=str(n), agent=str(n), topic="C", role=ev.REVIEW, field="商家同意",
                before="否", after="未知", channel="核实结论", source="C3@1",
                quote="尚未作答", proof="无决定", submitted=30, available=12,
                repair_time=34, observed_until=205, incident="", returned=True,
                reason="商家同意", ack="未知", reversed=False, other_changes=False,
                isolated=False)
    return {**item, **kw}


class Contract(unittest.TestCase):
    def test_truth_and_missing(self):
        self.assertEqual(ev.next_step("C", 1, "01010", ev.OPEN), "C3@1")
        self.assertEqual(ev.next_step("C", 2, "01010", ev.OPEN), "C3@2")
        self.assertEqual(ev.next_step("C", 2, "1????", ev.OPEN), "C1@1")
        self.assertEqual(ev.next_step("C", 2, "010??", ev.OPEN), "转交-商家同意")
        self.assertEqual(ev.next_step("C", 2, "010??", ev.REVIEW), "补查-商家同意")
        self.assertEqual(ev.next_step("D", 2, "11?000", ev.REVIEW), "转交-客户同意")
        self.assertEqual(ev.next_step("D", 2, "11?0?0", ev.REVIEW), "补查-疑似重复")
        self.assertEqual(ev.next_step("A", 1, "11?1?", ev.OPEN), "补查-已核销")

    def test_filter(self):
        good = [entry(), entry(2, incident="超时", other_changes=True, isolated=True)]
        self.assertEqual(len(ev.screen(good)), 1)
        for changes in [dict(channel="复核底稿"), dict(available=None), dict(available=40),
                        dict(ack="否"), dict(other_changes=True), dict(reversed=True),
                        dict(observed_until=150), dict(returned=False), dict(agent="1")]:
            self.assertFalse(ev.screen([good[0], entry(3, **changes)]))
        self.assertFalse(ev.screen([*good, entry(3, reversed=True)]))
        self.assertFalse(ev.screen([good[0], good[0]]))
        self.assertFalse(ev.screen([entry(ack="否"), entry(2, ack="否")]))
        self.assertEqual(len(ev.screen([entry(ack="否"), entry(2, ack="否")], votes=True)), 1)

    def test_select(self):
        pool = ev.screen([entry(), entry(2), entry(3, field="已签收", reason="已签收",
                           source="C1@1"), entry(4, field="已签收", reason="已签收",
                           source="C1@1")])
        self.assertEqual((ev.choose(pool, "C", ev.OPEN, 1, {}) or {})["field"], "已签收")
        gap = {"商家同意": 2}
        self.assertEqual((ev.choose(pool, "C", ev.OPEN, 1, gap) or {})["field"], "商家同意")
        self.assertEqual((ev.choose(pool, "C", ev.OPEN, 2, gap) or {})["field"], "已签收")
        self.assertIsNone(ev.choose(pool, "C", ev.REVIEW, 1, {}))

    def test_decoder(self):
        raw = {field: ["未知", []] for field in ev.fields("A")}
        raw["已核销"] = ["是", [2]]
        answer = ev.unpack(study.compact(raw), "A", 2)
        self.assertEqual(ev.bits(answer or []), "??1??")
        self.assertIsNone(ev.unpack(study.compact(raw), "A", 1))
        self.assertIsNone(ev.unpack("no", "A", 2))
        self.assertIsNone(ev.unpack('{"a":1,"a":2}', "A", 2))
        self.assertIsNone(ev.unpack("[]", "A", 2))
        self.assertIsNone(ev.unpack("{}", "A", 2))
        raw["已核销"] = ["冲突", [1, 1]]
        self.assertIsNone(ev.unpack(study.compact(raw), "A", 2))

    def test_no_case_identity(self):
        row = dict(id="secret", topic="C", role=ev.OPEN, lines=[["客户", "请帮我处理"]])
        for arm in "EABGCD":
            prompt = ev.prompt(row, arm, 1, "")
            self.assertNotIn("secret", prompt)
            self.assertNotIn("C3@2", prompt)
        self.assertEqual(ev.prompt(row, "B", 2, ""), ev.prompt(row, "G", 2, ""))
        self.assertEqual(ev.prompt(row, "C", 2, "例"), ev.prompt(row, "G", 2, "例"))
        self.assertRaises(ValueError, ev.prompt, {**row, "lines": [["复核底稿", "X"]]}, "C", 1, "")

    def test_whole_domain(self):
        for q in shop.orders():
            for version in (1, 2):
                self.assertEqual(ev.next_step(q["topic"], version, q["bits"], q["role"]),
                                 shop.expected(q, version)["source"])

    def test_witness(self):
        path = Path(__file__)
        self.assertEqual(len(study.digest(path)), 64)


if __name__ == "__main__":
    unittest.main()
