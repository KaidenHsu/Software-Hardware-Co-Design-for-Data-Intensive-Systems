# W11.2 CSR SpMV: Load Balancing Algorithms for Performance Consistency

## 1. Introduction

In his [NVIDIA Research presentation on merge-based SpMV](docs/NVDA-Merge-Based-Parallel-SpMV-Merrill.pdf), Duane Merrill examines why sparse matrix–vector multiplication (SpMV) can have widely different GPU runtimes for matrices of similar size. When the matrix nonzeros are concentrated in a few rows, workers assigned the same number of rows can end up doing very different amounts of arithmetic. Merrill presents merge-based partitioning as a way to distribute that work more evenly. [[1]](#reference-1)

Load balancing helps a parallel system scale by keeping workers busy and reducing the time spent waiting for the worker with the heaviest partition. As more workers are added, uneven partitions can limit the speedup even when extra compute capacity is available. The [Week 11 worksheet](docs/W11_case_study.pdf) compares three CSR partitioning schemes and asks how their tradeoffs apply to a two-lane FPGA accelerator.

## 2. Performance Consistency

<p align="center">
  <img src="images/performance-consistency-slide-11.png" alt="Performance Consistency, slide 11" width="49%">
  <img src="images/performance-inconsistency-slide-14.png" alt="Performance (In)consistency" width="49%">
  <img src="images/examples-slide-13.png" alt="Examples, second slide" width="49%">
  <img src="images/spmv-performance-landscape-slide-16.png" alt="SpMV Performance Landscape, second slide" width="49%">
</p>

cuSPARSE is NVIDIA’s library for sparse matrix operations on CUDA GPUs. The presentation compares its CSR SpMV routine with merge-based SpMV to see how predictable runtime is across different matrices. That matters in iterative solvers, which multiply by the same matrix at every step. When the cost of each multiply is easier to predict, so is the solve time for a new matrix, with less need for per-matrix benchmarking and tuning.

## 3. CSR Representation Partitioning Schemes

<p>
  <img src="images/csr-slide-5.png" alt="Slide 5 showing the three arrays in compressed sparse row format" width="49%">
  <img src="images/csr-slide-7.png" alt="Slide 7 showing row-based partitioning and its workload imbalance" width="49%">
  <img src="images/csr-slide-9.png" alt="Slide 9 showing nonzero splitting and uneven row-boundary work" width="49%">
  <img src="images/csr-slide-10.png" alt="Slide 10 showing merge-based partitioning" width="49%">
</p>

| Scheme | What each worker gets | Tradeoff |
| --- | --- | --- |
| Row-based | Roughly equal numbers of whole rows | Each row has one owner, but long rows can leave other workers idle. |
| Nonzero splitting | Roughly equal numbers of nonzeros | Balances multiply-adds, but workers can cross different numbers of row boundaries and need to combine split-row sums. |
| Merge-based | Equal-length segments of a path that counts nonzeros and row boundaries | Balances the combined work but requires a fixup for split rows. |

## 4. Merge-Based Load Balancing for CSR SpMV

<p>
  <img src="images/csr-slide-10.png" alt="Slide 10 showing merge-based partitioning" width="600">
</p>

The presentation focuses on merge-based decomposition to balance the workload across workers. It divides the work by counting both nonzero entries and row boundaries. This lets multiple workers share a long row while still accounting for the work of writing outputs for empty rows.

### 4.1 Partitioning the Merge Path

<p>
  <img src="images/merge-based-spmv-slide-30.png" alt="Slide 30 showing the merge path for two sorted lists" width="49%">
  <img src="images/merge-based-spmv-slide-32.png" alt="Slide 32 showing the search diagonals" width="49%">
  <img src="images/merge-based-spmv-slide-36.png" alt="Slide 36 showing the starting points of the three partitions" width="49%">
  <img src="images/merge-based-spmv-slide-41.png" alt="Slide 41 showing the three partitions processing the merge path" width="49%">
</p>

The example merges two sorted lists, moving right for an item from the top list `X` and down for one from the side list `Y`, with ties going to `X`. Each step increases either `i` or `j` by one, so the diagonal `i + j = k` contains every possible cut after `k` steps. Cutting at steps 4 and 8 gives the three workers four steps each. To find the actual cut on a diagonal, a worker looks for the smallest `i` where the next item `X[i]` is strictly greater than `Y[j−1]`, the largest item already taken from `Y`. If the comparison fails, the cut has taken an item from `Y` before an item that should come first from `X`. Taking the first passing cut avoids taking extra items from `X`.

Merge-based CSR SpMV applies the same diagonal search to two sorted sequences already defined by the CSR layout. One contains the row-end offsets, and the other is the sequence of positions in the nonzero array. Taking a nonzero position adds one product to the running sum. Taking a row-end offset finishes a row. Each diagonal therefore marks a fixed number of these two operations combined, and its intersection with the merge path tells a worker which row and nonzero position to start from. Section 4.2 follows those cuts through a four-row matrix.

### 4.2 Algorithm Example Walkthrough

<p>
  <img src="images/merge-based-spmv-slide-43.png" alt="Slide 43 showing CSR row offsets and nonzero positions as merge inputs" width="49%">
  <img src="images/merge-based-spmv-slide-45.png" alt="Slide 45 showing the three CSR partition starts" width="49%">
</p>

In CSR SpMV, the top list contains the row-end offsets `[2, 2, 4, 8]`, and the side list is the implicit sequence of nonzero positions `[0, 1, ..., 7]`. A right step ends a row, and a down step processes one nonzero. A row end at offset `k` comes before nonzero position `k` because that position belongs to a later row. The repeated offset `2` gives the empty row its own step.

The four row ends and eight nonzeros give 12 steps. The same diagonal search divides them into three four-step partitions. The cut at step 8 lands inside the last row, allowing two workers to share its nonzeros.

<p>
  <img src="images/merge-based-spmv-slide-46.png" alt="Slide 46 showing product accumulation and row output" width="49%">
  <img src="images/merge-based-csrmv-slide-47.png" alt="Slide 47 showing the final row sum after combining partial sums" width="49%">
</p>

On a down step, a worker multiplies the stored value by the matching entry of `x` and adds the product to its running sum. On a right step, it emits the row's sum and resets the accumulator. The empty row emits zero because it has no products to accumulate.

For the last row, worker `p1` processes nonzero position 4 and worker `p2` processes positions 5–7. The slide calls the final correction a *fixup*. It adds the two partial sums, `1 + 3`, to obtain `y[3] = 4`.

## 5. Results

<p align="center">
  <img src="images/spmv-results-slide-48.png" alt="Slide 48 comparing cuSPARSE and merge-based SpMV runtimes and correlations on an NVIDIA K40" width="85%">
</p>

NVIDIA tested double-precision CSR SpMV on a K40 GPU across roughly 4,200 matrices. The horizontal axis orders matrices by size, likely the number of stored nonzeros (`nnz`), which determines how many products SpMV computes. Equally spaced horizontal ticks cover uneven size increments. The vertical axis is logarithmic, with a tenfold change in runtime at each major tick.

**Observations**:

- Runtime correlated more strongly with size for merge-based SpMV (0.79) than for cuSPARSE (0.31), so size was a better predictor of runtime for the merge-based method.
- Merge-based throughput was less sensitive to row-length variation (−0.02 vs. −0.24) and skew (−0.07 vs. −0.23).
- Merge-based runtime stays near a few hundredths of a millisecond until the elbow around the 100,000–200,000 size labels. Fixed overhead likely dominates before the elbow, and matrix work matters more beyond it.
- cuSPARSE is often faster on small matrices and varies more at similar sizes.

## 6. FPGA Design Implications

For the two-lane FPGA, a partitioning scheme is worth adopting if it reduces total cycles after accounting for stalls and partial-sum overhead.

- **Balance the work that costs cycles.** NVIDIA’s merge path counts both nonzeros and row boundaries. On the FPGA, MACs, row transitions, and memory stalls can have different costs. The command input accepts at most one command per cycle, bank conflicts can delay operand reads or result writes, and the row-hazard scoreboard can stall updates to the same output row. These limits determine how much concurrency the two lanes can sustain.
- **Split rows when the idle-cycle savings justify the reduction.** Whole-row ownership simplifies accumulation and writeback. Sharing a long row can keep both lanes busy, but the accelerator must retain and combine the partial sums before writing the final output. The benefit depends on how much idle time the split eliminates and how many cycles it adds for partial-sum handling.

**NVIDIA Research’s merge-based scheme** brings both tradeoffs into the hardware–software design. The host could search the merge path and send partition boundaries with the work commands. That adds host setup and command traffic, but the boundaries can be reused when the sparsity pattern and lane count stay fixed. Computing the boundaries on the FPGA instead saves those transfers but requires search logic and CSR row-offset reads. In either design, the lanes still need to combine partial sums for split rows. The benefit depends on whether the saved idle cycles outweigh boundary setup and reduction, and whether the command interface and memory banks can keep both lanes supplied.

Measure end-to-end cycles, lane utilization, and stalls from command supply, bank conflicts, and row hazards.

## 7. Conclusion

In NVIDIA’s GPU measurements, runtime tracked problem size more closely with merge-based partitioning, and throughput was less sensitive to variation in row length. Counting both nonzeros and row boundaries gives workers a more even share of the arithmetic and row-processing work. The tradeoff is extra work at partition boundaries, where partial sums from a split row must be combined before writing the final result.

NVIDIA’s results show why workload balance matters for GPU scalability. As more workers share a sparse matrix, a few overloaded workers can still determine when the computation finishes. Accounting for both nonzeros and row boundaries helps distribute that work and makes performance less sensitive to uneven row lengths. For future GPU SpMV designs, evaluate partitioning across a range of matrix sizes, row-length distributions, and worker counts, and report both speedup and runtime consistency.

## References

<a id="reference-1"></a>

[1] [Duane Merrill and Michael Garland. 2016. Merge-based parallel sparse matrix-vector multiplication. In Proceedings of the International Conference for High Performance Computing, Networking, Storage and Analysis (SC '16). IEEE Press, Article 58, 1–12.](https://dl.acm.org/doi/10.5555/3014904.3014982)
