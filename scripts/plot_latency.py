"""Plot p95 latency over time from k6 CSV output (k6 run --out csv=FILE, .csv or .csv.gz).

One run, every endpoint:
    python scripts/plot_latency.py results/metrics.csv results/latency.png
Several runs, one endpoint (before/after comparison):
    python scripts/plot_latency.py before.csv.gz after.csv.gz out.png \
        --endpoint "GET /orders" --labels before after
"""

import argparse
import csv
import gzip
import math
from collections import defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

Series = dict[str, dict[int, list[float]]]  # endpoint -> bucket index -> samples


def p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def load(path: str, bucket: int) -> Series:
    series: Series = defaultdict(lambda: defaultdict(list))
    rows: list[tuple[str, int, float]] = []
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["metric_name"] == "http_req_duration" and row["name"]:
                rows.append((row["name"], int(row["timestamp"]), float(row["metric_value"])))
    if not rows:
        raise SystemExit(f"no http_req_duration samples in {path}")
    start = min(ts for _, ts, _ in rows)
    for name, ts, value in rows:
        series[name][(ts - start) // bucket].append(value)
    return series


def points(buckets: dict[int, list[float]], bucket: int) -> tuple[list[float], list[float]]:
    xs = sorted(buckets)
    if len(xs) > 1:
        xs = xs[:-1]  # the last bucket is cut short by the end of the test
    return [(x + 1) * bucket / 60 for x in xs], [p95(buckets[x]) for x in xs]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("csv_paths", nargs="+")
    parser.add_argument("png_path")
    parser.add_argument("--bucket", type=int, default=30, help="seconds per point")
    parser.add_argument("--endpoint", help="plot only this name tag (required for several runs)")
    parser.add_argument("--labels", nargs="+", help="legend label per CSV file")
    parser.add_argument("--log", action="store_true", help="logarithmic latency axis")
    args = parser.parse_args()
    if len(args.csv_paths) > 1 and not args.endpoint:
        parser.error("--endpoint is required when comparing several runs")
    labels = args.labels or args.csv_paths
    if len(labels) != len(args.csv_paths):
        parser.error("give one label per CSV file")

    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=120)
    for path, label in zip(args.csv_paths, labels, strict=True):
        series = load(path, args.bucket)
        names = [args.endpoint] if args.endpoint else sorted(series)
        for name in names:
            if name not in series:
                raise SystemExit(f"no samples for {name!r} in {path}")
            xs, ys = points(series[name], args.bucket)
            sparse = len(xs) < 0.5 * max(len(b) for b in series.values())
            ax.plot(
                xs,
                ys,
                label=label if args.endpoint and len(labels) > 1 else name,
                linestyle="none" if sparse else "-",  # e.g. logins: do not join distant points
                marker="o" if sparse else None,
            )
    ax.set_xlabel("minutes since start")
    ax.set_ylabel(f"p95 latency, ms ({args.bucket} s buckets)")
    if args.log:
        ax.set_yscale("log")
    if args.endpoint:
        ax.set_title(args.endpoint)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(args.png_path)
    print(f"wrote {args.png_path}")


if __name__ == "__main__":
    main()
