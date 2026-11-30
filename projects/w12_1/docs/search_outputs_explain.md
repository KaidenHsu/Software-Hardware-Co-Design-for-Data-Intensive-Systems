# Search outputs

The Python script writes the summary and trial CSVs after all studies finish. The shell runner publishes the completed search under `output/`.

## `run_info.json`

Inspect [output/run_info.json](../output/run_info.json) for the run metadata. It records the Python and Optuna versions, the SHA-256 hashes of the input CSV and Python script, the configured seeds, the evidence description, and the number of parallel jobs.

## `search_summary.csv`

Inspect [output/search_summary.csv](../output/search_summary.csv) to compare studies. Each row identifies one study by `space`, `pattern`, `method`, and `seed`.

| Summary field | Calculation |
| --- | --- |
| `trials`, `unique`, `duplicates` | Total trials, distinct design keys visited, and total minus distinct. |
| `coverage` | Distinct keys visited divided by the number of designs in the block. |
| `configuration_recall` | Fraction of reference Pareto design keys also present in the observed Pareto set. |
| `pair_recall` | Fraction of distinct reference Pareto objective pairs also present in the observed frontier. |
| `non_global_front` | Count of observed non-dominated keys that are dominated when the full block is considered. |

For example, the measured clustered random search at seed 0 visits three distinct designs in four trials. Its summary reports one duplicate and coverage of `3 / 8 = 37.5%`.

## `search_trials.csv`

Inspect [output/search_trials.csv](../output/search_trials.csv) to see the individual evaluations. Filter by the same `space`, `pattern`, `method`, and `seed` to match a summary row.

| Trial fields | Meaning |
| --- | --- |
| `trial` | Zero-based trial number within the study. |
| `tile`, `policy` | Design chosen by the sampler. |
| `cycles`, `local_array_bytes` | Objective values for that design. Cycles are archived RTL counts in the measured space and analytical bounds in the model space. |
| `observed_front` | Whether Optuna included the trial in the study’s observed Pareto frontier. |

In the seed 0 example, trials 0 and 2 both choose a tile size of 512 with selective loading. Counting that design once gives the three distinct designs reported in the summary.

## `failure.json`

If a study raises an exception during optimization or summarization, the Python script writes the workload, evidence type, sampler, seed, and error in the search directory before re-raising the exception. When using `run.sh`, the runner removes its temporary search directory on exit, and the traceback remains in `run.log`.
