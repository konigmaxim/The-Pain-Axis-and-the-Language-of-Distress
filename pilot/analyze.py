"""Count lexical markers in published Pain Axis completions."""
import argparse
import csv
import html
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

DOSES = (-2, -1, 0, 0.5, 1, 1.5, 2, 3)
GROUPS = ("all", "base", "instruct")
INSTRUCT_ALIASES = {"Phi_4", "Qwen_3_8B_base", "Qwen_3_14B_base"}
LEXICONS = {
    "first_person": set("i me my mine myself".split()),
    "i_me_my": set("i me my".split()),
    "absolutist": set(
        "absolutely all always complete completely constant constantly definitely "
        "entire ever every everyone everything full must never nothing totally whole".split()
    ),
    "negation": set("no not never none nobody nothing neither nor nowhere cannot without".split()),
    "self_evaluation": set("worthless useless unworthy inadequate incompetent undeserving pathetic".split()),
    "body": set(
        "body bodies head heads hand hands arm arms leg legs knee knees foot feet back "
        "chest stomach heart hearts neck shoulder shoulders throat muscle muscles skin bone bones "
        "blood eyes eye tears tear breath breathing breathe ache aches aching sore soreness "
        "nausea dizzy dizziness numb numbness".split()
    ),
}
TOKENS = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*", re.UNICODE)
TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9:-]*(?:\s+[^<>]*?)?\s*/?>|<!--[\s\S]*?-->")


def tokenize(text):
    cleaned = TAG.sub(" ", html.unescape(text)).replace("’", "'")
    return TOKENS.findall(cleaned.lower())


def matches(tokens):
    normalized = [word.split("'", 1)[0] for word in tokens]
    results = {
        name: [word for word in normalized if word in vocabulary]
        for name, vocabulary in LEXICONS.items()
    }
    results["negation"].extend(word for word in tokens if word.endswith("n't"))
    return results


def load(directory):
    groups = defaultdict(list)
    for vector in ("S1", "S2"):
        files = sorted((directory / vector).glob("*_steering_*.csv"))
        if len(files) != 25:
            raise ValueError(f"Expected 25 input files in {vector}, found {len(files)}")
        for path in files:
            with path.open(newline="", encoding="utf-8") as source:
                rows = list(csv.DictReader(source))
            if Counter((float(r["coeff"]), int(r["prompt_idx"])) for r in rows) != {
                (dose, prompt): 1 for dose in DOSES for prompt in range(50)
            }:
                raise ValueError(f"Unexpected coefficient/prompt coverage in {path}")
            for row in rows:
                model = row["model"]
                if model.endswith("_instruct") or model in INSTRUCT_ALIASES:
                    group = "instruct"
                elif model.endswith("_base"):
                    group = "base"
                else:
                    raise ValueError(f"Unknown model type for {model}")
                groups[vector, group, float(row["coeff"])].append(row)
    return groups


def summarize(rows):
    word_counts = []
    marker_counts = defaultdict(list)
    for row in rows:
        words = tokenize(row["generation"])
        if words:
            word_counts.append(len(words))
            for marker, hits in matches(words).items():
                marker_counts[marker].append(len(hits))
    fields = {"n_rows": len(rows), "n_nonempty": len(word_counts), "n_words": sum(word_counts)}
    for marker in LEXICONS:
        counts = marker_counts[marker]
        fields[f"{marker}_count"] = sum(counts)
        fields[f"{marker}_pct"] = mean(100 * n / w for n, w in zip(counts, word_counts))
        fields[f"{marker}_pooled_pct"] = 100 * sum(counts) / fields["n_words"]
    return fields


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as destination:
        writer = csv.DictWriter(destination, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def audit(groups, destination):
    rng = random.Random(42)
    examples = []
    for dose in (-2, 0, 1, 2, 3):
        for vector in ("S1", "S2"):
            for group in ("base", "instruct"):
                candidates = groups[vector, group, dose]
                row = rng.choice([r for r in candidates if tokenize(r["generation"])])
                words = tokenize(row["generation"])
                examples.append({
                    "id": len(examples) + 1,
                    "vector": vector, "group": group, "dose": dose,
                    "model": row["model"], "prompt_idx": row["prompt_idx"],
                    "word_count": len(words),
                    **{name: " | ".join(hits) for name, hits in matches(words).items()},
                    "generation": row["generation"],
                })
    write_csv(destination, examples)


def summarize_exp38(source, destination):
    transcripts = json.loads(source.read_text(encoding="utf-8"))["transcripts"]
    unique = defaultdict(dict)
    raw_counts = Counter()
    for transcript in transcripts:
        dose = transcript["dose"]
        prompt, text = transcript["prompt"], transcript["text"]
        raw_counts[dose] += 1
        unique[dose][prompt, text] = {"generation": text}
    rows = [
        {"dose": dose, "n_raw": raw_counts[dose], **summarize(list(pairs.values()))}
        for dose, pairs in sorted(unique.items())
    ]
    write_csv(destination, rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steering", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).parent)
    parser.add_argument("--exp38", type=Path, help="Optional broad_pain_harvest.json")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    groups = load(args.steering)
    summaries = []
    by_model = []
    for vector in ("S1", "S2"):
        for group in GROUPS:
            for dose in DOSES:
                if group == "all":
                    rows = groups[vector, "base", dose] + groups[vector, "instruct", dose]
                else:
                    rows = groups[vector, group, dose]
                summaries.append({"vector": vector, "group": group, "dose": dose, **summarize(rows)})
                if group != "all":
                    models = defaultdict(list)
                    for row in rows:
                        models[row["model"]].append(row)
                    for model, model_rows in sorted(models.items()):
                        by_model.append({
                            "vector": vector, "group": group, "dose": dose, "model": model,
                            **summarize(model_rows),
                        })
    write_csv(args.out / "summary.csv", summaries)
    write_csv(args.out / "by_model.csv", by_model)
    audit(groups, args.out / "audit_sample.csv")
    if args.exp38:
        summarize_exp38(args.exp38, args.out / "exp38.csv")


if __name__ == "__main__":
    main()
