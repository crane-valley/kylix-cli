"""Compare all ML-KEM parameter sets with liboqs on one GitHub Actions runner."""

import json
import math
import os
import platform
from statistics import median
import subprocess
import sys


TRIALS = 5
ITERATIONS = 30_000
ALGORITHMS = ("ML-KEM-512", "ML-KEM-768", "ML-KEM-1024")
TOOLS = ("Kylix", "liboqs")
OPERATIONS = ("keygen", "encaps", "decaps")


def cpu_model():
    try:
        if platform.system() == "Darwin":
            model = subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
            ).strip()
        else:
            info = subprocess.check_output(["lscpu"], env=dict(os.environ, LC_ALL="C"), text=True)
            model = next((line.split(":", 1)[1].strip() for line in info.splitlines()
                          if line.startswith("Model name:")), "")
        if model:
            return " ".join(model.split())
    except (OSError, subprocess.CalledProcessError):
        pass
    return f"Model unavailable ({platform.machine()})"


def parse(text, algorithm):
    times = {}
    for row in json.loads(text)["results"]:
        key = row["tool"], row["operation"]
        if (row["algorithm"] != algorithm or key[0] not in TOOLS
                or key[1] not in OPERATIONS or key in times):
            raise ValueError(f"Unexpected or duplicate measurement for {key}")
        value = row["mean_us"]
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"Invalid mean time for {key}")
        times[key] = value
    missing = [(t, op) for t in TOOLS for op in OPERATIONS if (t, op) not in times]
    if missing:
        raise ValueError(f"Missing {algorithm} measurements: {missing}")
    return times


def measure(binary):
    trials = []
    for i in range(TRIALS):
        trial = {}
        for algorithm in ALGORITHMS:
            print(f"{algorithm} trial {i + 1}/{TRIALS}", file=sys.stderr, flush=True)
            command = [binary, "bench", "--compare", "--with", "liboqs", "-a",
                       algorithm.lower(), "-i", str(ITERATIONS), "--report", "json"]
            trial[algorithm] = parse(subprocess.check_output(command, text=True), algorithm)
        trials.append(trial)
    return trials


def report(trials, model):
    if len(trials) != TRIALS or any(t.keys() != set(ALGORITHMS) for t in trials):
        raise ValueError(f"Expected {TRIALS} complete trials")
    medians = {
        (algorithm, tool, op): median(t[algorithm][tool, op] for t in trials)
        for algorithm in ALGORITHMS for tool in TOOLS for op in OPERATIONS
    }
    wins = sum(
        medians[a, "Kylix", op] < medians[a, "liboqs", op]
        for a in ALGORITHMS for op in OPERATIONS
    )
    print("### ML-KEM\n")
    print(f"**CPU** `{model}`\n")
    print(f"Kylix had a lower median in **{wins}/{len(ALGORITHMS) * len(OPERATIONS)}** comparisons.\n")
    print(f"Median of {TRIALS} trial means in µs per operation. Lower is faster. "
          f"Each trial uses {ITERATIONS:,} Kylix iterations per operation "
          "and liboqs `speed_kem -d 3` for each parameter set.\n")
    print("| Algorithm | Library | keygen | encaps | decaps |")
    print("|---|---|---:|---:|---:|")
    for algorithm in ALGORITHMS:
        for tool in TOOLS:
            cells = [f"{medians[algorithm, tool, op]:.3f}" for op in OPERATIONS]
            print(f"| {algorithm} | {tool} | " + " | ".join(cells) + " |")

    print("\n<details>\n<summary>Trial means in µs (Kylix / liboqs)</summary>\n")
    print("| Algorithm | Trial | keygen | encaps | decaps |")
    print("|---|---:|---:|---:|---:|")
    for algorithm in ALGORITHMS:
        for i, trial in enumerate(trials, 1):
            times = trial[algorithm]
            cells = [" / ".join(f"{times[tool, op]:.3f}" for tool in TOOLS) for op in OPERATIONS]
            print(f"| {algorithm} | {i} | " + " | ".join(cells) + " |")
    print("\n</details>")


if __name__ == "__main__":
    model = cpu_model()
    report(measure(sys.argv[1]), model)
