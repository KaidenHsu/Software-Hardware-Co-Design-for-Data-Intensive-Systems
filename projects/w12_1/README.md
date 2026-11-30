# W12-1. Design Space Exploration with Optuna: Comparing Search Strategies

## 1. Introduction

Optuna [1] is a hyperparameter tuning framework that proposes parameter settings and evaluates them against one or more objectives. The same workflow supports design space exploration (DSE) by evaluating design configurations and identifying trade-offs among competing objectives.

In this lab, tile size and X-vector loading policy are tunable parameters of a sparse matrix-vector multiplication (SpMV) accelerator. Each trial evaluates one configuration using cycle count and logical array storage. The paired comparisons show how the benefit of selective loading changes with tile size or workload. Pareto analysis brings cycles and storage into the same design decision, while exhaustive grid search provides a reference for seeing how much random search and NSGA-II recover with a limited trial budget.

## 2. Quick Start

```bash
$ bash run.sh
```

| Stage | What it does |
| --- | --- |
| `inspect` | Prints the number of designs for each workload and evidence type, then shows the first CSV row. |
| `audit` | Checks dataset coverage, validates each row, and verifies that the reference hash is consistent across measured designs within each workload. |
| `selftest` | Checks Pareto dominance on small examples and verifies that invalid measurement rows are rejected. |
| `analyze` | Prints the measured Pareto frontiers and compares full and selective loading at each tile size. |
| `search` | Runs Optuna grid and random searches, plus NSGA-II on the analytical design space. It compares the results with the independently computed Pareto frontiers and exports run metadata, summaries, and trials. |

## 3. Input Dataset

Inspect [input/W12_DSE_input_dataset.csv](input/W12_DSE_input_dataset.csv).

<p>
  <a href="images/slide-09.png"><img src="images/slide-09.png" width="48%" alt="Slide 9. Analytical Models and Fidelity Limits"></a>
  <a href="images/slide-15.png"><img src="images/slide-15.png" width="48%" alt="Slide 15. Measured Configurations"></a>
</p>

| Evidence type (`space`) | Tile sizes | Rows per workload | Total rows | Cycle objective |
| --- | --- | ---: | ---: | --- |
| Measured (`measured`) | 256, 512, 1024, 2048 | 8 | 16 | `rtl_cycles`, counted in archived Verilator simulations |
| Analytical (`model`) | Powers of two from 1 to 2048 | 24 | 48 | `optimistic_core_cycles`, calculated as an optimistic lower bound |

The lab uses both evidence types because they serve different purposes. Archived Verilator runs show how the RTL behaved for the tested designs. The analytical model cheaply extends the search to more tile sizes and can rule out candidates whose optimistic lower bound already exceeds a cycle budget. Promising candidates can then be checked in RTL simulation. The lab compares designs within each evidence type so their cycle objectives have the same meaning.

| Columns | What they describe |
| --- | --- |
| `space` | Identifies the evidence type as `measured` for archived RTL runs or `model` for analytical estimates. |
| `pattern` | Identifies the workload as `clustered` or `scattered`. |
| `tile` | Gives the tile size in X-vector entries. |
| `policy` | Full loading fetches every X-vector entry in a tile. Selective loading fetches only the entries referenced by the sparse matrix. |
| `rows`, `cols`, `macs` | Record the matrix dimensions and MAC count. Both workloads use 1,024 rows, 4,096 columns, and 8,192 MACs. |
| `x_loads` | Counts the commands that load X-vector entries under the selected loading policy. |
| `command_count`, `command_bytes` | The total command count includes all X-vector loads, one command per MAC, and two fixed commands. At eight bytes per command, `command_bytes` gives the total command stream size. |
| `local_array_bytes` | Gives the logical storage objective, calculated as `2T + 4R` bytes for tile size `T` and output row count `R`. |
| `optimistic_core_cycles` | analytical optimistic lower cycle bound of `2 + 3R + L + 2M` |
| `rtl_cycles`, `dram_cycles` | RTL and standalone DDR3 cycles |
| `dram_requests`, `dram_completed`, `dram_outstanding` | Record submitted, completed, and outstanding requests in the standalone DDR3 proxy run. |
| `correctness`, `oracle_sha256`, `evidence` | Record the correctness status, reference-output hash, and evidence type. |

The dataset combines Verilator results from the Week 9 SpMV accelerator, separate DDR3 proxy results, and analytical estimates for the clustered and scattered workloads. Optuna trials use these precomputed values.

## 4. Design Space Exploration

In this lab, you navigate a design space with two dimensions, tile size and X-vector loading policy, to find trade-offs between cycle count and logical array storage.

### 4.1 Design Space, Objective Function, and Feasibility

<p>
  <a href="images/slide-05.png"><img src="images/slide-05.png" width="48%" alt="Slide 5. Formalizing the Feasible Design Space"></a>
  <a href="images/slide-06.png"><img src="images/slide-06.png" width="48%" alt="Slide 6. Objectives, Constraints and Feasibility"></a>
</p>

| Concept | How the lab applies it |
| --- | --- |
| Design space | Vary tile size and X-vector loading policy (full or selective). Fix workload and evidence type per study. |
| Objective function | `objectives(row)` minimizes cycles (archived RTL count or analytical bound) and storage (`2T + 4R` bytes, with tile size `T` and `R` output rows). |
| Constraints and feasibility | Use a tile size and loading policy allowed in the study. Measured designs require correct output and completion of all DRAM requests. Analytical designs must pass model consistency checks. |

### 4.2 Full Factorial Experiment Design

<a href="images/slide-07.png"><img src="images/slide-07.png" width="800" alt="Slide 7. Factorial Experiments and Main Effects"></a>

The lab uses a full factorial design that covers every combination of levels across the two design dimensions for each workload. This lets you measure how the effect of switching loading policies varies across tile sizes and workloads. A main effect averages these conditional effects, which can hide differences between settings. The OFAT article [2] explains why comparisons at a single baseline can miss interactions.

| Comparison | One factor at a time (OFAT) | Full factorial design (used in this lab) |
| --- | --- | --- |
| Configurations evaluated | Switch loading policies at one fixed tile size and workload. | Evaluate both policies at all four tile sizes for both workloads, for 16 measured configurations. |
| Policy effect | Estimate the change in RTL cycles at that baseline. | Estimate the change in RTL cycles for each tile size and workload, then average the paired effects if a main effect is needed. |
| Interactions | The baseline comparison alone leaves policy effects at other settings unknown. | Compare policy effects across tile sizes and workloads to estimate policy × tile size and policy × workload interactions. |

### 4.3 Search Strategies and Architectural Evaluation

<p>
  <a href="images/slide-11.png"><img src="images/slide-11.png" width="48%" alt="Slide 11. Exhaustive and Budgeted Random Search"></a>
  <a href="images/slide-12.png"><img src="images/slide-12.png" width="48%" alt="Slide 12. Evolutionary and Surrogate-Based Search"></a>
  <a href="images/slide-13.png"><img src="images/slide-13.png" width="48%" alt="Slide 13. Optuna: Implementing a DSE Study"></a>
  <a href="images/slide-14.png"><img src="images/slide-14.png" width="48%" alt="Slide 14. Automating Architectural Evaluation"></a>
</p>

Each Optuna study [1] fixes the workload and evidence type. Each trial proposes a tile size and loading policy, validates the corresponding CSV row, and returns two objectives to minimize: cycles and logical array storage.

**Pareto recall** measures how much of the reference Pareto set or frontier appears in a search run's results. The run's Pareto results come from the designs it evaluates. The reference comes from evaluating every feasible design.

| Metric | What it measures | Example |
| --- | --- | --- |
| **Coverage** | Fraction of feasible designs visited at least once | Visiting 3 distinct designs out of 8 gives **37.5%** coverage. |
| **Configuration recall** | Fraction of designs in the reference Pareto set that also appear in the run's Pareto set | Finding one of two reference Pareto designs gives **50%** recall. |
| **Objective-pair recall** | Fraction of distinct (cycles, storage) pairs on the reference Pareto frontier that also appear on the run's frontier | If both reference designs share one pair, finding either gives **100%** recall. |

The lab uses coverage and recall to compare exhaustive grid search with random search and NSGA-II under limited trial budgets.

| Sampler | How the lab uses it |
| --- | --- |
| `GridSampler` | Visits every design in both the measured and analytical spaces. The results are checked against an independently enumerated Pareto frontier. |
| `RandomSampler` | Provides a fixed-budget baseline in both spaces. |
| `NSGAIISampler` | Uses evolutionary search with a population of four in the analytical space. |

**Surrogate-based search** fits a model to results from previous trials and uses its predictions to choose which designs to evaluate next. The lecture introduces this strategy, and the lab leaves it out of the experiment.

## 5. Results

| File | One row per | What it records | How to use it |
| --- | --- | --- | --- |
| [output/search_summary.csv](output/search_summary.csv) | Search run | Sampler, workload, seed, coverage, duplicate trials, and Pareto recall | Compare runs. |
| [output/search_trials.csv](output/search_trials.csv) | Trial | Tile size, loading policy, objective values, and whether the trial was on the run's observed Pareto frontier | Verify how the summary metrics were calculated. |

To quantify parameter interactions, first calculate the RTL cycle savings from switching from full to selective loading. At a fixed tile size, compare the savings across workloads to measure the loading policy × workload interaction. Within a fixed workload, compare the savings across tile sizes to measure the tile size × loading policy interaction.

<a href="images/slide-08.png"><img src="images/slide-08.png" width="800" alt="Slide 8. Quantifying Parameter Interactions"></a>

### 5.1 Loading Policy × Workload Interaction

Inspect [input/W12_DSE_input_dataset.csv](input/W12_DSE_input_dataset.csv) for the archived measurements.

<a href="images/slide-16.png"><img src="images/slide-16.png" width="800" alt="Slide 16. Effect of Selective Loading"></a>

The table compares the archived measurements at a tile size of 256. Each cell shows "full → selective loading (savings)"

| Workload | RTL cycles | X-vector loads | Command bytes | DDR3 proxy cycles |
| --- | ---: | ---: | ---: | ---: |
| Clustered | 21,849 → 21,817 (32) | 2,048 → 2,015 (33) | 81,936 → 81,672 (264) | 22,303 → 22,232 (71) |
| Scattered | 23,896 → 23,357 (539) | 4,096 → 3,556 (540) | 98,320 → 94,000 (4,320) | 26,552 → 25,486 (1,066) |

**Observations**:

- Selective loading reduces all four metrics for both workloads.
- RTL cycles drop by 2.26% for the scattered workload and 0.15% for the clustered workload.
- At tile size 256, the **loading policy × workload interaction** is 507 RTL cycles. Switching from full to selective loading saves 539 cycles for the scattered workload and 32 cycles for the clustered workload.

### 5.2 Tile Size × Loading Policy Interaction

Inspect [input/W12_DSE_input_dataset.csv](input/W12_DSE_input_dataset.csv) for the full and selective RTL cycle counts at each tile size.

RTL cycle savings are full minus selective for each tile size and workload.

| Tile size | Clustered cycles saved | Scattered cycles saved | Scattered − clustered |
| ---: | ---: | ---: | ---: |
| 256 | 32 | 539 | 507 |
| 512 | 32 | 539 | 507 |
| 1024 | 32 | 539 | 507 |
| 2048 | 32 | 539 | 507 |

**Observations**:

- The policy × workload interaction is 507 RTL cycles at every measured tile size.
- The tile size × policy interaction is zero because the savings stay constant within each workload.

### 5.3 Measured Pareto Frontiers

Inspect [output/search_trials.csv](output/search_trials.csv) for the measured grid results.

<p>
  <a href="images/slide-10.png"><img src="images/slide-10.png" width="48%" alt="Slide 10. Multi-Objective Optimization and Dominance"></a>
  <a href="images/slide-17.png"><img src="images/slide-17.png" width="48%" alt="Slide 17. Measured Pareto Frontiers"></a>
</p>

For each workload, the measured **Pareto set** contains a single design with tile size 256 and selective loading. The corresponding **Pareto frontier** contains one point, given by the RTL cycle count and logical array storage in the table below.

| Workload | Tile size | Loading policy | RTL cycles | Logical array storage |
| --- | ---: | --- | ---: | ---: |
| Clustered | 256 | Selective | 21,817 | 4,608 bytes (4.5 KiB) |
| Scattered | 256 | Selective | 23,357 | 4,608 bytes (4.5 KiB) |

**Observations**:

- In both workloads, a tile size of 256 with selective loading achieves the lowest measured cycle count at the smallest storage footprint.
- Larger tile sizes use more storage with the same RTL cycle count for a given loading policy.

### 5.4 Optuna Search Quality

Inspect [output/search_summary.csv](output/search_summary.csv) for per-run coverage and recall.

<a href="images/slide-18.png"><img src="images/slide-18.png" width="800" alt="Slide 18. Optuna Search Quality"></a>

The saved search metrics are identical for the clustered and scattered workloads, so each row reports the result for either workload. Grid uses one run per workload. Random search and NSGA-II use five seeds per workload.

| Design space | Sampler | Trials per run | Mean coverage | Mean duplicate trials | Mean configuration recall | Runs with full objective-pair recall |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Measured | Grid | 8 | 100% | 0 | 100% | 1/1 |
| Measured | Random | 4 | 42.5% | 0.6 | 0% | 0/5 |
| Analytical | Grid | 24 | 100% | 0 | 100% | 1/1 |
| Analytical | Random | 12 | 40.0% | 2.4 | 30% | 3/5 |
| Analytical | NSGA-II | 12 | 34.2% | 3.8 | 30% | 3/5 |

**Observations**:

- The four-trial random search missed the measured frontier in all five runs per workload.
- With 12 analytical trials, random search covered more designs and repeated fewer trials than NSGA-II.
- Both samplers recovered the analytical reference objective pair in three of five runs per workload.

## 6. Conclusion

In the archived RTL measurements, selective loading saved 539 cycles on the scattered workload and 32 on the clustered workload at every tested tile size. A tile size of 256 with selective loading was the only non-dominated measured design for either workload. In the analytical space, random search covered more designs than NSGA-II at the same 12-trial budget, and both recovered the reference objective pair in three of five runs per workload.

The loading policy mattered much more for one workload than the other, a difference a single baseline could miss. Having the full Pareto frontier also showed that visiting more designs did not improve objective-pair recall in this experiment.

However, some limitations remain. The study covers two workloads on one single-lane accelerator, and the sampler comparison uses five seeds at a single analytical trial budget. The analytical model gives best-case core cycle counts, and the standalone DDR3 replay measures memory controller timing separately, so end-to-end FPGA latency is still unmeasured. Future work could test more workloads, accelerator configurations, seeds, and trial budgets, then benchmark selected designs on an FPGA with DDR3 attached to measure the time from issuing the first command to receiving the final result.

## Reference

- [1] [https://github.com/optuna/optuna](https://github.com/optuna/optuna)
- [2] [SixSigma.us, “OFAT (One-Factor-at-a-Time). All You Need to Know”](https://www.6sigma.us/six-sigma-in-focus/ofat-one-factor-at-a-time/)
- https://www.youtube.com/watch?v=3Te2ai3PgMA
