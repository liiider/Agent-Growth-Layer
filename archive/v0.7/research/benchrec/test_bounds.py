"""Check first-check.md against pencil examples and exhaustive small budgets."""

from datetime import date
from fractions import Fraction
from itertools import product
from unittest import TestCase

from research.benchrec.bounds import Case, Cell, allocate, evaluate

TIE = Cell(2, True, 0)
FAR = Cell(3, False, 2)
DAY = date(2023, 1, 1)


def case(
    before: str = "pass", after: str = "hit", cell: Cell = TIE, day: date = DAY, labels: int = 1
) -> Case:
    return Case(day, cell, before, after, before != after, labels, 2, 20, 4)


class Budgets(TestCase):
    def test_paper_example(self):
        day = [case()] * 20 + [case("hit", "wrong")] * 19 + [case("pass", "pass")] * 61
        plan = allocate(day)
        self.assertEqual(sum(plan["item"]), 20)
        self.assertEqual(plan["cell"], [Fraction(1, 2)] * 100)
        result = evaluate(day)
        self.assertEqual(result["policies"]["item"]["hits"], 39)
        self.assertEqual(result["policies"]["cell"]["hits"], Fraction(39, 2))
        self.assertEqual(result["gate"]["cell_extra"], 0)

    def test_unseen_labels_consume_budget_and_count_toward_rate(self):
        day = [case(), case("pass", "unknown", labels=0), case(cell=FAR)]
        plan = allocate(day)
        self.assertEqual(plan["cell"], [0, 0, 1])
        self.assertEqual(plan["item"], [Fraction(1, 2), 0, Fraction(1, 2)])
        self.assertEqual(plan["ties"], [Fraction(1, 2), Fraction(1, 2), 0])
        report = evaluate(day)
        self.assertEqual(report["gate"]["unknown_changes"], 1)
        self.assertEqual(report["policies"]["ties"]["unverified"], Fraction(1, 2))
        self.assertEqual(report["policies"]["ties"]["reference_bytes"], 24)

    def test_controls_do_not_peek_at_today_or_label(self):
        near = Cell(2, True, 1)
        same_bin = Cell(2, False, 1)
        more = Cell(3, True, 1)
        day = [case(cell=c) for c in [near, same_bin, FAR, more, FAR]]
        day[0] = case("hit", "wrong", near)
        plan = allocate(day)
        self.assertEqual(plan["ties"], [0] * 5)
        self.assertEqual(plan["gap"], [Fraction(1, 2), Fraction(1, 2), 0, 1, 0])
        self.assertEqual(plan["cell"][0], 0)

    def test_floor_each_day_and_do_not_count_ineligible_cases(self):
        other = date(2023, 1, 2)
        fixed = Case(DAY, None, "hit", "hit", False, 2, 1, 0, 0)
        r = evaluate([case(), case(day=other), fixed])
        self.assertEqual(r["daily"]["budget"], 0)
        self.assertEqual(r["policies"]["item"]["hits"], 1)
        self.assertEqual(r["policies"]["full"]["hits"], 3)
        self.assertEqual(r["policies"]["full"]["exact_set_hits"], 2)
        self.assertEqual(r["gate"]["cell_extra"], 0)

    def test_budget_refuses_losses_and_unused_checks(self):
        r = evaluate([case("hit", "wrong"), case("hit", "hit")])
        self.assertEqual(r["policies"]["cell"]["checks"], 0)
        self.assertEqual(r["policies"]["full"]["wrong"], 1)
        self.assertEqual(r["gate"]["control"], "never")
        self.assertEqual(r["gate"]["control_misses"], 0)

    def test_optimality_against_exhaustive_feasible_counts(self):
        # Each cell can receive 0..n checks. Uniform selection inside a cell.
        bins = [TIE, TIE, FAR, FAR, FAR, Cell(2, False, 1)]
        for changes in product((-1, 0, 1), repeat=len(bins)):
            day = [
                case("hit" if x < 0 else "pass", "hit" if x > 0 else "pass", cell)
                for x, cell in zip(changes, bins, strict=True)
            ]
            plan = allocate(day)
            best = max(
                Fraction(i * sum(changes[:2]), 2)
                + Fraction(j * sum(changes[2:5]), 3)
                + k * changes[5]
                for i, j, k in product(range(3), range(4), range(2))
                if i + j + k <= 3
            )
            for name in ("item", "cell"):
                gain = sum(x * y for x, y in zip(changes, plan[name], strict=True))
                self.assertEqual(gain, best if name == "cell" else min(3, changes.count(1)))
                self.assertLessEqual(sum(plan[name]), 3)
