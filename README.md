# Software-Hardware Co-Design for Data-Intensive Systems

Sparse matrix–vector multiplication (SpMV) and sparse matrix–matrix multiplication (SpMM) are used as the workload throughout the semester to study software–hardware co-design and design trade-offs. Both workloads store the sparse input matrix in compressed sparse row (CSR) format, a common sparse matrix representation supported by many numerical computing libraries.

## Workload Characterization and Memory Access Patterns

Projects | Workload | Description
--- | --- | ---
[Week 6-1][w6_1] | SpMV | Memory Footprint and Cache Mapping
[Week 6-2][w6_2] | SpMV | Memory Locality Profiling with Hotspots and Working-Set Sweeps
[Week 6-3][w6_3] | SpMM | Timing Local and Permuted Memory Layouts
[Week 6-4][w6_4] | SpMM | Memory Locality Profiling with Hotspots and Working-Set Sweeps

[w6_1]: projects/w6_1/
[w6_2]: projects/w6_2/
[w6_3]: projects/w6_3/
[w6_4]: projects/w6_4/

## Accelerator Design and Memory Subsystem

Projects | Workload | Description
--- | --- | ---
[Week 8][w8] | SpMV | DDR4 vs. HBM2 Memory Traffic with gem5 and Ramulator
[Week 9][w9] | SpMV | DDR3 Trace Replay and Row-Buffer Locality for an AXI4-Stream Accelerator
[Week 11-1][w11_1] | SpMV | Dual-Issue Accelerator MAC Scheduling with Row Hazards and Bank Conflicts

[w8]: projects/w8/
[w9]: projects/w9/
[w11_1]: projects/w11_1/

## Design Space Exploration (DSE) and Design of Experiments (DoE)

Projects | Workload | Description
--- | --- | ---
[Week 11-2][w11_2] | SpMV | Load Balancing Algorithms for Consistent Performance
[Week 12-1][w12_1] | SpMV | Design Space Exploration with Optuna: Comparing Search Strategies
[Week 12-2][w12_2] | SpMV | Design Space Exploration by Exhaustive Enumeration

[w11_2]: projects/w11_2/
[w12_1]: projects/w12_1/
[w12_2]: projects/w12_2/

<p align="center"><img src="images/banner.png" alt="banner" /></p>
