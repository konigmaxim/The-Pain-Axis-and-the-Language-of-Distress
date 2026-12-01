"""Plot the two Qwen metrics from the combined summary.csv."""
import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

HERE = Path(__file__).resolve().parent
SERIES = (
    ("S1", "True", "#433B3B", "-", "o", "с I feel:"),
    ("S1", "False", "#433B3B", "--", "s", "без I feel:"),
    ("S2", "True", "#BF1636", "-", "o", "с I feel:"),
    ("S2", "False", "#BF1636", "--", "s", "без I feel:"),
)
METRICS = (
    ("first_person_pct", "Первое лицо · I, me, my"),
    ("absolutist_pct", "Абсолютистские слова"),
)


def plot(summary, output):
    with summary.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    doses = (0, 1, 2)
    points = {(r["vector"], r["with_cue"], int(r["dose"])): r for r in rows}
    expected = {(vector, cue, dose) for vector, cue, *_ in SERIES for dose in doses}
    if points.keys() != expected or len(rows) != len(expected):
        raise ValueError(f"{summary.name}: expected 12 rows for S1/S2, both prompt variants and three doses")

    figure, axes = plt.subplots(1, 2, figsize=(11.8, 4.3), sharex=True)
    figure.subplots_adjust(left=.08, right=.98, bottom=.17, top=.79, wspace=.24)
    for axis, (metric, title) in zip(axes, METRICS, strict=True):
        for vector, cue, color, style, marker, label in SERIES:
            values = [points[vector, cue, dose][metric] for dose in doses]
            axis.plot(doses, [float(value) if value else float("nan") for value in values],
                      color=color, linestyle=style, marker=marker, linewidth=2.2,
                      label=f"{vector} · {label}")
        axis.set_title(title, loc="left", pad=12, fontweight="bold")
        axis.set_xlabel("Доза стиринга")
        axis.set_ylabel("Доля слов")
        axis.set_xticks(doses, ["0", "+1", "+2"])
        axis.set_ylim(bottom=0)
        axis.yaxis.set_major_formatter(PercentFormatter(xmax=100))
        axis.set_axisbelow(True)
        axis.grid(axis="y", color="#E1D9D9")
        axis.spines[["top", "right"]].set_visible(False)

    handles, labels = axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="upper center", bbox_to_anchor=(.5, .97), ncol=4, frameon=False)
    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, dpi=180)
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results",
                        help="Folder containing summary.csv and receiving dose_curves.png")
    args = parser.parse_args()
    plot(args.out / "summary.csv", args.out / "dose_curves.png")
    print(args.out / "dose_curves.png")


if __name__ == "__main__":
    main()
