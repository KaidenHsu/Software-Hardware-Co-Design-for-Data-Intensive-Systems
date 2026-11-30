# W12-2. Design Space Exploration by Exhaustive Enumeration

## 1. Introduction

Design space exploration is introduced using 16 provided RTL simulation records for a single-lane sparse matrix–vector multiplication (SpMV) accelerator. Command traffic, logical storage, and an optimistic lower bound on single-lane core cycles are derived from the dataset. The design space spans X-buffer tile sizes and loading policies. The goal is to select one configuration that minimizes worst-case measured RTL cycles across the clustered and scattered workloads, subject to a 6 KiB logical storage limit.

For each workload, the Pareto frontier shows the cycle and storage trade-offs among measured designs for which neither objective can be improved without worsening the other. The selected design provides a baseline for exploring a two-lane accelerator. A falsifiable follow-up is proposed to test whether adding a second MAC lane reduces RTL cycles when both engines replay the same command stream under the same input bandwidth limit. The project shows how measured trade-offs can be used to choose a baseline and frame a controlled test of an architectural change.

## 2. Quick Start

```bash
python3 run_analysis.py --input Week12_SpMV_Measured_Input.csv
```

Results are written to `output/` by default. Use `--out results` to write them to `results/`.

## 3. Input Dataset

Inspect [Week12_SpMV_Measured_Input.csv](Week12_SpMV_Measured_Input.csv), [docs/Part3_Results_Template.xlsx](docs/Part3_Results_Template.xlsx), [docs/W12_Experimental_Methodology_and_DSE.pdf](docs/W12_Experimental_Methodology_and_DSE.pdf)

### 3.1 Input Columns

| Column | Description |
| --- | --- |
| `workload` | CSR sparsity pattern, either `clustered` or `scattered`. |
| `tile_entries` | X-vector tile capacity in entries. Tested sizes are 256, 512, 1024, and 2048. |
| `load_policy` | `full` loads every X entry in each active tile. `selective` loads only the entries referenced by the matrix. |
| `rows`, `columns` | The matrix has 1,024 rows (Y-vector entries) and 4,096 columns (X-vector entries). |
| `mac_commands`, `x_load_commands` | Each design issues 8,192 multiply–accumulate commands. The course-verified `LOAD_X` count is recorded for each design. |
| `rtl_sim_cycles` | Cycle count measured in RTL simulation. |
| `oracle_status` | Output check against the reference result. All supplied records have status `PASS`. |

The CSV contains 16 records exported from the **Design Records** sheet of the course workbook. The course measurement methodology is described on slides 20–23 of the Week 12 lecture.

### 3.2 Derived Attributes

The script adds these per-design attributes to `design_metrics.csv`. In the formulas, `R` is the row count, `T` is the tile capacity, `M` is the MAC command count, and `L` is the X-load command count.

| Attribute | Formula | Description |
| --- | --- | --- |
| `command_count` | `M + L + 2` | Total commands, including two fixed commands. |
| `command_bytes` | `8 × command_count` | Command stream size at eight bytes per command. |
| `dma_proxy_bytes` | `command_bytes + 4R` | Estimated transfer volume for the command stream and INT32 output vector. |
| `logical_storage_bytes` | `2T + 4R` | Capacity of the INT16 X tile and INT32 Y vector, excluding FIFO and register overhead and physical BRAM allocation granularity. |
| `modeled_min_cycles` | `2 + 3R + L + 2M` | Optimistic analytical cycle bound for the single-lane core. |
| `rtl_excess_cycles` | `rtl_sim_cycles − modeled_min_cycles` | Difference between the measured RTL cycle count and the modeled bound. |

At a rate of at most one accepted command per cycle, the command input alone has a delivery lower bound of `command_count` cycles.

## 4. Design Space Exploration

### 4.1 Design Space, Objective Function, and Constraints

| Element | Definition |
| --- | --- |
| Design Space | Four X-vector tile sizes (256, 512, 1024, and 2048) × two loading policies (`full` and `selective`) give eight configurations. Each is measured on both clustered and scattered workloads. |
| Objective Function | Minimize measured RTL cycles and logical storage per workload. For a shared configuration, minimize the larger of its two measured RTL cycle counts. |
| Constraints | Use the same tile size and loading policy for both workloads. The shared configuration must fit within 6 KiB of logical storage. |

### 4.2 Exhaustive Enumeration

The measured study is a **full factorial design** over three factors. It crosses all four tile sizes, both loading policies, and both workload patterns, covering all **4 × 2 × 2 = 16** combinations. Tile size and loading policy are design choices. Workload pattern is a test condition that each configuration must handle.

Compare full and selective loading at each fixed tile size and workload. Compare those savings across tile sizes within a workload and across workloads at a fixed tile size to identify interactions. The factorial design supplies these matched comparisons, and exhaustive enumeration uses the measured configurations to make the design decision.

## 5. Results

### 5.1 Loading Policy Effects

Savings are calculated as full minus selective loading at each fixed workload and tile size. Percentages use full loading as the baseline.

| Workload | Tile Entries | LOAD_X Commands Saved | Command Bytes Saved | RTL Cycles Saved |
| --- | --- | ---: | ---: | ---: |
| Clustered | 256, 512, 1024, 2048 | 33 (1.61%) | 264 (0.32%) | 32 (0.15%) |
| Scattered | 256, 512, 1024, 2048 | 540 (13.18%) | 4,320 (4.39%) | 539 (2.26%) |

**Observations**

- Savings stay constant across tile sizes within each workload, so the tile-size × policy interaction is zero for all three metrics.
- At every tested tile size, selective loading saves 507 more `LOAD_X` commands, 4,056 more command bytes, and 507 more RTL cycles on the scattered workload than on the clustered workload.

### 5.2 Pareto Analysis

Pareto analysis is performed independently for the clustered and scattered workloads. Within each workload, a design dominates another if it uses no more measured RTL cycles and no more logical storage, with a strict improvement in at least one objective. Each workload’s **Pareto frontier** contains one point. The clustered point is (21,817 RTL cycles, 4.5 KiB), and the scattered point is (23,357 RTL cycles, 4.5 KiB).

| Workload | Pareto Set (Tile Entries, Loading Policy) |
| --- | --- |
| Clustered | (256, Selective) |
| Scattered | (256, Selective) |

The final selection is **tile 256 with selective loading**. It fits within 6 KiB and achieves the lowest worst-case measured RTL cycle count, **23,357 cycles**.

## 6. Accelerator Design Implications

For each workload and policy, the `LOAD_X` and MAC command counts stayed constant across the tested tile sizes. A larger X buffer changes how values are grouped into tiles. It can reduce X traffic only when the command generator can skip or reuse loads across the resulting groups. The command savings in this study came from selective loading.

With command counts fixed for a given workload and policy, a two-lane MAC engine could reduce cycles by processing the same stream faster. It can issue two buffered commands in one cycle, but a one-command-per-cycle input cannot sustain that rate. Two MACs targeting the same Y row also depend on the same accumulator value. The engine must serialize those updates or combine them correctly to prevent a lost update.

## 7. Co-Design Seed and a Falsifiable Experiment

Pair selective X loading in software with a two-lane MAC scheduler in hardware. Issue consecutive buffered MACs together when their X operands and memory ports are available and their Y rows are distinct with no pending updates. Serialize same-row updates and preserve the order of load and control commands.

| Experiment Element | Plan |
| --- | --- |
| Hypothesis | A two-lane engine completes the scattered workload in fewer simulated cycles than the one-lane engine under the same input bandwidth. Equal or higher cycle counts would reject the hypothesis. |
| Controls | Replay the same scattered CSR workload and X vector with tile 256 and selective loading. Keep the command trace, one-command-per-cycle input limit, and testbench backpressure fixed. Vary the number of MAC lanes. |
| Counters | Total cycles, accepted commands, MACs issued per cycle, cycles stalled waiting for input, and cycles stalled by same-row Y hazards. |
| Measurement Boundary | Count RTL simulation cycles in Verilator from the first accepted command to the final output handshake. Report memory traffic only as an analytical DMA byte proxy for the command stream and output vector. The proxy estimates transfer volume. The experiment excludes DRAM timing simulation and FPGA board execution. |

Both engines must produce all 1,024 INT32 outputs exactly as computed by the software oracle. A physical throughput claim would also require a verified implementation clock rate and evidence that the memory ports sustain the proposed access pattern.

## 8. Conclusion

Across the 16 measured cases, lower command traffic and fewer RTL cycles were observed with selective X loading, with larger savings on the scattered workload. For a given workload and policy, more storage was used at larger tile sizes while cycle counts stayed constant. Tile 256 with selective loading was selected for both workloads, with 4.5 KiB of logical storage and a worst-case count of 23,357 RTL cycles.

For a small, fully measured design space, an exact baseline can be established by exhaustive enumeration. Here, the evidence is limited to single-lane RTL simulation on two workloads. Memory traffic is estimated with an analytical DMA byte proxy, and DRAM timing and FPGA board performance are outside the measurement boundary. The proposed two-lane comparison should be carried out under matched conditions. A reduction in RTL cycles should be claimed only if the measured results support the hypothesis.
