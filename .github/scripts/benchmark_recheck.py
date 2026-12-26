"""Collect fresh, order-balanced measurements separately from the initial screen."""

from collections import Counter
from dataclasses import dataclass
from math import sqrt
from statistics import median
import subprocess
from time import monotonic


SCREEN_RATIO = 1.03
ADVISORY_RATIO = 2.0
DEFAULT_MINUTES = 10
EXTENDED_MINUTES = 60
WARMUP, MEASUREMENT, SAMPLES = 0.05, 0.2, 10
OPTIONS = ["--warm-up-time", str(WARMUP), "--measurement-time", str(MEASUREMENT),
           "--sample-size", str(SAMPLES), "--nresamples", "1000"]
# Each quarter samples both execution orders and both same-executable controls.
QUARTER = ("ABBA", "BAAB", "ABBA", "BAAB", "AAAA", "BBBB")
QUARTERS = 4
BLOCKS = QUARTERS * len(QUARTER)
SLOTS = BLOCKS * 4


@dataclass(frozen=True)
class Screen:
    base_ns: float
    candidate_ns: float
    ratios: tuple
    control: bool = False
    changed: bool = False

    @property
    def change(self):
        return median(self.ratios)


def schedule(rng):
    for _ in range(QUARTERS):
        yield from rng.sample(QUARTER, len(QUARTER))


def ratio(order, times):
    outer = times[0] * times[3]
    inner = times[1] * times[2]
    # Always candidate / base. For controls, compare middle slots to outer slots.
    return sqrt(outer / inner if order == "BAAB" else inner / outer)


@dataclass(frozen=True)
class Evidence:
    change: float
    low: float
    high: float
    base_noise: float
    candidate_noise: float
    above: int

    @property
    def repeated(self):
        return self.above >= 15


def summarize(blocks):
    if Counter(order for order, _ in blocks) != Counter(QUARTER * QUARTERS):
        raise ValueError("Incomplete or unbalanced recheck")
    changes = sorted(r for order, r in blocks if order in ("ABBA", "BAAB"))
    # Compare ratios on the same scale. A 10% increase and its reciprocal
    # are equally large temporal fluctuations for a same-binary control.
    a, b = (median(max(r, 1 / r) for order, r in blocks if order == key)
            for key in ("AAAA", "BBBB"))
    limit = max(SCREEN_RATIO, a, b)
    # The 4th and 13th ordered values give 97.87% nominal coverage for
    # the median of 16 independent blocks. Slots within a block are not samples.
    return Evidence(median(changes), changes[3], changes[-4], a, b,
                    sum(r > limit for r in changes))


def assess(screen, evidence, requested):
    """Return a label and whether to send the existing doubling advisory."""
    signal = evidence is not None and evidence.repeated
    suffix = " (budget)" if requested and evidence is None else ""
    if screen.control:
        return ("Control signal" if signal else "Control only" + suffix), False
    if screen.changed:
        return ("Check workload (signal)" if signal else "Check workload" + suffix), False
    if evidence is None:
        label = "Inconclusive" if requested and screen.change >= SCREEN_RATIO else "Screen only"
        return label + suffix, False
    if screen.change < SCREEN_RATIO:
        return ("Recheck only" if signal else "No repeated slowdown"), False
    if not signal:
        return "Inconclusive", False
    return "Repeated slowdown", min(screen.change, evidence.change) >= ADVISORY_RATIO


def estimate(screen):
    # Slow operations need at least one warm-up iteration, then one per sample.
    def slot(ns):
        seconds = ns / 1e9
        return max(WARMUP, seconds) + max(MEASUREMENT, seconds * SAMPLES)

    return SLOTS * (slot(screen.base_ns) + slot(screen.candidate_ns)) / 2


def recheck(cases, run, writer, rng, *, budget_seconds=DEFAULT_MINUTES * 60):
    """Prioritize comparable cases and never score a partial recheck."""
    start = monotonic()
    deadline = start + budget_seconds
    results = {}

    def priority(item):
        _, screen = item
        # Protect large increases, then fit as many triggered cases as possible
        # before spending time on optional calibration runs.
        change = screen.change
        if change >= ADVISORY_RATIO:
            return screen.changed or screen.control, 0, 0, -change
        return screen.changed or screen.control, 1 if change >= SCREEN_RATIO else 2, estimate(screen), -change

    queue = sorted(cases.items(), key=priority)
    for position, (name, screen) in enumerate(queue):
        started = monotonic()
        if estimate(screen) > deadline - started:
            continue
        blocks = []
        next_cost = min((estimate(case) for _, case in queue[position + 1:]), default=float("inf"))
        mixed_durations = []
        print(f"Rechecking {name} (screen {screen.change:.3f}x)", flush=True)
        for i, order in enumerate(schedule(rng), 1):
            block_start = monotonic()
            times = []
            for slot in order:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    return results
                try:
                    times.append(run(name, slot, remaining))
                except subprocess.TimeoutExpired:
                    return results
            r = ratio(order, times)
            now = monotonic()
            writer.writerow([name, i, order, *times, 100 * (r - 1), round(now - start, 3)])
            print(f"Block {i} {order} {name} {' '.join(map(str, times))}", flush=True)
            blocks.append((order, r))
            # Each mixed block runs both binaries twice. Use at least three
            # before yielding time so a single cold start cannot set the pace.
            if next_cost > deadline - now:
                continue
            if order in ("ABBA", "BAAB"):
                mixed_durations.append(now - block_start)
            # A quarter contains one control per binary. With an odd number
            # complete, the remaining slots are not balanced between A and B.
            controls = i - len(mixed_durations)
            if controls % 2 or len(mixed_durations) < 3:
                continue
            if median(mixed_durations) * (BLOCKS - i) > deadline - now:
                break
        else:
            results[name] = summarize(blocks)
    return results
