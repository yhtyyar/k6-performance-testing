"""Plot p95 latency per endpoint over time from a k6 CSV output (k6 run --out csv=FILE).

Usage: python scripts/plot_latency.py results/metrics.csv results/latency.png [--bucket 30]
"""

import argparse
import csv
import math
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_path")
    parser.add_argument("png_path")
    parser.add_argument("--bucket", type=int, default=30, help="seconds per point")
    args = parser.parse_args()

    samples: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    start: int | None = None
    with open(args.csv_path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["metric_name"] != "http_req_duration" or not row["name"]:
                continue
            ts = int(row["timestamp"])
            start = ts if start is None else min(start, ts)
            samples[row["name"]][ts].append(float(row["metric_value"]))
    if start is None:
        raise SystemExit(f"no http_req_duration samples in {args.csv_path}")

    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=120)
    for name in sorted(samples):
        buckets: dict[int, list[float]] = defaultdict(list)
        for ts, values in samples[name].items():
            buckets[(ts - start) // args.bucket].extend(values)
        xs = sorted(buckets)
        if len(xs) > 1:
            xs = xs[:-1]  # the last bucket is cut short by the end of the test
        ax.plot([(x + 1) * args.bucket / 60 for x in xs], [p95(buckets[x]) for x in xs], label=name)
    ax.set_xlabel("minutes since start")
    ax.set_ylabel(f"p95 latency, ms ({args.bucket} s buckets)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(args.png_path)
    print(f"wrote {args.png_path}")


if __name__ == "__main__":
    main()
