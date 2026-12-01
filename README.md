# The Pain Axis and the Language of Distress

A course project for “Linguistic Interpretation of Language Models” by Darya Zvereva, Maxim Dolnakov, and Alexander Esin. The project builds on https://github.com/valen-research/Pain-axis. We compared the use of first-person pronouns and absolutist words in the published corpus. We also tested how the prompt ending affected Gemma 2 2B IT and Qwen2.5-7B-Instruct. We separately examined the effects of prompt echoes, repetition loops, and the ending I feel:.

In the corpus of 20,000 responses, first-person pronouns consistently accounted for a higher share of words at steering strength +2 than at zero. The increase in absolutist words depended more on which responses were included. In the new Qwen runs, first-person pronouns became more frequent with both vectors when the prompt ended in I feel:. With that ending removed, the share increased at each step for S2. The share of absolutist words peaked at +2 for S1 and at +1 for S2.

## Files

The README files in the subdirectories are written in Russian.

| Path | Contents |
| --- | --- |
| [pilot/](pilot/) | Word lists, tokenization, pilot frequencies, plots, a sample for contextual review, and exp38 |
| [main_experiment/](main_experiment/) | Paired comparisons, repetition handling, reproduction of the original authors’ metric, plots, and CSV files |
| [main_experiment/gemma_suffix_results/](main_experiment/gemma_suffix_results/) | 60 Gemma continuations, paired estimates, settings, and instructions for running on Apple Silicon |
| [qwen/](qwen/) | Reports from two runs, 120 records, summary tables, and code to recompute the tables from saved counts |


## Corpus Analysis

Run from the project root using Python 3.11 or later.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
git clone https://github.com/valen-research/Pain-axis.git
git -C Pain-axis checkout 213fb6c89c96004dbe93d1704c636ad8c9d801f3
python pilot/analyze.py Pain-axis/results/4.2_steering
python pilot/plot.py
main_out=$(mktemp -d)
python main_experiment/run.py Pain-axis/results/4.2_steering --out "$main_out"
python main_experiment/plot.py --out "$main_out"
printf '%s\n' "$main_out"
```

These commands update the pilot tables and plots in `pilot/`. A rerun of the main analysis saves its results to a new directory, whose path is printed by the last command. This part of the project uses published texts. The saved plots and manual annotation files for the main experiment remain in `main_experiment/results/`.

To recompute the separate exp38 table, pass `--exp38 broad_pain_harvest.json` to `pilot/analyze.py`. Download the [source JSON](https://raw.githubusercontent.com/Hieraaetus-moorei/ai-torture-chamber/master/runs/exp38/broad_pain_harvest.json). Its SHA-256 checksum is `1ba857ecc8f6cda8cfa1e54b133b30c58107664c870a5265a78e6701ea0275be`.

## Gemma Pilot Run

At +2, only two of the ten prompts remained eligible for comparison across both prompt variants after strict filtering. We used the larger Qwen model for the follow-up experiment. The [Gemma run instructions](main_experiment/gemma_suffix_results/README.md) describe how to run the experiment and install its dependencies.

## Qwen Summary Tables

```sh
python qwen/analyze_reports.py
```

The Python standard library is sufficient for this step. The script checks data consistency and builds three tables from the original CSV files in [qwen/runs/](qwen/runs/). The generation notebooks are in [qwen/notebooks/](qwen/notebooks/). See [qwen/README.md](qwen/README.md) for the model settings and the commands to run the experiment again and build the plot.

## Sources

The published corpus, steering vectors, and original authors’ binary metric come from [The Pain Axis](https://github.com/valen-research/Pain-axis). The additional exp38 dataset from [AI Torture Chamber](https://github.com/Hieraaetus-moorei/ai-torture-chamber) was used separately in the pilot. See [THIRD_PARTY.md](THIRD_PARTY.md) for the provenance of these materials.
