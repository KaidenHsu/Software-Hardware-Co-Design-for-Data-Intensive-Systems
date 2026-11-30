# Guided Project Part 3 — SpMV Design Space Exploration

## 1. Quick Start

```bash
python3 run_analysis.py --input Week12_SpMV_Measured_Input.csv
```

Results are written to `output/` by default. Use `--out results` to write them to `results/`.

### 1.1 Evidence and Validation

The 16 course-verified records come from the Design Records sheet of `Part3_Results_Template.xlsx`. The script checks unique workload–tile–policy combinations, PASS markers, and matching dimensions (1,024 rows, 4,096 columns, and 8,192 MACs). X-load counts and RTL cycles are supplied observations. Derived values are exported in `design_metrics.csv`.

| Derived Quantity | Computation |
| --- | --- |
| Command count and traffic | N = M + L + 2 commands. Command bytes = 8N. DMA proxy = 8N + 4R bytes. |
| Logical array capacity | 2T + 4R bytes for the INT16 X tile and INT32 Y vector. Physical BRAM overhead is excluded. |
| Optimistic core bound and RTL excess | Cmin = 2 + 3R + L + 2M cycles. Excess = measured RTL cycles minus Cmin. |

T is tile capacity, R is output rows, M is MAC commands, and L is X-load commands. At most one accepted command per cycle gives a separate input-delivery lower bound of N cycles.

## 2. Design Space Exploration

### 2.1 Design Space, Objective Function, and Constraints

| Element | Definition |
| --- | --- |
| Design Space | Four X-vector tile sizes (256, 512, 1024, and 2048) × two loading policies (`full` and `selective`) give eight configurations. Each is measured on both clustered and scattered workloads. |
| Objective Function | Minimize measured RTL cycles and logical storage per workload. For a shared configuration, minimize the larger of its two measured RTL cycle counts. |
| Constraints | Use the same tile size and loading policy for both workloads. The shared configuration must fit within 6 KiB of logical storage. |

### 2.2 Exhaustive Enumeration

The measured study is a **full factorial design** over three factors. It crosses all four tile sizes, both loading policies, and both workload patterns, covering all **4 × 2 × 2 = 16** combinations. Tile size and loading policy are design choices. Workload pattern is a test condition that each configuration must handle.

Compare full and selective loading at each fixed tile size and workload. Compare those savings across tile sizes within a workload and across workloads at a fixed tile size to identify interactions. The factorial design supplies these matched comparisons, and exhaustive enumeration uses the measured configurations to make the design decision.

## 3. Results

### 3.1 Loading Policy Effects

Savings are calculated as full minus selective loading at each fixed workload and tile size. Percentages use full loading as the baseline.

| Workload | Tile Entries | LOAD_X Commands Saved | Command Bytes Saved | RTL Cycles Saved |
| --- | --- | ---: | ---: | ---: |
| Clustered | 256, 512, 1024, 2048 | 33 (1.61%) | 264 (0.32%) | 32 (0.15%) |
| Scattered | 256, 512, 1024, 2048 | 540 (13.18%) | 4,320 (4.39%) | 539 (2.26%) |

**Observations**

- Savings stay constant across tile sizes within each workload, so the tile-size × policy interaction is zero for all three metrics.
- At every tested tile size, selective loading saves 507 more `LOAD_X` commands, 4,056 more command bytes, and 507 more RTL cycles on the scattered workload than on the clustered workload.

### 3.2 Pareto Analysis

Pareto analysis is performed independently for the clustered and scattered workloads. Within each workload, a design dominates another if it uses no more measured RTL cycles and no more logical storage, with a strict improvement in at least one objective. Each workload’s **Pareto frontier** contains one point. The clustered point is (21,817 RTL cycles, 4.5 KiB), and the scattered point is (23,357 RTL cycles, 4.5 KiB).

| Workload | Pareto Set (Tile Entries, Loading Policy) |
| --- | --- |
| Clustered | (256, Selective) |
| Scattered | (256, Selective) |

The final selection is **tile 256 with selective loading**. It fits within 6 KiB and achieves the lowest worst-case measured RTL cycle count, **23,357 cycles**. Selective loading at tiles 512 and 1024 ties on cycles. Tile 256 is chosen because it uses 4.5 KiB, compared with 5 and 6 KiB, leaving more storage headroom at the same measured performance.

## 4. Accelerator Design Implications

For each workload and policy, the `LOAD_X` and MAC command counts stayed constant across the tested tile sizes. A larger X buffer changes how values are grouped into tiles. It can reduce X traffic only when the command generator can skip or reuse loads across the resulting groups. The command savings in this study came from selective loading.

With command counts fixed for a given workload and policy, a two-lane MAC engine could reduce cycles by processing the same stream faster. It can issue two buffered commands in one cycle, but a one-command-per-cycle input cannot sustain that rate. Two MACs targeting the same Y row also depend on the same accumulator value. The engine must serialize those updates or combine them correctly to prevent a lost update.

## 5. Co-Design Seed and a Falsifiable Experiment

Pair selective X loading in software with a two-lane MAC scheduler in hardware. Issue consecutive buffered MACs together when their X operands and memory ports are available and their Y rows are distinct with no pending updates. Serialize same-row updates and preserve the order of load and control commands.

| Experiment Element | Plan |
| --- | --- |
| Hypothesis | A two-lane engine completes the scattered workload in fewer simulated cycles than the one-lane engine under the same input bandwidth. Equal or higher cycle counts would reject the hypothesis. |
| Controls | Replay the same scattered CSR workload and X vector with tile 256 and selective loading. Keep the command trace, one-command-per-cycle input limit, and testbench backpressure fixed. Vary the number of MAC lanes. |
| Counters | Total cycles, accepted commands, MACs issued per cycle, cycles stalled waiting for input, and cycles stalled by same-row Y hazards. |
| Measurement Boundary | Count RTL simulation cycles in Verilator from the first accepted command to the final output handshake. Report memory traffic only as an analytical DMA byte proxy for the command stream and output vector. The proxy estimates transfer volume. The experiment excludes DRAM timing simulation and FPGA board execution. |

Both engines must produce all 1,024 INT32 outputs exactly as computed by the software oracle. A physical throughput claim would also require a verified implementation clock rate and evidence that the memory ports sustain the proposed access pattern.
