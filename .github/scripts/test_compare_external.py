from contextlib import redirect_stdout
from io import StringIO
import json
import subprocess
import unittest
from unittest.mock import patch

import compare_external as bench


def rows(value):
    return [
        {"tool": tool, "algorithm": "ML-KEM-768", "operation": op,
         "mean_us": value + i * 10 + j}
        for i, tool in enumerate(("Kylix", "liboqs"))
        for j, op in enumerate(("keygen", "encaps", "decaps"))
    ]


class ExternalComparisonTests(unittest.TestCase):
    @patch("compare_external.subprocess.check_output")
    def test_five_trials_and_per_cell_medians(self, run):
        samples = [rows(v) for v in (1.25, 99, 3.125, 2, 4)]
        # The liboqs median comes from a different trial than the Kylix median.
        samples[2][3]["mean_us"] = 40
        run.side_effect = [json.dumps({"results": trial[::-1]}) for trial in samples]
        trials = bench.measure("kylix")
        self.assertEqual(run.call_count, 5)
        for call in run.call_args_list:
            self.assertEqual(call.args[0], [
                "kylix", "bench", "--compare", "--with", "liboqs", "-a", "ml-kem-768",
                "-i", "30000", "--report", "json",
            ])
        with redirect_stdout(StringIO()) as out:
            bench.report(trials, "AMD EPYC 9V74")
        text = out.getvalue()
        self.assertIn("AMD EPYC 9V74", text)
        self.assertIn("| Kylix | 3.125 | 4.125 | 5.125 |", text)
        self.assertIn("| liboqs | 14.000 | 14.125 | 15.125 |", text)
        self.assertIn("| 5 | 4.000 / 14.000 |", text)
        with self.assertRaises(ValueError):
            bench.report(trials[:-1], "CPU")

    def test_incomplete_or_invalid_trial(self):
        valid = rows(1)
        for bad in (valid[:3], valid[:-1], valid + [valid[0]],
                    [dict(valid[0], algorithm="ML-KEM-512")] + valid[1:]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                bench.parse(json.dumps({"results": bad}))
        for value in (0, -1, None, True, "1", float("nan"), float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                bench.parse(json.dumps({"results": rows(1)[1:] + [dict(valid[0], mean_us=value)]}))

    @patch("compare_external.subprocess.check_output")
    def test_cpu_model(self, run):
        with patch("compare_external.platform.system", return_value="Linux"):
            run.return_value = "Architecture: x86_64\nModel name:   AMD EPYC 9V45 96-Core Processor\n"
            self.assertEqual(bench.cpu_model(), "AMD EPYC 9V45 96-Core Processor")
            self.assertEqual(run.call_args.kwargs["env"]["LC_ALL"], "C")
        with patch("compare_external.platform.system", return_value="Darwin"):
            run.return_value = "Apple M2 Pro\n"
            self.assertEqual(bench.cpu_model(), "Apple M2 Pro")
            run.assert_called_with(["sysctl", "-n", "machdep.cpu.brand_string"], text=True)
            for error in (FileNotFoundError(), subprocess.CalledProcessError(1, "sysctl")):
                run.side_effect = error
                self.assertIn("unavailable", bench.cpu_model())
