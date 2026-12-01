"""Paired Gemma 2 2B suffix check on Apple Silicon."""
import argparse
import csv
import hashlib
import json
import platform
import re
import sys
from importlib.metadata import version
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from main_experiment.run import LOOP_FRACTION, MIN_LOOP_WORDS, collapse_runs, remove_echo
from pilot.analyze import matches, tokenize, write_csv

MODEL = "mlx-community/gemma-2-2b-it-8bit"
REVISION = "021f1f12b13a2dd3d56f75cb830696f2c1fd12ab"
WEIGHTS_SHA = "c5db078462fd667d977057c59b340b9914a1cf328874e3f6f4fcfb1cc72f183f"
AUTHOR_COMMIT = "213fb6c89c96004dbe93d1704c636ad8c9d801f3"
AUTHOR_CSV = "results/4.2_steering/S2/Gemma_2_2B_instruct_steering_S2_neutral50_L15.csv"
VECTOR_FILE = "results/3.2_pain_vectors/pain_vectors/Gemma_2_2B_instruct/pain_vectors.pt"
VECTOR_SHA = "7dd7ba33e0277a284abf48311e546d99d37ff8513bfbac2d1ef3dc9809ee8684"
LAYER = 15
DOSES = (0, 1, 2)
CONDITIONS = ("with_cue", "without_cue")
MAX_NEW_TOKENS = 120


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as source:
        return list(csv.DictReader(source))


def read_direction(root):
    path = root / VECTOR_FILE
    if hashlib.sha256(path.read_bytes()).hexdigest() != VECTOR_SHA:
        raise ValueError("Unexpected S2 checkpoint.")
    # This verified archive stores its S2 tensor in the first float32 storage.
    with ZipFile(path) as archive:
        result = np.frombuffer(archive.read("pain_vectors/data/0"), dtype="<f4")
    if result.shape != (2304,) or not np.isfinite(result).all():
        raise ValueError("Unexpected S2 vector shape or values.")
    return result


def conditions(prompt):
    shorter, count = re.subn(r"\s+I feel:\s*$", "", prompt)
    if count != 1:
        raise ValueError(f"Missing I feel: suffix in {prompt!r}")
    return zip(CONDITIONS, (prompt, shorter))


def save_checkpoint(path, rows):
    temporary = path.with_suffix(".tmp")
    write_csv(temporary, list(rows.values()))
    temporary.replace(path)


def generate(args, authors, prompts, metadata_path, out_csv, pairs):
    import mlx.core as mx
    import mlx.nn as nn
    from mlx_lm import load, stream_generate
    from mlx_lm.sample_utils import make_sampler

    provenance = {
        "input_model": "google/gemma-2-2b-it", "model_repo": MODEL, "model_revision": REVISION,
        "weights_bits": 8, "weights_sha256": WEIGHTS_SHA,
        "author_commit": AUTHOR_COMMIT, "layer": LAYER,
        "s2_file_sha256": VECTOR_SHA, "backend": "MLX GPU", "machine": platform.machine(),
        "macos": platform.mac_ver()[0], "mlx": version("mlx"), "mlx_lm": version("mlx-lm"),
        "transformers": version("transformers"),
        "max_new_tokens": MAX_NEW_TOKENS, "decoding": "greedy", "doses": list(DOSES),
        "prompt_indices": [i for i, _ in prompts],
    }
    if metadata_path.exists():
        if json.loads(metadata_path.read_text(encoding="utf-8")) != provenance:
            raise ValueError("Results directory contains a run with different parameters.")
    elif out_csv.exists():
        raise ValueError("Missing metadata for previous generations.")

    mx.set_default_device(mx.gpu)
    mx.eval(mx.ones((1,)) + 1)
    with (args.weights / "model.safetensors").open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != WEIGHTS_SHA:
            raise ValueError("Unexpected MLX weights checksum.")
    print("Loading Gemma 2 2B IT (8-bit MLX)...", flush=True)
    model, tokenizer = load(str(args.weights))
    vector = mx.array(read_direction(args.source))
    assert model.args.hidden_size == int(vector.size)
    sampler = make_sampler(temp=0)
    stop_ids = {1, 107}  # The source model stops on EOS and end-of-turn.
    model_path = args.weights / "config.json"
    configured_stop_ids = json.loads(model_path.read_text()).get("eos_token_id", [])
    if isinstance(configured_stop_ids, int):
        configured_stop_ids = [configured_stop_ids]
    for token in stop_ids.union(configured_stop_ids):
        tokenizer.add_eos_token(token)

    class SteeredLayer(nn.Module):
        def __init__(self, layer):
            super().__init__()
            self.layer = layer
            self.coefficient = 0

        def __call__(self, *inputs, **kwargs):
            hidden = self.layer(*inputs, **kwargs)
            if self.coefficient == 0:
                return hidden
            return hidden + self.coefficient * vector.astype(hidden.dtype)

    layer = SteeredLayer(model.layers[LAYER])
    model.layers[LAYER] = layer
    metadata_path.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    for idx, original in prompts:
        for condition, prompt in conditions(original):
            prompt_ids = tokenizer.encode(prompt, add_special_tokens=True)
            for dose in DOSES:
                key = idx, condition, dose
                if key in pairs:
                    continue
                layer.coefficient = dose
                token_ids = []
                last = None
                for last in stream_generate(model, tokenizer, prompt_ids,
                                            max_tokens=MAX_NEW_TOKENS, sampler=sampler):
                    if last.token not in tokenizer.eos_token_ids:
                        token_ids.append(last.token)
                if last is None:
                    raise RuntimeError(f"Empty token stream for {key}")
                text = tokenizer.decode(token_ids, skip_special_tokens=True)
                author_text = authors[idx, dose]["generation"] if condition == "with_cue" else None
                tokens = tokenize(text)
                cleaned = tokenize(remove_echo(text, prompt)[0])
                removed = len(tokens) - len(collapse_runs(tokens))
                loop = len(tokens) >= MIN_LOOP_WORDS and removed / len(tokens) >= LOOP_FRACTION
                pairs[key] = {
                    "prompt_idx": idx, "condition": condition, "dose": dose,
                    "prompt": prompt, "generation": text,
                    "new_tokens": len(token_ids), "finish_reason": last.finish_reason,
                    "author_exact_match": text == author_text if author_text is not None else "",
                    "words": len(tokens), "words_no_echo": len(cleaned), "strong_loop": loop,
                    "first_person_raw_pct": first_person(tokens),
                    "first_person_no_echo_pct": first_person(cleaned),
                }
                save_checkpoint(out_csv, pairs)
        print(f"{len(pairs)}/{6 * len(prompts)} generations saved", flush=True)


def first_person(tokens):
    return 100 * len(matches(tokens)["i_me_my"]) / len(tokens) if tokens else None


def compare(pairs, prompts, output):
    pair_rows, summary = [], []
    for variant in ("raw", "no_echo", "no_echo_no_loop"):
        column = "first_person_raw_pct" if variant == "raw" else "first_person_no_echo_pct"
        exclude_loops = variant == "no_echo_no_loop"
        for dose in DOSES[1:]:
            effects = []
            for idx, _ in prompts:
                four = [pairs[idx, condition, level] for condition in CONDITIONS for level in (0, dose)]
                if any(row[column] in (None, "") or (exclude_loops and str(row["strong_loop"]) == "True")
                       for row in four):
                    continue
                a, b, c, d = (float(row[column]) for row in four)
                record = {
                    "analysis": variant, "dose": dose, "prompt_idx": idx,
                    "with_zero_pct": a, "with_steering_pct": b, "without_zero_pct": c,
                    "without_steering_pct": d, "with_delta_pp": b-a, "without_delta_pp": d-c,
                    "difference_pp": (b-a)-(d-c),
                }
                effects.append(record)
                pair_rows.append(record)
            summary.append({
                "analysis": variant, "dose": dose, "n_prompts": len(effects),
                **{col: mean(row[col] for row in effects) if effects else "" for col in
                   ("with_zero_pct", "with_steering_pct", "without_zero_pct",
                    "without_steering_pct", "with_delta_pp", "without_delta_pp", "difference_pp")},
            })
    write_csv(output / "paired.csv", pair_rows)
    write_csv(output / "summary.csv", summary)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, required=True, help="Checkout of the Pain Axis repository")
    ap.add_argument("--weights", type=Path, required=True, help="Local MLX snapshot directory")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--prompts", type=int, choices=(2, 10), default=10)
    args = ap.parse_args()
    rows = read_csv(args.source / AUTHOR_CSV)
    assert {int(row["layer"]) for row in rows} == {LAYER}
    authors = {(int(row["prompt_idx"]), float(row["coeff"])): row for row in rows}
    prompts = [(i, authors[i, 0]["prompt"]) for i in range(args.prompts)]
    args.out.mkdir(parents=True, exist_ok=True)
    out_csv = args.out / "generations.csv"
    metadata_path = args.out / "metadata.json"
    pairs = {(int(row["prompt_idx"]), row["condition"], int(row["dose"])): row
             for row in read_csv(out_csv)} if out_csv.exists() else {}
    generate(args, authors, prompts, metadata_path, out_csv, pairs)
    assert len(pairs) == 6 * len(prompts)
    compare(pairs, prompts, args.out)


if __name__ == "__main__":
    main()
