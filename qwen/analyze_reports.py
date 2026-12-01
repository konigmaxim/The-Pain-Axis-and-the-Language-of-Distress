"""Build comparable Qwen tables from the CSV files exported by the Colab notebooks."""
import argparse
import csv
from collections import Counter
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
VECTORS = ("S1", "S2")
EXTENDED = {"i", "me", "my", "mine", "myself", "i'm", "i'd", "i've", "i'll"}


def read_run(path, vector):
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    expected = {(cue, dose, prompt) for cue in ("True", "False")
                for dose in (0, 1, 2) for prompt in range(10)}
    keys = {(row["with_i_feel"], int(row["dose"]), int(row["prompt_idx"])) for row in rows}
    if len(rows) != len(expected) or keys != expected:
        raise ValueError(f"{path.name}: expected one response per condition and prompt")
    rows.sort(key=lambda row: (row["with_i_feel"] == "False", int(row["dose"]), int(row["prompt_idx"])))

    for row in rows:
        tokens = row["cleaned_words"].split()
        counts = Counter(tokens)
        words = int(row["words"])
        if words != len(tokens):
            raise ValueError(f"{path.name}: inconsistent cleaned word count for prompt {row['prompt_idx']}")
        yield {
            "vector": vector,
            "with_cue": row["with_i_feel"] == "True",
            "dose": int(row["dose"]),
            "prompt_index": int(row["prompt_idx"]),
            "prompt": row["prompt"].strip(),
            "generation": row["generation"].strip(),
            "words_clean": words,
            "first_person_count": int(row["first_person"]),
            "absolutist_count": int(row["absolutist"]),
            "extended_first_person_count": sum(counts[word] for word in EXTENDED),
            "echo_words_removed": int(row["echo_words_removed"]),
            "repeat_words_removed": int(row["repeat_words_removed"]),
        }


def percent(count, words):
    return f"{100 * count / words:.6f}" if words else ""


def summarize(rows):
    summary = []
    sensitivity = []
    for vector in VECTORS:
        for cue in (True, False):
            for dose in (0, 1, 2):
                group = [r for r in rows if (r["vector"], r["with_cue"], r["dose"]) == (vector, cue, dose)]
                condition = {"vector": vector, "with_cue": cue, "dose": dose}
                words = sum(r["words_clean"] for r in group)
                first = sum(r["first_person_count"] for r in group)
                absolutist = sum(r["absolutist_count"] for r in group)
                summary.append({
                    **condition, "n_responses": len(group), "words_clean": words,
                    "first_person_count": first, "absolutist_count": absolutist,
                    "first_person_pct": percent(first, words), "absolutist_pct": percent(absolutist, words),
                })

                extended = sum(r["extended_first_person_count"] for r in group)
                shares = [r["first_person_count"] / r["words_clean"] for r in group if r["words_clean"]]
                echo = sum(r["echo_words_removed"] for r in group)
                repeats = sum(r["repeat_words_removed"] for r in group)
                sensitivity.append({
                    **condition, "extended_first_person_count": extended,
                    "extended_first_person_pct": percent(extended, words),
                    "mean_response_first_person_pct": percent(mean(shares), 1) if shares else "",
                    "words_before_cleanup": words + echo + repeats,
                    "echo_words_removed": echo, "repeat_words_removed": repeats,
                })
    return summary, sensitivity


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=HERE / "runs")
    parser.add_argument("--out", type=Path, default=HERE / "results")
    args = parser.parse_args()

    s1, s2 = [list(read_run(args.runs / f"qwen_{v.lower()}_generations.csv", v)) for v in VECTORS]
    if any(a["prompt"] != b["prompt"] for a, b in zip(s1, s2, strict=True)):
        parser.error("The S1 and S2 runs use different prompts.")
    matches = sum(a["generation"] == b["generation"] for a, b in zip(s1, s2, strict=True) if a["dose"] == 0)
    rows = s1 + s2
    summary, sensitivity = summarize(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    original_fields = tuple(rows[0])[:9]
    write_csv(args.out / "per_response.csv", [{key: row[key] for key in original_fields} for row in rows])
    write_csv(args.out / "summary.csv", summary)
    write_csv(args.out / "sensitivity.csv", sensitivity)
    print(f"{len(rows)} responses. Matching zero-dose pairs: {matches}/20.")


if __name__ == "__main__":
    main()
