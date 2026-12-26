"""Synthetic transactions only. No live file in unit tests."""

import csv
import json
from datetime import date
from io import BytesIO, StringIO
from typing import cast
from unittest import TestCase

from research.benchrec.bounds import Cell, Report, evaluate
from research.benchrec.replay import COLUMNS, choices, read, replay, targets
from research.benchrec.run import check_file, report


def row(side: str, number: int, key: str, ref: str = "abc", **changes: str) -> dict[str, str]:
    r = dict.fromkeys(COLUMNS, "")
    r.update(
        {
            "matchId": "group",
            "matchDate": "2023-01-15",
            f"{side}_transactionType": side,
            f"{side}_id": str(number),
            f"{side}_importDate": "2023-01-10",
            f"{side}_valueDate": "2023-01-10",
            f"{side}_debitOrCredit": "CR" if side == "A" else "DR",
            f"{side}_amount": "2.50",
            f"{side}_account": "account",
            f"{side}_currencyCode": "EUR",
            f"{side}_transactionReferences": ref,
            "A_allocation" if side == "A" else "targetAllocation": key,
        }
    )
    r.update(changes)
    return r


def table(*rows: dict[str, str]) -> StringIO:
    out = StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    _ = out.seek(0)
    return out


class Evidence(TestCase):
    def test_reject_wrong_file_before_decoding(self):
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            check_file(BytesIO(b"unverified training table"))

    def test_report_has_no_raw_reference_keys_or_individual_cases(self):
        batch = read(
            table(
                row("A", 1, "secret-key", "hidden-reference"),
                row("A", 2, "public-key", "unused-reference"),
                row("B", 3, "[secret-key,public-key]", "hidden-reference"),
            )
        )
        data = cast(Report, json.loads(report(batch)))
        self.assertEqual(data["policies"]["full"]["hits"], 1)
        self.assertEqual(data["daily"]["budget"], 0)
        self.assertNotIn("secret-key", str(data))
        self.assertNotIn("hidden-reference", str(data))

    def test_short_tied_or_empty_scores_never_displace_nearest(self):
        for other in ("xy", "abc", "DEF"):
            self.assertEqual(choices("abc", [(0, 0, "abc"), (1, 1, other)]), (0, 0))
        self.assertEqual(choices("abc", [(0, 0, "123"), (1, 0, "xyz")]), (None, None))
        self.assertEqual(choices("abc", []), (None, None))
        self.assertEqual(choices("abc", [(0, 0, "xyz"), (1, 1, "ab")]), (0, 0))

    def test_per_key_maximum_not_first_row_or_vote(self):
        offered = [(0, 0, "aaaa"), (0, 3, " aBcD "), (1, 0, "abcd999")]
        self.assertEqual(choices("ABCd", offered), (None, 0))
        self.assertEqual(choices("ABCd", offered[::-1]), (None, 0))
        self.assertEqual(choices("xyz", [(0, 0, "x"), (0, 0, "x")]), (0, 0))

    def test_literal_trigrams_and_jaccard_not_intersection_count(self):
        opts = [(0, 0, "abcdXXXXXXXXXXXX"), (1, 1, "abc")]
        self.assertEqual(choices("abcd", opts), (0, 1))
        self.assertEqual(choices("a b", [(0, 3, "ab "), (1, 3, "a b")]), (None, 1))

    def test_no_row_order_id_group_attributes_or_label_in_proposals(self):
        a = row("A", 1, "right")
        b = row("A", 2, "other", "not the same")
        q = row("B", 3, "right")
        first = replay(read(table(a, b, q)))[0][0]
        q.update(
            targetAllocation="other",
            B_id="9",
            matchId="different",
            B_transactionAttributes="other",
            matchRule="right",
        )
        second = replay(read(table(q, b, a)))[0][0]
        self.assertEqual(first.cell, second.cell)
        self.assertEqual(first.before, second.before)
        self.assertEqual((first.after, second.after), ("hit", "wrong"))
        self.assertTrue(first.changed and second.changed)

    def test_import_cutoff_window_currency_signed_amount_and_account(self):
        records = [
            row("A", 1, "latest", A_importDate="2023-01-11"),
            row("A", 2, "foreign", A_currencyCode="JPY"),
            row("A", 3, "other", A_account="other"),
            row("A", 4, "late", A_valueDate="2023-01-18"),
            row("A", 5, "offset", A_debitOrCredit="DR", A_amount="-2.50"),
            row("A", 6, "off_cent", A_amount="2.51"),
            row("A", 7, "week", A_valueDate="2023-01-03"),
            row("B", 1, "week", B_amount="2.500"),
            row("B", 2, "latest"),
        ]
        cases, stats = replay(read(table(*records)))
        self.assertEqual([c.before for c in cases], ["hit", "wrong"])
        self.assertEqual(stats["not_yet_visible"], 1)
        self.assertTrue(all(c.cell is None for c in cases))

    def test_distinguish_choice_error_from_missing_candidates(self):
        a = row("A", 1, "first", "111")
        distant = row("A", 2, "second", "222", A_valueDate="2023-01-09")
        excluded = row("A", 3, "third", "333", A_amount="10.00")
        cases, audit = replay(
            read(
                table(
                    a,
                    distant,
                    excluded,
                    row("B", 1, "second", "222"),
                    row("B", 2, "third", "333"),
                    row("B", 3, "absent", "999"),
                )
            )
        )
        self.assertEqual(audit["reachable_wrong"], 1)
        self.assertEqual(audit["outside_filter"], 1)
        self.assertEqual(audit["missing_from_export"], 1)
        self.assertEqual(audit["wrong_to_hit"], 1)
        self.assertEqual(audit["wrong_to_wrong"], 2)
        self.assertEqual(sum(c.gain for c in cases), 1)

    def test_stop_on_inconsistent_time_or_group_before_reporting(self):
        a = row("A", 1, "first")
        for b in (row("B", 1, "first", matchDate="2022-01-01"), row("B", 2, "other")):
            with self.assertRaises(ValueError):
                _ = report(read(table(a, b)))

    def test_budget_projection_counts_keys_and_bytes(self):
        records = [
            row("A", 1, "x", "111"),
            row("A", 2, "x", "567"),
            row("A", 3, "y", "猫猫猫", A_valueDate="2023-01-07"),
            row("B", 1, "[x,y]", "猫猫猫"),
            row("B", 2, "", "  XY "),
        ]
        cases, stats = replay(read(table(*records)))
        self.assertEqual(cases[0].cell, Cell(2, True, 2))
        self.assertIsNone(cases[1].cell)
        self.assertEqual(cases[1].before, "unknown")
        self.assertEqual(cases[0].day, date(2023, 1, 10))
        self.assertEqual(stats["flag_bytes"], 14)
        self.assertEqual(evaluate(cases)["policies"]["full"]["reference_bytes"], 24)

    def test_exact_key_whitespace_and_empty_target(self):
        self.assertEqual(targets("[a  b,c]"), frozenset(["a  b", "c"]))
        self.assertFalse(targets(""))
        for invalid in ("[a,b", "[a,a]", "a,b", "[a,,c]"):
            with self.assertRaises(ValueError):
                _ = targets(invalid)

    def test_input_boundary_and_duplicate_export(self):
        a, b = row("A", 1, "a"), row("B", 2, "a")
        cases, _ = replay(read(table(a, a, b, b)))
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0].a_rows, 1)
        for change in (
            {"B_amount": "NaN"},
            {"B_importDate": ""},
            {"B_debitOrCredit": "CR"},
            {"B_id": ""},
            {"A_transactionType": "A"},
        ):
            with self.assertRaises(ValueError):
                _ = read(table(a, b | change))
        with self.assertRaises(ValueError):
            _ = read(table(a, b, b | {"targetAllocation": "conflict"}))
        with self.assertRaises(ValueError):
            _ = read(StringIO("not,the,schema\n"))
