"""Compare ML-KEM-768 with liboqs on one GitHub Actions runner."""

import json
import math
import os
import platform
from statistics import median
import subprocess
import sys


TRIALS = 5
ITERATIONS = 30_000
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


def parse(text):
    times = {}
    for row in json.loads(text)["results"]:
        key = row["tool"], row["operation"]
        if (row["algorithm"] != "ML-KEM-768" or key[0] not in TOOLS
                or key[1] not in OPERATIONS or key in times):
            raise ValueError(f"Unexpected or duplicate measurement for {key}")
        value = row["mean_us"]
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"Invalid mean time for {key}")
        times[key] = value
    missing = [(t, op) for t in TOOLS for op in OPERATIONS if (t, op) not in times]
    if missing:
        raise ValueError(f"Missing ML-KEM-768 measurements: {missing}")
    return times


def measure(binary):
    command = [binary, "bench", "--compare", "--with", "liboqs", "-a", "ml-kem-768",
               "-i", str(ITERATIONS), "--report", "json"]
    trials = []
    for i in range(TRIALS):
        print(f"ML-KEM-768 trial {i + 1}/{TRIALS}", file=sys.stderr, flush=True)
        trials.append(parse(subprocess.check_output(command, text=True)))
    return trials


def report(trials, model):
    if len(trials) != TRIALS:
        raise ValueError(f"Expected {TRIALS} complete trials")
    print("### ML-KEM-768\n")
    print(f"**CPU** `{model}`\n")
    print(f"Median of {TRIALS} trial means in µs per operation. Lower is faster. "
          f"Each trial uses {ITERATIONS:,} Kylix iterations per operation "
          "and liboqs `speed_kem -d 3`.\n")
    print("| Library | keygen | encaps | decaps |")
    print("|---|---:|---:|---:|")
    for tool in TOOLS:
        values = [median(t[tool, op] for t in trials) for op in OPERATIONS]
        print(f"| {tool} | " + " | ".join(f"{v:.3f}" for v in values) + " |")

    print("\n<details>\n<summary>Trial means in µs (Kylix / liboqs)</summary>\n")
    print("| Trial | keygen | encaps | decaps |")
    print("|---:|---:|---:|---:|")
    for i, trial in enumerate(trials, 1):
        cells = [" / ".join(f"{trial[tool, op]:.3f}" for tool in TOOLS) for op in OPERATIONS]
        print(f"| {i} | " + " | ".join(cells) + " |")
    print("\n</details>")


if __name__ == "__main__":
    model = cpu_model()
    report(measure(sys.argv[1]), model)
