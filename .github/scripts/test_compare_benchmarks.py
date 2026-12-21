from contextlib import redirect_stdout
import csv
from io import StringIO
import os
from pathlib import Path
import tempfile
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

    @patch("compare_benchmarks.measure")
    @patch("compare_benchmarks.subprocess.check_output")
    def test_manual_comparison(self, git, measure):
        git.side_effect = ["a", "b"]
        measure.return_value = [
            {"base": {"x": 10}, "candidate": {"x": 20}},
            {"candidate": {"x": 40}, "base": {"x": 20}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            paths = {"GITHUB_STEP_SUMMARY": "summary", "GITHUB_OUTPUT": "output"}
            inputs = {"PAIRS": "2", "PLATFORM": "arm64-macos", "BASE_SHA": "a",
                      "CANDIDATE_SHA": "b", "BENCH_FILTER": "^x$", "FULL": "true"}
            env = dict(paths, RUNNER_TEMP=tmp, **inputs)
            previous = Path.cwd()
            try:
                os.chdir(tmp)
                with patch.dict(os.environ, env), redirect_stdout(StringIO()):
                    bench.main()
                self.assertEqual(measure.call_args.args[1:], (2, ["^x$"]))
                self.assertEqual(Path("output").read_text().strip(), "arm64-macos=true")
                self.assertIn("+100.0%", Path("summary").read_text(encoding="utf-8"))
                self.assertEqual(len(Path("pairs.csv").read_text().splitlines()), 3)
            finally:
                os.chdir(previous)

    @patch("compare_benchmarks.subprocess.check_output", return_value="wrong")
    def test_reject_wrong_revision(self, git):
        with patch.dict(os.environ, PAIRS="4", BASE_SHA="expected"):
            with self.assertRaisesRegex(ValueError, "Unexpected base"):
                bench.main()
