# Week 11 Case Study Submission

## NVIDIA Presentation Summary

### 1. Bottleneck

Two matrices can have similar dimensions and nonzero counts but distribute their nonzeros very differently across rows. With an equal-row partition, a worker assigned several long rows can keep the GPU waiting after other workers finish. The column indices also affect which entries of `x` the workers fetch, so memory access can vary even at similar arithmetic workloads.

- **Matrix size was a better predictor of merge-based runtime.** Across roughly 4,200 matrices on an NVIDIA K40, the runtime correlation with problem size was 0.79 for merge-based SpMV and 0.31 for cuSPARSE. The plot shows a tighter runtime band for the merge-based method across much of the size range (NVIDIA presentation, slide 48).
- **Merge-based throughput had a weaker correlation with uneven row lengths.** The correlation with row-length variation was −0.02 for merge-based SpMV and −0.24 for cuSPARSE. For row-length skew, the corresponding values were −0.07 and −0.23. These measurements show the relationship in the GPU benchmark (NVIDIA presentation, slide 48).

### 2. NVIDIA’s partitioning method

Equal-row partitioning gives each worker roughly the same number of whole rows. Merge-based partitioning divides a path that counts both nonzeros and row ends. A worker finds its starting row and nonzero position by searching its assigned diagonal. A long row can span partitions, and an empty row still contributes a row-end step. When a partition boundary falls inside a row, each participating worker computes the dot product for its own portion (NVIDIA presentation, slides 43–45).

### 3. Correctness and overhead

A fixup groups partial sums by output row and adds them to produce one final result per row. On slide 47, the last row crosses a partition boundary, and its partial sums of 1 and 3 produce 4. Splitting a floating-point sum can change the order of additions and therefore the rounding of the result.

Workers must find their partition boundaries. When a row spans partitions, the implementation may also need temporary storage for the partial sums and their row identifiers, extra additions to combine them, and coordination before writing the final row output (NVIDIA presentation, slides 46–47).

## FPGA Accelerator Implications

### 4. Applying the method to the two-lane FPGA

```mermaid
flowchart LR
    Host[Host] -->|64-bit commands, at most one per cycle| Dispatch[Command dispatch]
    Dispatch --> Lane0[MAC lane 0]
    Dispatch --> Lane1[MAC lane 1]
    X[Banked x memory] -->|Operands| Lane0
    X -->|Operands| Lane1
    Lane0 -->|Row update| Scoreboard[Row-hazard scoreboard]
    Lane1 -->|Row update| Scoreboard
    Scoreboard -->|Issue when the row is clear| Y[Banked y memory]
```

The host could compute two merge-path partitions and reuse their boundaries when the sparsity pattern stays fixed. This can help when whole-row assignment leaves one lane with most of the nonzeros. Sustained speedup still depends on the single 64-bit command input, `x` and `y` bank conflicts, and scoreboard stalls. If each nonzero needs its own command, the input can supply at most one new MAC operation per cycle across both lanes. If both lanes update the same `y` row directly, the scoreboard can serialize their updates. These are FPGA predictions based on the case study architecture.

### 5. Proposed FPGA improvements

| Modification | Description | Expected benefit | Probable cost and bottleneck |
| --- | --- | --- | --- |
| **Batch work with range commands** | Send each lane a descriptor for a contiguous CSR nonzero range. Have the lane stream values and column indices and track row ends. | Amortizes command input over many MAC operations and can keep both lanes supplied when operand bandwidth permits. | Adds descriptor decoding, per-lane control and buffering, and CSR read arbitration. CSR reads or `x` bank conflicts may become the new limit. |
| **Accumulate split rows locally** | Give each lane a local accumulator and buffering for boundary partials. Reduce matching partials before a single `y` write. | Lets both lanes work on a long row without competing to update its `y` entry on each contribution. | Adds partial-sum registers, row tags and control, and a reduction adder. Reduction or writeback can stall the lanes if results arrive faster than they can be committed. |

**Key tradeoff.** With just two lanes, a row split pays off only when the idle cycles it saves exceed the extra setup and reduction cycles. Compare end-to-end latency against the original accelerator under the same command and memory constraints. Include host partitioning for one-off runs and report reused-partition runs separately.
