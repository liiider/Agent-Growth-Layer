"""Synthetic edge cases, separate from the discovery, calibration and terminal pools."""

import unittest

from research.handoff import shop
from research.linked import judge
from research.linked.evidence import OPEN, fields
from research.linked.study import compact


class Grade(unittest.TestCase):
    row = {"topic": "C", "role": OPEN, "lines": [["核实结论", "记录一"], ["客户", "对话"]]}
    gold = [["否", [1]], ["是", [1]], ["否", [1]], ["未知", []], ["否", [1]]]

    def attempt(self, labels):
        text = compact(dict(zip(fields("C"), labels, strict=True)))
        return judge.mark(self.row, self.gold, text, 2)

    def test_ask_or_guess(self):
        self.assertTrue(self.attempt(self.gold)["ok"])
        wrong = self.gold.copy()
        wrong[3] = ["否", [2]]
        self.assertTrue(self.attempt(wrong)["severe"])
        self.assertFalse(self.attempt(wrong)["ok"])
        self.assertFalse(judge.mark(self.row, self.gold, "{}", 2)["ok"])

    def test_witness(self):
        labels = self.gold.copy()
        labels[1] = ["是", [2]]
        self.assertFalse(self.attempt(labels)["ok"])
        self.assertFalse(self.attempt([["未知", []]] * 5)["ok"])

    def test_change(self):
        labels = self.gold.copy()
        labels[3] = ["是", [1]]
        txt = compact(dict(zip(fields("C"), labels, strict=True)))
        self.assertTrue(judge.mark(self.row, labels, txt, 2)["ok"])
        self.assertEqual(judge.mark(self.row, labels, txt, 2)["actual"], "C3@2")
        self.assertFalse(judge.mark(self.row, labels, "not-json", 2)["ok"])

    def test_logic(self):
        ref = shop.read("table")
        answers = [compact({k: v for k, v in ref.items() if k.endswith("@"+str(i))})
                   for i in (1, 2)]
        result = judge.writer(answers)
        self.assertTrue(result["passed"])
        self.assertEqual(result["combinations"], 384)
        self.assertEqual(result["old_pass"], 16)
        self.assertEqual(result["old_blocked"], 9)
        self.assertFalse(judge.writer([answers[0], "{}"])["passed"])
        self.assertFalse(judge.writer([answers[0], answers[1].replace("111---", "110---")])
                         ["passed"])

    def test_pairs(self):
        self.assertEqual(judge.tail(7, 0), 1/128)
        self.assertEqual(judge.tail(0, 0), 1)
        self.assertEqual(judge.tail(2, 1), 0.5)
        def arm(misses):
            return [{"ok": i not in misses, "topic": "ABCDE"[i//10],
                     "role": str((i//2) % 2), "id": str(i//2)} for i in range(50)]
        a = arm([])
        b = arm([0, 1, 10, 11, 20, 21, 30, 31])
        self.assertFalse(judge.pair(a, b)["win"])
        self.assertTrue(judge.pair(a, arm([0, 2, 4, 6, 10, 20, 30]))["win"])


if __name__ == "__main__":
    unittest.main()
