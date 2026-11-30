# How run_DSE.py works

[`run_DSE.py`](../scripts/run_DSE.py) explores tile sizes and X-vector loading policies for the SpMV accelerator. Each Optuna trial looks up a row in the [input dataset](../input/W12_DSE_input_dataset.csv) and minimizes two values, cycles and logical array storage. The dataset supplies archived RTL counts and analytical cycle bounds. The script runs without launching a simulator.

## Command flow

```mermaid
flowchart TD
    A["main: parse stage, --data, and --out"] --> B["load_data: read CSV and parse integers"]
    B --> C["Print Python version and dataset SHA-256"]
    C --> D{"Selected stage"}
    D -->|inspect| E["Check and print block sizes and first row"]
    D -->|audit| F["Audit the entire dataset"]
    D -->|selftest| G["Check dominance, audit data, and test invalid rows"]
    D -->|analyze| H["Audit, then report measured frontiers and policy differences"]
    D -->|search| I["Audit, then run Optuna studies and export results"]
```

| Stage | What it reports or checks |
| --- | --- |
| `inspect` | Confirms every expected tile and policy combination occurs once per block, then prints block sizes and the first row. |
| `audit` | Checks the 64-row dataset, validates every row, and verifies that the reference-output hash is consistent across measured designs within each workload. |
| `selftest` | Checks dominance with small examples, runs the audit, and tests that invalid storage, correctness, cycle, and DRAM fields are rejected. |
| `analyze` | Prints the measured Pareto set and compares full and selective loading at each tile size using RTL cycles, X-vector loads, command bytes, and standalone DDR3 proxy cycles. |
| `search` | Runs the search plan for each block, compares observed and reference Pareto results, and writes the results. |

Use `bash run.sh` from the lab root to run all five stages and publish the search results under `output/`. When invoking the Python script directly, `--data` defaults to the bundled CSV and `--out` defaults to `week12_search` relative to the working directory. Direct searches require an output directory that does not already exist.

## Dataset and objective function

`load_data()` converts numeric CSV fields to integers and represents blank numeric fields as `None`. A block is one combination of workload pattern (`clustered` or `scattered`) and evidence type (`measured` or `model`). Within a block, `(tile, policy)` uniquely identifies a design. Both spaces use the `full` and `selective` policies.

| Evidence type | Tile sizes | Designs per workload | Cycle objective |
| --- | --- | ---: | --- |
| Measured | 256, 512, 1024, 2048 | 8 | Archived `rtl_cycles` |
| Analytical (`model`) | Powers of two from 1 through 2048 | 24 | `optimistic_core_cycles` |

`objectives(row)` calls `validate(row)` first, then returns `(cycles, logical_array_bytes)`. Logical storage is `2T + 4R` bytes for tile size `T` and `R` output rows. The analytical cycle bound is `2 + 3R + L + 2M`, where `L` counts X-vector loads and `M` counts multiply–accumulate operations. Standalone DDR3 proxy cycles appear in the measured analysis as a separate metric.

| Validation scope | What the code checks |
| --- | --- |
| All rows | Known workload and evidence type, legal tile and policy, 1,024 rows, 4,096 columns, 8,192 MACs, and an X-vector load count from 1 to 4,096. Stored values must agree with the storage formula, cycle-bound formula, and command bytes formula `8 × (2 + M + L)`. |
| Measured | Expected evidence label, passing output check, valid reference hash format, and command count `2 + M + L`. RTL cycles must meet or exceed the bound. DRAM cycles and submitted requests must be positive, with all requests completed and zero outstanding. |
| Analytical | `MODEL_ONLY` evidence and blank measurement, command count, correctness, and reference hash fields. |

## Trial evaluation and Pareto comparison

The left panel shows the order of operations. In the right panel, each arrow points from a caller to the function it calls.

```mermaid
flowchart LR
    subgraph workflow["Trial flow"]
        direction TB
        step_A["Select one workload and evidence block"] --> step_B["Create a two-objective Optuna study"]
        step_B --> step_C["Sampler proposes tile size and policy"]
        step_C --> step_D["Look up the corresponding CSV row"]
        step_D --> step_E["Validate row and return cycles and bytes"]
        step_E --> step_F{"Trial budget reached?"}
        step_F -->|No| step_C
        step_F -->|Yes| step_G["Read Optuna trials and best_trials"]
        step_A --> step_H["Enumerate the reference Pareto set from all block rows"]
        step_G --> step_I["Calculate coverage, duplicates, and Pareto recall"]
        step_H --> step_I
        step_I --> step_J["Export one summary row per study and one record per trial"]
    end
    subgraph functions["Function calls"]
        direction TB
        S["search()"] --> B["block()"]
        S --> R["run_study()"]
        S --> U["summarize()"]
        S --> X["export()"]
        R --> O["study.optimize()"]
        O -->|"once per trial"| C["objective(trial)"]
        C --> T["trial.suggest_categorical()"]
        C --> J["objectives(row)"]
        U --> F["frontier()"]
        U -->|"reference objective pairs"| J
        F --> J
        F --> P["dominates()"]
        J --> V["validate()"]
    end
    workflow ~~~ functions
```

| Sampler | Measured trials per workload and seed | Analytical trials per workload and seed | Seeds |
| --- | ---: | ---: | --- |
| `GridSampler` | 8 | 24 | 0 |
| `RandomSampler` | 4 | 12 | 0–4 |
| `NSGAIISampler` | — | 12 | 0–4 |

NSGA-II uses a population size of four. All studies execute trials sequentially with `n_jobs=1`.

A design dominates another when it uses at most as many cycles and bytes and is strictly better on at least one objective. `frontier()` compares every design with all designs in its block and returns the non-dominated **design keys**. Different designs with identical objective values can both belong to this Pareto set, while their shared `(cycles, bytes)` pair is one point on the Pareto frontier.

`summarize()` requires every trial to have completed. It uses all Optuna trials for coverage and uses `study.best_trials` for the observed non-dominated designs. The independently enumerated set provides the reference.

The exhaustive grid is checked for full coverage and full recall on both metrics. See the [search output guide](search_outputs_explain.md) for file formats and an example of how to trace a summary back to its trials.
