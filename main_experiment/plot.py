"""Render the paired effects and remaining text coverage by dose."""
import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
VECTORS = ("S1", "S2")
STYLES = {
    "raw": ("Исходный текст", "#23334C", "o", "-"),
    "no_echo": ("Без эха", "#86682A", "s", "--"),
    "collapsed": ("Без эха, повторы свёрнуты", "#8F4974", "D", ":"),
    "filtered": ("Без эха и сильных зацикливаний", "#006B68", "^", "-."),
}
MARKERS = {
    "i_me_my": "Первое лицо (I, me, my)",
    "absolutist": "Абсолютистские слова",
    "negation": "Отрицания",
    "self_evaluation": "Самооценочные прилагательные",
    "body": "Телесная лексика",
}
X_TICKS = [-2, -1, 0, .5, 1, 1.5, 2, 3]
X_LABELS = ["−2", "−1", "0", "+0,5", "+1", "+1,5", "+2", "+3"]


def read(directory, name):
    with (directory / f"{name}.csv").open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def tidy(axis):
    axis.grid(axis="y", color="#E5EBEF", linewidth=.8)
    axis.spines[["top", "right"]].set_visible(False)
    axis.spines[["left", "bottom"]].set_color("#AAAFB9")
    axis.set_xticks(X_TICKS, X_LABELS)
    axis.tick_params(labelsize=9, color="#AAAFB9")


def paired_plot(rows, directory):
    fig, axes = plt.subplots(5, 2, figsize=(11, 12.5), sharex=True, sharey="row")
    fig.subplots_adjust(left=.105, right=.97, top=.86, bottom=.09, hspace=.40, wspace=.12)
    fig.suptitle("Как меняются языковые маркеры с дозой стиринга", x=.105, y=.974,
                 ha="left", fontsize=19, fontweight="bold", color="#23334C")
    fig.text(.105, .948, "25 моделей · парное сравнение с дозой 0 для одной подсказки",
             fontsize=11, color="#475569")
    for i, (marker, marker_title) in enumerate(MARKERS.items()):
        for j, vector in enumerate(VECTORS):
            axis = axes[i, j]
            axis.set_title(f"{vector}  /  {marker_title}", loc="left", fontsize=10.7,
                           fontweight="bold")
            axis.axhline(0, color="#9BA5B2", linewidth=1)
            axis.axvline(2, color="#D2DCE5", linewidth=1)
            for variant, (label, color, symbol, style) in STYLES.items():
                selected = [r for r in rows if r["group"] == "all" and
                            r["marker"] == marker and r["vector"] == vector and
                            r["variant"] == variant]
                points = {float(r["dose"]): float(r["delta_pp"]) for r in selected}
                points[0] = 0.0
                axis.plot(X_TICKS, [points[x] for x in X_TICKS], label=label, color=color,
                          marker=symbol, linestyle=style, linewidth=1.45, markersize=3.5)
            tidy(axis)
            if j == 0:
                axis.set_ylabel("Разница, п. п.", fontsize=9)
            if i == len(MARKERS) - 1:
                axis.set_xlabel("Коэффициент стиринга", fontsize=10)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(.099, .933),
               ncol=2, frameon=False, fontsize=9.5)
    fig.text(.105, .032, "Вертикальная линия отмечает основное сравнение с дозой +2. "
             "При фильтрации состав доступных пар меняется.", fontsize=9, color="#475569")
    fig.savefig(directory / "paired_curves.png", dpi=155)
    plt.close(fig)


def quality_plot(rows, directory):
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.1), sharey=True)
    fig.subplots_adjust(left=.10, right=.975, top=.73, bottom=.18, wspace=.14)
    fig.suptitle("Эхо подсказки и сильное зацикливание", x=.10, y=.95,
                 ha="left", fontsize=18, fontweight="bold", color="#23334C")
    for axis, vector in zip(axes, VECTORS):
        axis.set_title(vector, loc="left", fontweight="bold")
        selected = [row for row in rows if row["vector"] == vector and row["group"] == "all"]
        for key, label, color, symbol in (
            ("has_echo", "Эхо подсказки", "#86682A", "s"),
            ("has_loop", "Сильное зацикливание", "#006B68", "^"),
        ):
            axis.plot([float(row["dose"]) for row in selected],
                      [100 * int(row[key]) / int(row["n"]) for row in selected],
                      label=label, color=color, marker=symbol, linewidth=1.7, markersize=4)
        tidy(axis)
        axis.set_xlabel("Коэффициент стиринга")
    axes[0].set_ylabel("Доля записей, %")
    axes[0].set_ylim(bottom=0)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(.09, .885),
               ncol=2, frameon=False, fontsize=10)
    fig.savefig(directory / "text_quality.png", dpi=155)
    plt.close(fig)


def comparison_plot(rows, directory):
    labels = {"all": "Все", "base": "Базовые", "instruct": "Инструктивные"}
    fig, axes = plt.subplots(2, 2, figsize=(10.8, 5.9), sharex=True, sharey=True)
    fig.subplots_adjust(left=.16, right=.97, top=.77, bottom=.16, hspace=.62, wspace=.13)
    fig.suptitle("Что меняется после исключения зацикленных ответов",
                 x=.16, y=.95, ha="left", fontsize=17, fontweight="bold", color="#23334C")
    fig.text(.16, .894, "Сравнение дозы +2 с дозой 0 · две основные метрики",
             fontsize=10.5, color="#475569")
    for i, (marker, title) in enumerate(list(MARKERS.items())[:2]):
        for j, vector in enumerate(VECTORS):
            axis = axes[i, j]
            axis.set_title(f"{vector}  /  {title}", loc="left", fontsize=10, fontweight="bold")
            axis.axvline(0, color="#A8B2BE", linewidth=1)
            for variant, offset in (("raw", .13), ("filtered", -.13)):
                label, color, symbol, _ = STYLES[variant]
                for n, group in enumerate(labels):
                    row = next(r for r in rows if r["vector"] == vector and
                               r["group"] == group and r["marker"] == marker and
                               r["variant"] == variant and float(r["dose"]) == 2)
                    center, low, high = map(float, (row["delta_pp"], row["lo95"], row["hi95"]))
                    axis.hlines(n + offset, low, high, color=color, linewidth=1.3)
                    axis.plot(center, n + offset, marker=symbol, markersize=5, color=color,
                              label=label if n == 0 else None, linestyle="none")
            axis.set_yticks(range(len(labels)), list(labels.values()), fontsize=9)
            axis.set_ylim(2.5, -.5)
            axis.grid(axis="x", color="#E5EBEF", linewidth=.8)
            axis.spines[["top", "right", "left"]].set_visible(False)
            axis.spines["bottom"].set_color("#AAAFB9")
            axis.tick_params(length=0, labelsize=9)
            if i == 1:
                axis.set_xlabel("Разница, п. п.", fontsize=9)
    handles, names = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, names, loc="upper left", bbox_to_anchor=(.15, .873),
               ncol=2, frameon=False, fontsize=9.5)
    fig.text(.16, .04, "Точки — средние парные разницы, линии — 95% бутстрэп-интервалы. "
             "При фильтрации состав пар меняется.", fontsize=9, color="#475569")
    fig.savefig(directory / "main_comparison.png", dpi=175)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()
    effects = read(args.out, "paired_effects")
    paired_plot(effects, args.out)
    comparison_plot(effects, args.out)
    quality_plot(read(args.out, "text_quality"), args.out)


if __name__ == "__main__":
    main()
