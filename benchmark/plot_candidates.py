import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter


def plot(source, destination):
    report = json.loads(source.read_text())
    fig, ax = plt.subplots(figsize=(8.8, 3.5))
    fig.subplots_adjust(left=.29, right=.93, top=.73, bottom=.24)
    fig.text(.071, .91, "Candidate examinations avoided by R-tree", color="#111827", fontsize=17, weight="bold")
    fig.text(.071, .82, "Audit rerun · 12 windows per cohort · exact methods agreed on result order",
             color="#475569", fontsize=9.5)
    for index, cohort in enumerate(report["corpora"]):
        indexed = cohort["methods"]["indexed"]["examined"]
        scanned = cohort["methods"]["scan"]["examined"]
        pruned = 100 * (1 - indexed / scanned)
        kind = "real" if cohort["kind"] == "real" else "synthetic"
        ax.barh(index, pruned, height=.48, color="#0f766e" if kind == "real" else "#64748b")
        ax.text(pruned - 1.5, index, f"{pruned:.1f}%", color="white", ha="right", va="center", weight="bold")
        ax.text(pruned + 1.5, index, f"{indexed:,} / {scanned:,} examined", color="#334155", va="center", fontsize=9)
        ax.text(-3, index, f"{cohort['scenes']:,} {kind} scenes", color="#111827", ha="right", va="center")
    ax.set(yticks=[], xlim=(0, 110), xticks=[0, 25, 50, 75, 100], xlabel="Share avoided relative to full scan")
    ax.invert_yaxis()
    ax.xaxis.set_major_formatter(PercentFormatter())
    ax.grid(axis="x", color="#d7e1e8", linewidth=.8)
    ax.set_axisbelow(True)
    ax.spines[:].set_visible(False)
    fig.savefig(destination, dpi=175, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    plot(root / "docs/audit/benchmark.json", root / "docs/benchmark/candidates.png")
