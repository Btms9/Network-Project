"""
analyze.py - Analysis of failure measurements copied from Cisco Packet Tracer.

How it works:
  1. During each experiment, start a long ping in Packet Tracer
     (extended ping on a router, or "ping -n 300 <ip>" on a PC),
     trigger the failure, then copy the WHOLE ping output into a text file.
  2. Name the file  <experiment>_<variant>_run<number>.txt
     e.g. E2_hsrp-3-10_run01.txt, E2_hsrp-1-3_run01.txt
     (hyphens only inside the variant name) and put it in results/raw/
  3. Run:  python analyze.py
     -> results/summary.csv   (means and standard deviations per experiment/variant)
     -> results/plots/<experiment>.png  (one chart per experiment)

Metrics computed for each run:
  - sent, received, lost        : read from the ping summary line
  - max_consecutive_loss        : longest run of lost packets (= the outage)
  - estimated_outage_s          : max_consecutive_loss x interval (--interval option)
  - restored                    : False when the ping output ENDS with lost packets
                                  (no recovery before the end of the ping, e.g. the
                                  "static" variant). The outage is then only a lower
                                  bound and is reported as "not restored".

Availability curves (results/plots/<experiment>_curve.png and curves_all.png):
  for each variant, the percentage of runs that got a reply at each ping. The runs
  are aligned on the failure: ping 0 is the first lost ping, or the 11th ping for a
  run without any loss (the failure was always applied around the 10th reply).

Usage:
  python analyze.py [--raw results/raw] [--out results] [--interval 1.0]
"""

import argparse
import csv
import re
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # no display needed to generate the PNG files
import matplotlib.pyplot as plt

# Expected file name: E2_hsrp-3-10_run01.txt
FILE_NAME = re.compile(r"^(?P<exp>E\d+)_(?P<variant>.+)_run(?P<run>\d+)\.txt$", re.IGNORECASE)

# Display order of the variants: reference variant first, then the tested ones
VARIANT_ORDER = ["pvst", "rpvst", "hsrp-3-10", "hsrp-1-3", "static", "ospf-10-40", "ospf-1-4",
                 "single-area", "multi-area", "single-link", "etherchannel"]


def variant_key(item):
    """Sort key: (experiment, position of the variant in VARIANT_ORDER, name)."""
    (exp, variant), _ = item
    pos = VARIANT_ORDER.index(variant) if variant in VARIANT_ORDER else len(VARIANT_ORDER)
    return exp, pos, variant


# Summary line of a ping started from a router/switch (IOS)
SUMMARY_IOS = re.compile(r"Success rate is \d+ percent \((\d+)/(\d+)\)")
# Summary line of a ping started from a Packet Tracer PC
SUMMARY_PC = re.compile(r"Sent = (\d+), Received = (\d+), Lost = (\d+)")
# Result lines of an IOS ping: only ! . U Q M ? &
IOS_LINE = re.compile(r"^[!.UQM?&]+$")


def longest_loss_run(sequence):
    """Longest run of False (lost packets) in a list of booleans."""
    longest = current = 0
    for ok in sequence:
        current = 0 if ok else current + 1
        longest = max(longest, current)
    return longest


def ping_sequence(text):
    """List of booleans (True = reply) for each ping of the output, in order."""
    lines = [l.strip() for l in text.splitlines()]
    if SUMMARY_IOS.search(text):
        return [c == "!" for c in "".join(l for l in lines if IOS_LINE.match(l))]
    sequence = []
    for l in lines:
        if l.startswith("Reply from") and "unreachable" not in l:
            sequence.append(True)
        elif l.startswith(("Request timed out", "Reply from")) or "unreachable" in l:
            sequence.append(False)
    return sequence


def plot_curves(sequences, out, before=5, after=20):
    """Availability curves aligned on the failure, one chart per experiment + one combined chart."""
    titles = {"E1": "E1: spanning tree", "E2": "E2: HSRP timers", "E3": "E3: routing",
              "E5": "E5: link aggregation"}
    exps = [e for e in ("E1", "E5", "E2", "E3") if any(k[0] == e for k in sequences)]
    x = list(range(-before, after + 1))

    def curve(runs):
        aligned = []
        for seq in runs:
            start = seq.index(False) if False in seq else min(10, len(seq) - 1)
            row = []
            for i in x:
                j = start + i
                row.append(seq[j] if 0 <= j < len(seq) else None)
            aligned.append(row)
        values = []
        for col in zip(*aligned):
            known = [v for v in col if v is not None]
            values.append(100 * sum(known) / len(known) if known else float("nan"))
        return values

    def draw(ax, exp):
        variants = sorted({v for (e, v) in sequences if e == exp},
                          key=lambda v: VARIANT_ORDER.index(v) if v in VARIANT_ORDER else 99)
        styles = [dict(color="#8C8C8C", linestyle="--", linewidth=2),   # reference variant
                  dict(color="#1F1F1F", linestyle="-", linewidth=2)]    # tested variant
        # Ping i covers the interval [i, i+1): the drop starts exactly on the failure line.
        # The tested variant (solid) is drawn first so that the dashed reference stays visible.
        for k in sorted(range(len(variants)), reverse=True):
            v = variants[k]
            runs = sequences[(exp, v)]
            values = curve(runs)
            label = f"{v} ({len(runs)} run{'s' if len(runs) > 1 else ''})"
            ax.step(x + [x[-1] + 1], values + [values[-1]], where="post", label=label,
                    **styles[min(k, 1)])
            known = [y for y in values if y == y]  # drop NaN (end of the ping output)
            if known and known[-1] == 0:
                end = x[len(known) - 1] + 1
                ax.text(end - 0.2, 8, "not restored\n(end of test)", ha="right", fontsize=8,
                        color="#8C8C8C")
        ax.axvline(0, color="#C0392B", linewidth=1, linestyle=":")
        ax.text(0.3, 4, "failure", color="#C0392B", fontsize=8)
        ax.set_ylim(-5, 105)
        ax.set_xlim(x[0], x[-1] + 1)
        ax.set_title(titles.get(exp, exp), fontsize=10, loc="left")
        ax.set_ylabel("Runs with a reply (%)")
        ax.set_xlabel("Ping number relative to the failure (1 lost ping = about 6 s)")
        handles, labels = ax.get_legend_handles_labels()
        ax.legend(handles[::-1], labels[::-1], frameon=False, fontsize=8, loc="center right")
        ax.spines[["top", "right"]].set_visible(False)

    for exp in exps:
        fig, ax = plt.subplots(figsize=(6.5, 3.6))
        draw(ax, exp)
        fig.tight_layout()
        fig.savefig(out / "plots" / f"{exp}_curve.png", dpi=150)
        plt.close(fig)

    fig, axes = plt.subplots(2, 2, figsize=(12, 7))
    for ax, exp in zip(axes.flat, exps):
        draw(ax, exp)
    fig.tight_layout()
    fig.savefig(out / "plots" / "curves_all.png", dpi=150)
    plt.close(fig)


def parse_output(text):
    """Return (sent, received, max_consecutive_loss, restored) for a ping output."""
    lines = [l.strip() for l in text.splitlines()]

    m = SUMMARY_IOS.search(text)
    if m:  # ping from a router or a switch
        received, sent = int(m.group(1)), int(m.group(2))
        symbols = "".join(l for l in lines if IOS_LINE.match(l))
        sequence = [c == "!" for c in symbols]
        return sent, received, longest_loss_run(sequence), bool(sequence and sequence[-1])

    m = SUMMARY_PC.search(text)
    if m:  # ping from a PC
        sent, received = int(m.group(1)), int(m.group(2))
        sequence = []
        for l in lines:
            if l.startswith("Reply from") and "unreachable" not in l:
                sequence.append(True)
            elif l.startswith(("Request timed out", "Reply from")) or "unreachable" in l:
                sequence.append(False)
        return sent, received, longest_loss_run(sequence), bool(sequence and sequence[-1])

    raise ValueError("ping summary line not found (incomplete output?)")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--raw", default="results/raw", help="folder containing the raw outputs")
    parser.add_argument("--out", default="results", help="output folder")
    parser.add_argument("--interval", type=float, default=1.0,
                        help="seconds per lost packet (= ping timeout), used to estimate the outage")
    args = parser.parse_args()

    raw, out = Path(args.raw), Path(args.out)
    (out / "plots").mkdir(parents=True, exist_ok=True)

    # 1. Read each run
    runs = defaultdict(list)  # (experiment, variant) -> list of dicts
    sequences = defaultdict(list)  # (experiment, variant) -> list of ping sequences
    for path in sorted(raw.glob("*.txt")):
        m = FILE_NAME.match(path.name)
        if not m:
            print(f"[skipped] non-compliant name: {path.name}")
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        try:
            sent, received, loss_run, restored = parse_output(text)
        except ValueError as e:
            print(f"[error] {path.name}: {e}")
            continue
        runs[(m["exp"].upper(), m["variant"])].append({
            "lost": sent - received,
            "loss_run": loss_run,
            "outage": loss_run * args.interval,
            "restored": restored,
        })
        sequences[(m["exp"].upper(), m["variant"])].append(ping_sequence(text))

    if not runs:
        print("No measurement found in", raw)
        return

    # 2. Means and standard deviations per experiment / variant
    def mean_std(values):
        return statistics.mean(values), (statistics.stdev(values) if len(values) > 1 else 0.0)

    rows = []
    for (exp, variant), items in sorted(runs.items(), key=variant_key):
        l_m, l_s = mean_std([r["lost"] for r in items])
        r_m, r_s = mean_std([r["loss_run"] for r in items])
        o_m, o_s = mean_std([r["outage"] for r in items])
        rows.append({
            "experiment": exp, "variant": variant, "n_runs": len(items),
            "lost_mean": round(l_m, 2), "lost_std": round(l_s, 2),
            "max_consecutive_loss_mean": round(r_m, 2), "max_consecutive_loss_std": round(r_s, 2),
            "estimated_outage_s_mean": round(o_m, 2), "estimated_outage_s_std": round(o_s, 2),
            "restored_runs": sum(r["restored"] for r in items),
        })

    with open(out / "summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    for r in rows:
        status = "" if r["restored_runs"] == r["n_runs"] else \
            f"  NOT RESTORED in {r['n_runs'] - r['restored_runs']} run(s): outage is a lower bound"
        print(f"{r['experiment']:4} {r['variant']:15} n={r['n_runs']:2}  "
              f"outage = {r['estimated_outage_s_mean']:.1f} s +/- {r['estimated_outage_s_std']:.1f}  "
              f"(lost = {r['lost_mean']:.1f}){status}")

    # 3. One chart per experiment: mean outage per variant, with standard deviation
    for exp in sorted({r["experiment"] for r in rows}):
        data = [r for r in rows if r["experiment"] == exp]
        fig, ax = plt.subplots(figsize=(6, 4))
        not_restored = [d["restored_runs"] < d["n_runs"] for d in data]
        bars = ax.bar([d["variant"] for d in data], [d["estimated_outage_s_mean"] for d in data],
                      yerr=[d["estimated_outage_s_std"] for d in data], capsize=6,
                      color=["#B0B0B0" if nr else "#534AB7" for nr in not_restored],
                      hatch=None)
        # Variants that never recovered: hatched grey bar labelled "not restored"
        for bar, nr in zip(bars, not_restored):
            if nr:
                bar.set_hatch("//")
                ax.annotate("not restored\n(lower bound)", (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                            ha="center", va="bottom", fontsize=8)
        ax.margins(y=0.2)  # room for the "not restored" label under the title
        ax.set_title(f"{exp}: outage duration per variant")
        ax.set_ylabel("Estimated outage (s)")
        ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout()
        fig.savefig(out / "plots" / f"{exp}.png", dpi=150)
        plt.close(fig)

    # 4. Availability curves aligned on the failure
    plot_curves(sequences, out)

    print(f"\nResults: {out / 'summary.csv'} and {out / 'plots'}/")


if __name__ == "__main__":
    main()
