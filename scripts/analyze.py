#!/usr/bin/env python3
# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
"""
latency benchmark analysis.

usage:
    # summary table
    python3 scripts/analyze.py results/bench_*.json

    # compare two runs side by side (before/after a change)
    python3 scripts/analyze.py --compare results/bench_A.json results/bench_B.json

    # generate CDF plots
    python3 scripts/analyze.py results/bench_*.json --plot
    python3 scripts/analyze.py --compare results/bench_A.json results/bench_B.json --plot
"""

import sys
import json
import argparse
from typing import Any

try:
    import matplotlib.pyplot as plt
    import matplotlib.gridspec as gridspec
    HAS_PLOT = True
except ImportError:
    HAS_PLOT = False


def load(path: str) -> dict[str, Any]:
    with open(path) as f:
        return json.load(f)


def benchmarks_by_name(run: dict) -> dict[str, dict]:
    return {b["name"]: b for b in run.get("benchmarks", [])}


# --------------------------------------------------------------------
# summary table

COLS   = ["benchmark", "n", "p50_ns", "p95_ns", "p99_ns", "p999_ns", "p9999_ns", "mean_ns", "min_ns", "max_ns"]
WIDTHS = [28,           8,   8,        8,        8,        9,         10,          8,         8,        10]

def _header() -> str:
    return "  ".join(f"{c:<{w}}" for c, w in zip(COLS, WIDTHS))

def _row(b: dict) -> str:
    return (
        f"  {b['name']:<{WIDTHS[0]}}"
        f"  {b['samples']:>{WIDTHS[1]}}"
        f"  {b['p50_ns']:>{WIDTHS[2]}.1f}"
        f"  {b['p95_ns']:>{WIDTHS[3]}.1f}"
        f"  {b['p99_ns']:>{WIDTHS[4]}.1f}"
        f"  {b['p999_ns']:>{WIDTHS[5]}.1f}"
        f"  {b['p9999_ns']:>{WIDTHS[6]}.1f}"
        f"  {b['mean_ns']:>{WIDTHS[7]}.1f}"
        f"  {b['min_ns']:>{WIDTHS[8]}.1f}"
        f"  {b['max_ns']:>{WIDTHS[9]}.1f}"
    )

def print_table(results: list[dict]) -> None:
    header = _header()
    print(header)
    print("-" * len(header))
    for run in results:
        meta = run.get("meta", {})
        print(f"\n  [{meta.get('timestamp','?')}  "
              f"{meta.get('cpu','?')[:40]}  "
              f"tsc={meta.get('tsc_ghz',0):.3f}GHz  "
              f"core={meta.get('pin_core','?')}]")
        for b in run.get("benchmarks", []):
            print(_row(b))


# --------------------------------------------------------------------
# compare mode

def pct_delta(a: float, b: float) -> float:
    """percent change from a to b. positive = got slower."""
    if a == 0:
        return 0.0
    return (b - a) / a * 100.0

def delta_str(a: float, b: float) -> str:
    d = pct_delta(a, b)
    sign = "+" if d >= 0 else ""
    # color if terminal supports it
    if sys.stdout.isatty():
        color = "\033[91m" if d > 5 else "\033[92m" if d < -5 else "\033[0m"
        reset = "\033[0m"
    else:
        color = reset = ""
    return f"{color}{sign}{d:.1f}%{reset}"

def print_compare(run_a: dict, run_b: dict) -> None:
    meta_a = run_a.get("meta", {})
    meta_b = run_b.get("meta", {})

    label_a = f"{meta_a.get('timestamp','A')}  {meta_a.get('cpu','?')[:25]}"
    label_b = f"{meta_b.get('timestamp','B')}  {meta_b.get('cpu','?')[:25]}"

    print(f"\n  A: {label_a}")
    print(f"  B: {label_b}\n")

    by_name_a = benchmarks_by_name(run_a)
    by_name_b = benchmarks_by_name(run_b)
    all_names = list(by_name_a.keys() | by_name_b.keys())

    metrics = ["p50_ns", "p99_ns", "p999_ns", "mean_ns"]
    col_w   = 12

    # header
    header = f"  {'benchmark':<28}" + "".join(
        f"  {'p50':>{col_w}} {'Δ':>7}  {'p99':>{col_w}} {'Δ':>7}  {'p999':>{col_w}} {'Δ':>7}  {'mean':>{col_w}} {'Δ':>7}"
    )
    print(header)
    print("  " + "-" * (len(header) - 2))

    for name in sorted(all_names):
        a = by_name_a.get(name)
        b = by_name_b.get(name)
        if a is None or b is None:
            print(f"  {name:<28}  (only in {'A' if b is None else 'B'})")
            continue

        row = f"  {name:<28}"
        for m in metrics:
            va, vb = a[m], b[m]
            row += f"  {va:>{col_w}.1f} {delta_str(va, vb):>7}"
        print(row)

    print(f"\n  positive Δ = slower in B  |  negative Δ = faster in B")


# --------------------------------------------------------------------
# plots

COLORS = ["#2196F3", "#4CAF50", "#FF9800", "#E91E63", "#9C27B0", "#00BCD4"]

def plot_cdf(results: list[dict], out_path: str) -> None:
    if not HAS_PLOT:
        print("[warn] matplotlib not available", file=sys.stderr)
        return

    fig = plt.figure(figsize=(14, 7))
    gs  = gridspec.GridSpec(1, 2, figure=fig)
    ax_cdf  = fig.add_subplot(gs[0, 0])
    ax_tail = fig.add_subplot(gs[0, 1])

    for ri, run in enumerate(results):
        cpu = run.get("meta", {}).get("cpu", "?")[:20]
        for bi, b in enumerate(run.get("benchmarks", [])):
            color = COLORS[(ri * 4 + bi) % len(COLORS)]
            label = f"{b['name']} ({cpu})"
            pcts  = [0.50, 0.95, 0.99, 0.999, 0.9999]
            vals  = [b["p50_ns"], b["p95_ns"], b["p99_ns"], b["p999_ns"], b["p9999_ns"]]
            ax_cdf.plot(vals, [p * 100 for p in pcts],
                        marker="o", markersize=4, color=color, label=label)
            ax_tail.plot(vals[2:], [(1 - p) * 100 for p in pcts[2:]],
                         marker="s", markersize=5, color=color, label=label)

    ax_cdf.set(xlabel="Latency (ns)", ylabel="Percentile (%)", title="CDF", ylim=(0, 100))
    ax_cdf.legend(fontsize=7)
    ax_cdf.grid(alpha=0.3)

    ax_tail.set(xlabel="Latency (ns)", ylabel="Tail probability (%)",
                title="Tail (p99+)", yscale="log")
    ax_tail.legend(fontsize=7)
    ax_tail.grid(alpha=0.3, which="both")

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    print(f"plot -> {out_path}")


def plot_compare(run_a: dict, run_b: dict, out_path: str) -> None:
    if not HAS_PLOT:
        print("[warn] matplotlib not available", file=sys.stderr)
        return

    by_name_a = benchmarks_by_name(run_a)
    by_name_b = benchmarks_by_name(run_b)
    names = sorted(by_name_a.keys() & by_name_b.keys())

    metrics = ["p50_ns", "p99_ns", "p999_ns"]
    fig, axes = plt.subplots(1, len(metrics), figsize=(5 * len(metrics), 5))

    meta_a = run_a.get("meta", {}).get("timestamp", "A")
    meta_b = run_b.get("meta", {}).get("timestamp", "B")

    for ax, metric in zip(axes, metrics):
        vals_a = [by_name_a[n][metric] for n in names]
        vals_b = [by_name_b[n][metric] for n in names]
        x = range(len(names))
        ax.bar([i - 0.2 for i in x], vals_a, width=0.4, label=meta_a, color="#2196F3", alpha=0.8)
        ax.bar([i + 0.2 for i in x], vals_b, width=0.4, label=meta_b, color="#FF9800", alpha=0.8)
        ax.set_xticks(list(x))
        ax.set_xticklabels(names, rotation=30, ha="right", fontsize=7)
        ax.set_ylabel("ns")
        ax.set_title(metric)
        ax.legend(fontsize=7)
        ax.grid(axis="y", alpha=0.3)

    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    print(f"plot -> {out_path}")


# --------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--compare", action="store_true",
                    help="compare two runs side by side (requires exactly 2 files)")
    ap.add_argument("--plot",  action="store_true")
    ap.add_argument("--out",   default="results/latency_analysis.png")
    args = ap.parse_args()

    if args.compare:
        if len(args.files) != 2:
            print("--compare requires exactly 2 JSON files", file=sys.stderr)
            sys.exit(1)
        run_a = load(args.files[0])
        run_b = load(args.files[1])
        print_compare(run_a, run_b)
        if args.plot:
            plot_compare(run_a, run_b, args.out)
    else:
        results = [load(f) for f in args.files]
        print_table(results)
        if args.plot:
            plot_cdf(results, args.out)


if __name__ == "__main__":
    main()
