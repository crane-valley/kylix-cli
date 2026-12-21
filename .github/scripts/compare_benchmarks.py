"""Run two locked Criterion suites on one runner and report paired changes."""

import csv
import os
from pathlib import Path
import re
from statistics import median
import subprocess
import tempfile


REVISIONS = ("base", "candidate")
BENCH = ["cargo", "bench", "--locked", "-p", "kylix-bench",
         "--bench", "ml_kem", "--bench", "ml_dsa", "--bench", "slh_dsa"]
# Limit per-case sampling for the four pairs on every PR.
SHORT = ["--warm-up-time", "0.25", "--measurement-time", "1",
         "--sample-size", "20", "--nresamples", "10000"]
RESULT = re.compile(r"test ([A-Za-z0-9][A-Za-z0-9_./-]*)\s+\.\.\. bench:\s+([\d,]+) ns/iter")


def parse(text):
    times = {}
    for line in text.splitlines():
        if "... bench:" not in line:
            continue
        match = RESULT.match(line)
        if not match:
            raise ValueError(f"Unexpected Criterion result: {line!r}")
        name, value = match.groups()
        ns = int(value.replace(",", ""))
        if name in times or ns <= 0:
            raise ValueError(f"Duplicate or invalid measurement for {name}")
        times[name] = ns
    if not times:
        raise ValueError("No Criterion measurements. Check the benchmark filter.")
    return times


def measure(root, count, options):
    envs = {}
    for rev in REVISIONS:
        # Keep build products and Criterion baselines out of the other checkout.
        envs[rev] = dict(os.environ, CARGO_TARGET_DIR=str(root / rev))
        subprocess.run(BENCH + ["--no-run"], cwd=rev, env=envs[rev], check=True)

    pairs = []
    for i in range(count):
        pair = {}
        for rev in (REVISIONS if i % 2 == 0 else REVISIONS[::-1]):
            print(f"Pair {i + 1}/{count} - {rev}", flush=True)
            env = dict(envs[rev], CRITERION_HOME=str(root / rev / f"run-{i}"))
            text = subprocess.check_output(
                BENCH + ["--offline", "--", "--output-format", "bencher", "--noplot"] + options,
                cwd=rev, env=env, text=True,
            )
            print(text, flush=True)
            pair[rev] = parse(text)
            if pairs and pair[rev].keys() != pairs[0][rev].keys():
                raise ValueError(f"Inconsistent benchmark names across {rev} runs")
        pairs.append(pair)
    return pairs


def report(pairs, summary, raw, base, candidate):
    names = pairs[0]["base"].keys()
    other = pairs[0]["candidate"].keys()
    if not names & other:
        raise ValueError("No matching benchmark names between revisions")

    writer = csv.writer(raw)
    writer.writerow(["benchmark", "pair", "first", "base_sha", "candidate_sha",
                     "base_ns", "candidate_ns", "change_pct"])
    print(f"Base `{base}` → candidate `{candidate}` - {len(pairs)} alternating pairs", file=summary)
    print("\nTimes are medians in ns/iter. Change is the median of paired time changes. "
          "Negative is faster. The range covers all pairs.\n", file=summary)
    print("| Benchmark | Base | Candidate | Change | Range | Faster pairs |", file=summary)
    print("|---|---:|---:|---:|---:|---:|", file=summary)
    alert = False
    for name in sorted(names | other):
        changes = []
        for i, pair in enumerate(pairs, 1):
            a = pair["base"].get(name)
            b = pair["candidate"].get(name)
            delta = None
            if a and b:
                delta = 100 * (b / a - 1)
                changes.append(delta)
            writer.writerow([name, i, next(iter(pair)), base, candidate, a, b, delta])

        if not changes:
            status = "Added" if name in other else "Removed"
            print(f"| `{name}` | — | — | {status} | — | — |", file=summary)
            continue
        before, after = (median(p[rev][name] for p in pairs) for rev in REVISIONS)
        change = median(changes)
        if change >= 100:
            print(f"::warning::{name} median paired time increased by {change:.1f}%")
            alert = True
        print(f"| `{name}` | {before:,.1f} | {after:,.1f} | {change:+.1f}% "
              f"| {min(changes):+.1f}% to {max(changes):+.1f}% "
              f"| {sum(d < 0 for d in changes)}/{len(pairs)} |", file=summary)
    return alert


def main():
    count = int(os.environ["PAIRS"])
    if count not in (2, 4, 6, 12):
        raise ValueError("Choose 2, 4, 6 or 12 pairs")
    shas = []
    for rev in REVISIONS:
        actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=rev, text=True).strip()
        if actual != os.environ[rev.upper() + "_SHA"]:
            raise ValueError(f"Unexpected {rev} revision")
        shas.append(actual)
    full = os.environ["FULL"] == "true"
    options = [] if full else SHORT.copy()
    pattern = os.environ.get("BENCH_FILTER")
    if pattern:
        if pattern.startswith("-"):
            raise ValueError("The filter must be a Criterion regex, not a flag")
        options.append(pattern)
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        pairs = measure(Path(tmp), count, options)
    path = Path(os.environ["GITHUB_STEP_SUMMARY"])
    with path.open("a", encoding="utf-8") as summary, open("pairs.csv", "w", newline="") as raw:
        mode = "Criterion defaults" if full else "short samples"
        print(f"### Same-runner comparison - {os.environ['PLATFORM']} - {mode}\n", file=summary)
        alert = report(pairs, summary, raw, *shas)
    if alert:
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(f"{os.environ['PLATFORM']}=true", file=out)


if __name__ == "__main__":
    main()
