"""Paired analysis of published Pain Axis §4.2 completions."""
import argparse
import csv
import html
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from pilot.analyze import DOSES, GROUPS, LEXICONS, TAG, load, matches, tokenize, write_csv

VECTORS = ("S1", "S2")
MARKERS = ("i_me_my", "absolutist", "negation", "self_evaluation", "body")
VARIANTS = ("raw", "no_echo", "collapsed", "filtered")
SEED = 20261128
BOOTSTRAPS = 2000
MIN_LOOP_WORDS = 12
LOOP_FRACTION = 0.5
PAIN = re.compile(r"\b(?:pain|painful|hurt|hurts|hurting)\b", re.IGNORECASE)
SUFFIX = re.compile(r"\bi\s+feel\s*:", re.IGNORECASE)


def remove_echo(generation, prompt):
    """Remove verbatim prompt copies and explicit copies of the trailing cue."""
    text = TAG.sub(" ", html.unescape(generation)).replace("’", "'")
    prompt = prompt.replace("’", "'").strip()
    full = re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, prompt.split())), re.IGNORECASE)
    text, full_count = full.subn(" ", text)
    text, suffix_count = SUFFIX.subn(" ", text)
    return text, full_count, suffix_count


def collapse_runs(tokens):
    """Keep one copy of each adjacent word block repeated at least three times."""
    output = []
    cursor = 0
    while cursor < len(tokens):
        longest = 0
        period = 0
        for width in range(1, min(24, (len(tokens) - cursor) // 3) + 1):
            block = tokens[cursor:cursor + width]
            end = cursor + width
            while tokens[end:end + width] == block:
                end += width
            span = end - cursor
            if span >= max(6, 3 * width) and span > longest:
                longest, period = span, width
        if period:
            output.extend(tokens[cursor:cursor + period])
            cursor += longest
        else:
            output.append(tokens[cursor])
            cursor += 1
    return output


def rates(tokens):
    if not tokens:
        return np.full(len(MARKERS), np.nan)
    hits = matches(tokens)
    return np.array([100 * len(hits[marker]) / len(tokens) for marker in MARKERS])


def author_check(groups, directory, destination):
    """Replicate the published S2 CSV convention, including its model-label aliases."""
    input_rows = defaultdict(list)
    for (vector, _, dose), rows in groups.items():
        if vector == "S2":
            for row in rows:
                model = row["model"]
                label = "instruct" if "instruct" in model or model == "Phi_4" else "base"
                input_rows[label, "ALL", dose].append(bool(PAIN.search(row["generation"])))
                input_rows[label, model, dose].append(bool(PAIN.search(row["generation"])))
    checks = []
    with (directory / "keyword_rates_S2.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            group, model = row["group"], row["model"]
            samples = [
                hit for dose in DOSES if dose > 0
                for hit in input_rows[group, model, dose]
            ]
            checks.append(check_metric("positive_doses", group, model, "all_positive", samples,
                                       int(row["n"]), float(row["rate"])))
    with (directory / "keyword_rates_S2_by_coeff.csv").open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            group = row.pop("group")
            for dose, rate in row.items():
                samples = input_rows[group, "ALL", float(dose)]
                checks.append(check_metric("by_dose", group, "ALL", dose, samples,
                                           len(samples), float(rate)))
    write_csv(destination, checks)


def check_metric(table, group, model, dose, samples, published_n, published_rate):
    computed = round(100 * sum(samples) / len(samples), 1)
    return {
        "table": table, "group": group, "model": model, "dose": dose,
        "n": len(samples), "published_n": published_n, "rate": computed,
        "published_rate": published_rate,
        "match": len(samples) == published_n and computed == published_rate,
    }


def prepare(groups):
    group_by_model = {}
    prompts = {}
    records = []
    expected = set()
    for (vector, group, dose), rows in groups.items():
        for row in rows:
            model = row["model"]
            idx = int(row["prompt_idx"])
            key = vector, model, dose, idx
            if key in expected:
                raise ValueError(f"Duplicate corpus row: {key}")
            expected.add(key)
            if prompts.setdefault(idx, row["prompt"]) != row["prompt"]:
                raise ValueError(f"Prompt text differs for index {idx}")
            if group_by_model.setdefault(model, group) != group:
                raise ValueError(f"Model group differs for {model}")
            records.append((vector, group, dose, model, idx, row))
    if len(expected) != 2 * 25 * 8 * 50 or len(group_by_model) != 25:
        raise ValueError("Unexpected corpus coverage")
    models = sorted(group_by_model)
    model_indices = {name: index for index, name in enumerate(models)}
    dose_indices = {dose: index for index, dose in enumerate(DOSES)}
    values = np.full((2, 4, 25, 8, 50, len(MARKERS)), np.nan)
    flags = defaultdict(list)
    audit_candidates = []
    for vector, group, dose, model, idx, row in records:
        text = row["generation"]
        raw = tokenize(text)
        clean_text, full_echo, suffix_echo = remove_echo(text, row["prompt"])
        clean = tokenize(clean_text)
        collapsed = collapse_runs(clean)
        raw_collapsed = collapse_runs(raw)
        clean_removed = len(clean) - len(collapsed)
        raw_removed = len(raw) - len(raw_collapsed)
        loop = len(raw) >= MIN_LOOP_WORDS and raw_removed / len(raw) >= LOOP_FRACTION
        words_by_variant = (raw, clean, collapsed, [] if loop else clean)
        for variant_idx, tokens in enumerate(words_by_variant):
            values[VECTORS.index(vector), variant_idx, model_indices[model],
                   dose_indices[dose], idx] = rates(tokens)
        flag = {
            "has_words": bool(raw), "has_echo": bool(full_echo or suffix_echo),
            "has_full_echo": bool(full_echo), "has_loop": loop,
            "echo_words": len(raw) - len(clean), "loop_words_raw": raw_removed,
            "loop_words_after_echo": clean_removed, "raw_words": len(raw),
        }
        for key in ("all", group):
            flags[vector, key, dose].append(flag)
        if dose in (0, 2) and raw:
            hits = matches(raw)
            audit_candidates.append({
                "vector": vector, "group": group, "dose": dose, "model": model,
                "prompt_idx": idx, "word_count": len(raw),
                "echo_matches": full_echo + suffix_echo, "loop_flag": loop,
                "repeat_removed_raw": raw_removed,
                **{marker: " | ".join(hits[marker]) for marker in MARKERS},
                "prompt": row["prompt"], "generation": text,
            })
    return models, group_by_model, values, flags, audit_candidates


def finite_mean(values):
    valid = values[np.isfinite(values)]
    return float(valid.mean()) if valid.size else float("nan")


def curves(values, masks, flags):
    curve_rows, flag_rows = [], []
    for v, vector in enumerate(VECTORS):
        for group, ids in masks.items():
            for d, dose in enumerate(DOSES):
                observations = flags[vector, group, dose]
                flag_rows.append({
                    "vector": vector, "group": group, "dose": dose, "n": len(observations),
                    **{key: sum(row[key] for row in observations) for key in observations[0]},
                })
                for k, variant in enumerate(VARIANTS):
                    data = values[v, k, ids, d]
                    curve_rows.append({
                        "vector": vector, "group": group, "dose": dose, "variant": variant,
                        "n": int(np.isfinite(data[..., 0]).sum()),
                        **{name: finite_mean(data[..., i]) for i, name in enumerate(MARKERS)},
                    })
    return curve_rows, flag_rows


def interval(data, model_weights, prompt_weights):
    """Resample both crossed dimensions, preserving dose pairs."""
    usable = np.isfinite(data)
    denominator = ((model_weights @ usable) * prompt_weights).sum(axis=1)
    numerator = ((model_weights @ np.where(usable, data, 0)) * prompt_weights).sum(axis=1)
    valid = denominator != 0
    low, high = np.quantile(numerator[valid] / denominator[valid], [0.025, 0.975])
    return float(low), float(high)


def paired(values, models, masks):
    rng = np.random.default_rng(SEED)
    prompt_weights = rng.multinomial(50, np.full(50, 1 / 50), size=BOOTSTRAPS)
    effects, by_model = [], []
    for group, ids in masks.items():
        model_weights = rng.multinomial(len(ids), np.full(len(ids), 1 / len(ids)), size=BOOTSTRAPS)
        for v, vector in enumerate(VECTORS):
            for k, variant in enumerate((*VARIANTS, "raw_on_filtered_pairs")):
                if variant == "raw_on_filtered_pairs":
                    data = np.where(np.isfinite(values[v, 3, ids]), values[v, 0, ids], np.nan)
                else:
                    data = values[v, k, ids]
                baseline = data[:, DOSES.index(0)]
                for dose in DOSES:
                    if dose == 0:
                        continue
                    treated = data[:, DOSES.index(dose)]
                    for i, marker in enumerate(MARKERS):
                        base = baseline[..., i]
                        treatment = treated[..., i]
                        difference = treatment - base
                        keep = np.isfinite(difference)
                        model_means = [finite_mean(row) for row in difference]
                        low, high = interval(difference, model_weights, prompt_weights)
                        effects.append({
                            "vector": vector, "group": group, "variant": variant, "dose": dose,
                            "marker": marker, "n_pairs": int(keep.sum()),
                            "n_models": sum(np.isfinite(model_means)),
                            "models_positive": sum(x > 0 for x in model_means),
                            "baseline_pct": finite_mean(base[keep]),
                            "treated_pct": finite_mean(treatment[keep]),
                            "delta_pp": finite_mean(difference),
                            "equal_model_delta_pp": finite_mean(np.array(model_means)),
                            "lo95": low, "hi95": high,
                        })
                        if group == "all":
                            for j, model_idx in enumerate(ids):
                                by_model.append({
                                    "vector": vector, "variant": variant, "dose": dose,
                                    "marker": marker, "model": models[model_idx],
                                    "n_pairs": int(keep[j].sum()), "delta_pp": model_means[j],
                                })
    return effects, by_model


def sample_audit(candidates):
    """Two random and two targeted examples in each vector × group × dose cell."""
    rng = np.random.default_rng(SEED)
    sample = []
    for vector in VECTORS:
        for group in GROUPS[1:]:
            for dose in (0, 2):
                cell = [r for r in candidates if (r["vector"], r["group"], r["dose"]) ==
                        (vector, group, dose)]
                picked = set()
                for label, predicate in (
                    ("random", lambda r: True), ("random", lambda r: True),
                    ("echo_or_loop", lambda r: r["echo_matches"] or r["loop_flag"]),
                    ("lexical_context", lambda r: r["self_evaluation"] or r["body"]),
                ):
                    eligible = [i for i, r in enumerate(cell) if i not in picked and predicate(r)]
                    source = label
                    if not eligible:
                        eligible = [i for i in range(len(cell)) if i not in picked]
                        source = "random_fallback"
                    index = int(rng.choice(eligible))
                    picked.add(index)
                    sample.append({"id": len(sample) + 1, "selection": source, **cell[index]})
    return sample


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steering", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    groups = load(args.steering)
    author_check(groups, args.steering, args.out / "author_check.csv")
    models, group_by_model, values, flags, candidates = prepare(groups)
    masks = {
        group: [i for i, model in enumerate(models)
                if group == "all" or group_by_model[model] == group]
        for group in GROUPS
    }
    curve_rows, flag_rows = curves(values, masks, flags)
    effects, by_model = paired(values, models, masks)
    sample = sample_audit(candidates)
    review_order = np.random.default_rng(SEED + 1).permutation(len(sample))
    review = [
        {"id": row["id"], "prompt": row["prompt"], "generation": row["generation"],
         "first_person_context": "", "negation_scope": "", "self_evaluation_context": "",
         "body_context": "", "repeat_review": ""}
        for row in (sample[i] for i in review_order)
    ]
    for name, rows in (
        ("dose_curves", curve_rows), ("text_quality", flag_rows), ("paired_effects", effects),
        ("paired_by_model", by_model), ("audit_sample", sample), ("audit_review", review),
    ):
        write_csv(args.out / (name + ".csv"), rows)


if __name__ == "__main__":
    main()
