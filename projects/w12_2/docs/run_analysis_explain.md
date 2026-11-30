# How `run_analysis.py` Works

[`run_analysis.py`](../run_analysis.py) evaluates tile sizes and X-vector loading policies for the CSR SpMV accelerator using the [course-verified input CSV](../Week12_SpMV_Measured_Input.csv). It enumerates all measured designs, compares the two loading policies, and selects one configuration for both workloads under a 6 KiB logical storage limit. The script uses Python’s standard library and runs without launching a simulator.

## Command Flow

Run from the project root. `--input` is required. `--out` defaults to `output/` relative to the working directory.

```bash
python3 run_analysis.py --input Week12_SpMV_Measured_Input.csv
```

```mermaid
flowchart TD
    A["main() parses CLI arguments"] --> B["read_rows() reads the CSV and parses integers"]
    B --> C["analyze() calls validate()"]
    C --> D["derive_metrics() enriches all 16 records"]
    D --> E["compare_policies() pairs full and selective records"]
    E --> F["pareto_frontier() filters designs for each workload"]
    F --> G["choose_design() ranks feasible configurations"]
    G --> H["Create the output directory and write results"]
    E --> I["measure_interactions() uses paired savings"]
    I --> H
```

## Input and Validation

Each record is keyed by `(workload, tile_entries, load_policy)`. The Cartesian product of two workloads (`clustered` and `scattered`), four tile sizes (256, 512, 1024, and 2048), and two policies (`full` and `selective`) gives 16 expected records. Full loading fetches every X-vector entry in each active tile. Selective loading fetches only entries referenced by the sparse matrix.

| Function | What it checks |
| --- | --- |
| `read_rows()` | All nine required columns exist, and the six numeric fields parse as integers. |
| `validate()` | Every expected key appears exactly once. Each row has 1,024 output rows, 4,096 input columns, 8,192 MACs, a `PASS` oracle status, a nonnegative X-load count, and a positive RTL cycle count. |

Missing or invalid records cause the CLI to report an error and exit before creating the output directory for that run.

## Derived Metrics

`derive_metrics()` keeps the original CSV fields and appends the following values. In the formulas, `R` is the output row count, `T` is the tile size, `M` is the MAC count, and `L` is the observed X-load count.

| Field | Formula | Meaning |
| --- | --- | --- |
| `command_count` | `M + L + 2` | MAC commands, X-load commands, and two fixed commands |
| `command_bytes` | `8 × command_count` | Command traffic at eight bytes per command |
| `dma_proxy_bytes` | `command_bytes + 4R` | Command traffic plus the INT32 output vector |
| `logical_storage_bytes` | `2T + 4R` | INT16 X tile and INT32 Y vector capacity |
| `modeled_min_cycles` | `2 + 3R + L + 2M` | Optimistic single-lane core cycle bound |
| `rtl_excess_cycles` | `rtl_sim_cycles − modeled_min_cycles` | Gap between the observed cycle count and the bound |

The clustered, tile-256, full-loading record has a bound of 21,506 cycles and an RTL count of 21,849, giving a gap of 343 cycles. The bound is derived for the supplied designs, and both Pareto analysis and final selection use archived RTL cycle counts. Logical storage counts only the X and Y arrays, excluding FIFO and register overhead and physical BRAM allocation granularity. [Assignment handout](G3_handout.pdf)

## Matched Comparisons and Interactions

`compare_policies()` pairs full and selective loading at each fixed workload and tile size. For X-load commands, command bytes, and RTL cycles, it computes savings as `full − selective` and percentage reduction as `100 × savings / full`. A zero full-policy value leaves the percentage blank in the CSV.

`measure_interactions()` compares these absolute savings in two ways.

| Interaction | Calculation |
| --- | --- |
| Tile size × policy | Subtract the savings at tile 256 from the savings at the current tile within the same workload. |
| Policy × workload | Subtract clustered savings from scattered savings at the same tile. The result appears on the scattered row only. |

At tile 256, selective loading saves 32 RTL cycles for the clustered workload and 539 for the scattered workload. The policy × workload interaction is therefore 507 cycles. These savings stay constant across the measured tile sizes within each workload, so the tile size × policy interaction for RTL cycles is zero.

## Pareto Analysis and Design Choice

`pareto_frontier()` checks each design against the other measured designs for the same workload. `dominates()` requires a design to use at most as many measured RTL cycles and logical storage bytes as another design, with a strict improvement on at least one objective. Tied objective pairs retain both designs when neither is dominated.

`choose_design()` checks all eight tile and policy combinations across both workloads. It keeps configurations whose maximum storage across the workloads is at most 6,144 bytes. It ranks the feasible configurations by their larger measured cycle count across the two workloads, then by storage, tile size, and policy name.

With the supplied CSV, **tile 256 with selective loading** is the sole non-dominated design for each workload and the selected configuration for both. It uses **4,608 bytes (4.5 KiB)** and takes **21,817** cycles on the clustered workload and **23,357** on the scattered workload. The latter is the worst-case cycle count used in the ranking.

Selective loading at tiles 256, 512, and 1024 ties at 23,357 worst-case RTL cycles. Tile 256 wins because it uses 4.5 KiB, compared with 5 KiB and 6 KiB for the larger tiles. This preserves more storage headroom at the same measured performance.

## Output Files

| File | Contents for the supplied CSV |
| --- | --- |
| `design_metrics.csv` | 16 measured records with derived metrics |
| `matched_comparisons.csv` | Eight workload and tile pairs with full-to-selective savings and percentage reductions |
| `interactions.csv` | 24 rows, one per workload, tile, and comparison metric |
| `pareto_frontiers.csv` | Two non-dominated design records, one per workload |
| `decision.json` | The storage limit, ranking criteria, selected design, and all six feasible configurations in rank order |
