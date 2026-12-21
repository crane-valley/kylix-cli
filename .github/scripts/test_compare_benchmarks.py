from contextlib import redirect_stdout
import csv
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

import compare_benchmarks as bench


def output(value):
    return f"test ML-KEM-512/keygen ... bench: {value:,} ns/iter (+/- 56)\n"


class ComparisonTests(unittest.TestCase):
    def test_bencher_output(self):
        self.assertEqual(bench.parse("noise\n" + output(1234)), {"ML-KEM-512/keygen": 1234})
        for invalid in ("", output(0), output(2) * 2, output(2) + output(1).replace("ns/", "ms/")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                bench.parse(invalid)

    @patch("compare_benchmarks.subprocess.run")
    @patch("compare_benchmarks.subprocess.check_output")
    def test_build_before_alternating_runs(self, run, build):
        run.return_value = output(100)
        pairs = bench.measure(Path("tmp"), 4, ["ML-KEM"])
        self.assertEqual([c.kwargs["cwd"] for c in build.call_args_list], ["base", "candidate"])
        calls = run.call_args_list
        self.assertEqual([c.kwargs["cwd"] for c in calls], ["base", "candidate", "candidate", "base"] * 2)
        self.assertEqual(len({c.kwargs["env"]["CRITERION_HOME"] for c in calls}), 8)
        self.assertNotEqual(calls[0].kwargs["env"]["CARGO_TARGET_DIR"], calls[1].kwargs["env"]["CARGO_TARGET_DIR"])
        self.assertTrue(all("--locked" in c.args[0] and c.args[0][-1] == "ML-KEM" for c in calls))
        self.assertEqual(len(pairs), 4)

    @patch("compare_benchmarks.subprocess.run")
    @patch("compare_benchmarks.subprocess.check_output")
    def test_reject_inconsistent_runs(self, run, build):
        run.side_effect = [output(1), output(2), output(1).replace("512", "768")]
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            bench.measure(Path("tmp"), 2, [])

    def test_pair_ratios_order_and_unmatched_cases(self):
        pairs = [
            {"base": {"x": 100, "old": 1}, "candidate": {"x": 90, "new": 2}},
            {"candidate": {"x": 600, "new": 3}, "base": {"x": 500, "old": 4}},
        ]
        summary, raw = StringIO(), StringIO()
        self.assertFalse(bench.report(pairs, summary, raw, "a", "b"))
        self.assertIn("+5.0% | -10.0% to +20.0% | 1/2", summary.getvalue())
        self.assertIn("Added", summary.getvalue())
        self.assertIn("Removed", summary.getvalue())
        rows = list(csv.DictReader(StringIO(raw.getvalue())))
        self.assertEqual([r["first"] for r in rows if r["benchmark"] == "x"], ["base", "candidate"])
        self.assertTrue(all(not r["change_pct"] for r in rows if r["benchmark"] != "x"))

    def test_threshold_and_missing_overlap(self):
        def report(a, b):
            return bench.report([{"base": a, "candidate": b}], StringIO(), StringIO(), "a", "b")

        self.assertFalse(report({"x": 100}, {"x": 199}))
        with redirect_stdout(StringIO()) as log:
            self.assertTrue(report({"x": 100}, {"x": 200}))
        self.assertIn("::warning::", log.getvalue())
        with self.assertRaisesRegex(ValueError, "No matching"):
            report({"x": 100}, {"y": 100})
