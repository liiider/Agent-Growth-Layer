import unittest

from research.linked import custodian, judge, pipeline, transport
from research.linked import evidence as ev
from research.linked.study import compact


class Circuit(unittest.TestCase):
    def test_sample_seal(self):
        row = dict(id="fake1", topic="B", role=ev.OPEN, lines=[["客户", "看一眼"]])
        self.assertIsNone(custodian.check_row(row))
        with self.assertRaises(ValueError):
            custodian.check_row({**row, "labels": []})
        with self.assertRaises(ValueError):
            custodian.check_row({**row, "id": "../xx"})
        with self.assertRaises(ValueError):
            custodian.check_row({**row, "lines": [["复核底稿", "严禁出境"]]})

    def test_calibration_and_blind_inputs(self):
        q = dict(id="x", topic="A", role=ev.OPEN, lines=[["客户", "甲"]])
        truth = [["未知", []] for _ in range(5)]
        labels = truth.copy()
        labels[0] = ["否", [1]]
        text = compact(dict(zip(ev.fields("A"), labels, strict=True)))
        gaps = pipeline.profile([q], {"x": truth}, {"x": text})
        self.assertEqual(gaps["A"]["风控标记"], 1)
        choices = pipeline.select([], gaps)
        packets = pipeline.schedule([q], choices)
        self.assertEqual(len(packets), 12)
        self.assertEqual(len([p for p in packets if p["arm"] == "D"]), 2)
        self.assertEqual(len({p["key"] for p in packets}), 12)
        self.assertTrue(all("预期" not in p["body"] for p in packets))

    def test_limits(self):
        ok = {"choices": [{"message": {"content": "answer"}, "finish_reason": "stop"}],
              "usage": {"prompt_tokens": 170, "completion_tokens": 28}}
        self.assertEqual(transport.local_result(ok, 512)["answer"], "answer")
        self.assertEqual(transport.local_result(ok, 27)["answer"], "")
        blocked = {**ok, "choices": [{"message": {"content": "x"}, "finish_reason": "length"}]}
        self.assertEqual(transport.local_result(blocked, 512)["answer"], "")
        with self.assertRaises(ValueError):
            transport.local_result({**ok, "truncated": True}, 512)

    def test_filter_measure(self):
        rows = [{"kind": k, "ids": [k + "1", k + "2"], "eligible": k == "普通肯否"}
                for k in ("多人错", "限岗", "普通肯否")]
        chosen = [{"supports": rows[-1]["ids"]}]
        self.assertTrue(judge.filtering(chosen, rows)["passed"])
        self.assertFalse(judge.filtering([], rows)["passed"])
        self.assertFalse(judge.filtering(chosen+[{"supports": rows[0]["ids"]}], rows)["passed"])

    def test_decision(self):
        def arm(wrong):
            return [dict(id=str(i // 2), role=str(i//2 % 2), topic="ABCDE"[i//10],
                         ok=not (wrong and i % 4 == 0), exception=False, severe=False)
                    for i in range(50)]
        base = {k: arm(True) for k in "EABGC"}
        self.assertEqual(judge.verdict(base, True)["decision"], "Stop")
        base["C"] = arm(False)
        self.assertEqual(judge.verdict(base, True)["decision"], "Go")
        self.assertEqual(judge.verdict(base, False)["decision"], "Stop")
        base["G"] = arm(False)
        self.assertEqual(judge.verdict(base, True)["decision"], "Pivot-G")
        base["B"] = arm(False)
        self.assertEqual(judge.verdict(base, True)["decision"], "Pivot-B")
        base["E"] = arm(False)
        self.assertEqual(judge.verdict(base, True)["decision"], "Stop")
