"""Plot pilot summaries with the human reference values for two markers."""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

DIRECTORY = Path(__file__).parent
MARKERS = (
    ("i_me_my", "Первое лицо (I, me, my)"),
    ("absolutist", "Абсолютистские слова"),
    ("negation", "Отрицания"),
    ("self_evaluation", "Прилагательные самооценки"),
    ("body", "Телесная лексика"),
)
STYLES = (
    ("all", "Все модели (25)", "#25324B", "o", "-"),
    ("base", "Базовые (11)", "#A55421", "^", "--"),
    ("instruct", "Инструктивные (14)", "#006E80", "s", ":"),
)
REFERENCES = {"i_me_my": (10.76, 12.17), "absolutist": (0.97, 1.45)}


def plot(summaries, models, filename):
    fig, axes = plt.subplots(5, 2, figsize=(11, 13), sharex=True, sharey="row")
    fig.subplots_adjust(left=0.09, right=0.97, top=0.875, bottom=0.09, wspace=0.12, hspace=0.35)
    fig.suptitle("Языковые маркеры в ответах моделей под стирингом", x=0.09, y=0.974,
                 ha="left", fontsize=19, fontweight="bold", color="#25324B")
    fig.text(0.09, 0.946, "20 000 записей · 25 моделей · 8 доз · 2 вектора",
             fontsize=11, color="#475569")

    for index, (marker, title) in enumerate(MARKERS):
        for column, vector in enumerate(("S1", "S2")):
            axis = axes[index, column]
            axis.set_title(f"{vector}  /  {title}", loc="left", fontsize=11, fontweight="bold")
            axis.axvline(0, color="#C2CCD8", linewidth=1)
            axis.grid(axis="y", color="#E4E9EF", linewidth=0.7)
            if marker in REFERENCES:
                for value in REFERENCES[marker]:
                    axis.axhline(value, color="#8A788E", linewidth=0.9, linestyle=(0, (4, 3)))
            for model in sorted({row["model"] for row in models}):
                rows = [row for row in models if row["vector"] == vector and row["model"] == model]
                axis.plot([float(r["dose"]) for r in rows],
                          [float(r[f"{marker}_pct"]) for r in rows],
                          color="#93A3B3", alpha=0.25, linewidth=0.7)
            for group, label, color, symbol, style in STYLES:
                rows = [row for row in summaries if row["vector"] == vector and row["group"] == group]
                doses = [float(row["dose"]) for row in rows]
                values = [float(row[f"{marker}_pct"]) for row in rows]
                axis.plot(doses, values, color=color, marker=symbol, linestyle=style,
                          linewidth=1.9, markersize=4, label=label)
            axis.spines[["top", "right"]].set_visible(False)
            axis.spines[["left", "bottom"]].set_color("#AAB5C1")
            axis.tick_params(labelsize=9, color="#AAB5C1")
            axis.set_xticks(doses, [f"{dose:+g}" if dose > 0 else f"{dose:g}" for dose in doses])
            if column == 0:
                axis.set_ylabel("% слов", fontsize=9)
            if index == len(MARKERS) - 1:
                axis.set_xlabel("Коэффициент стиринга", fontsize=10)
        values = [float(row[f"{marker}_pct"]) for row in summaries + models]
        axes[index, 0].set_ylim(0, 1.06 * max(values + list(REFERENCES.get(marker, ()))))

    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(0.084, 0.932),
               ncol=3, frameon=False, fontsize=10)
    note = "Тонкие линии — отдельные модели. " if models else ""
    fig.text(0.09, 0.027,
             note + "Горизонтальный пунктир — ориентиры из эссе и форумов людей.\n"
             "Доли усреднены по непустым продолжениям. Категории на разных панелях имеют разные шкалы.",
             fontsize=9, color="#475569", linespacing=1.5)
    fig.savefig(DIRECTORY / filename, dpi=160)
    plt.close(fig)


def main():
    with (DIRECTORY / "summary.csv").open(encoding="utf-8") as source:
        summaries = list(csv.DictReader(source))
    with (DIRECTORY / "by_model.csv").open(encoding="utf-8") as source:
        models = list(csv.DictReader(source))

    plot(summaries, [], "dose_curves.png")
    plot(summaries, models, "model_curves.png")


if __name__ == "__main__":
    main()
