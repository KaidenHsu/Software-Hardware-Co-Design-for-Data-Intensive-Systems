#!/usr/bin/env python3
"""Analyze the 16 course-verified SpMV designs and export reproducible results."""
import argparse
import csv
from itertools import product
import json
from pathlib import Path

WORKLOADS = ("clustered", "scattered")
TILES = (256, 512, 1024, 2048)
POLICIES = ("full", "selective")
STORAGE_BUDGET_BYTES = 6 * 1024
NUMERIC_FIELDS = ("tile_entries", "rows", "columns", "mac_commands", "x_load_commands", "rtl_sim_cycles")
INPUT_FIELDS = ("workload", "tile_entries", "load_policy", "rows", "columns",
                "mac_commands", "x_load_commands", "rtl_sim_cycles", "oracle_status")
COMPARISON_METRICS = ("x_load_commands", "command_bytes", "rtl_sim_cycles")


def read_rows(path):
    """Read the course CSV and convert integer fields."""
    with Path(path).open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = set(INPUT_FIELDS) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Missing columns: {sorted(missing)}")

        rows = []
        for line, row in enumerate(reader, start=2):
            record = {field: row[field] for field in INPUT_FIELDS}
            for field in NUMERIC_FIELDS:
                try:
                    record[field] = int(record[field])
                except (TypeError, ValueError) as error:
                    raise ValueError(f"Line {line}: {field} must be an integer") from error
            rows.append(record)
    return rows


def validate(records):
    """Require exactly one verified record for every expected combination."""
    expected = set(product(WORKLOADS, TILES, POLICIES))
    designs = {}
    for row in records:
        key = row["workload"], row["tile_entries"], row["load_policy"]
        if key not in expected or key in designs:
            raise ValueError(f"Unexpected or duplicate design: {key}")
        if (row["rows"], row["columns"], row["mac_commands"]) != (1024, 4096, 8192):
            raise ValueError(f"Incorrect workload dimensions or MAC count: {key}")
        if row["oracle_status"] != "PASS":
            raise ValueError(f"Unverified design: {key}")
        if row["x_load_commands"] < 0 or row["rtl_sim_cycles"] <= 0:
            raise ValueError(f"Invalid measured counts: {key}")
        designs[key] = row

    if missing := expected - designs.keys():
        raise ValueError(f"Missing designs: {sorted(missing)}")
    return designs


def derive_metrics(row):
    """Calculate command traffic, logical storage, and the single-lane bound."""
    rows, tile = row["rows"], row["tile_entries"]
    macs, loads = row["mac_commands"], row["x_load_commands"]
    commands = macs + loads + 2
    command_bytes = 8 * commands
    modeled_cycles = 2 + 3 * rows + loads + 2 * macs

    # The DMA-byte proxy includes the INT32 output vector.
    return {
        **row,
        "command_count": commands,
        "command_bytes": command_bytes,
        "dma_proxy_bytes": command_bytes + 4 * rows,
        "logical_storage_bytes": 2 * tile + 4 * rows,
        "modeled_min_cycles": modeled_cycles,
        "rtl_excess_cycles": row["rtl_sim_cycles"] - modeled_cycles,
    }


def compare_policies(full, selective):
    """Compute full-minus-selective savings for one matched pair."""
    result = {"workload": full["workload"], "tile_entries": full["tile_entries"]}
    for metric in COMPARISON_METRICS:
        baseline = full[metric]
        saved = baseline - selective[metric]
        result[f"{metric}_saved"] = saved
        # A zero full-policy denominator leaves the percentage undefined.
        result[f"{metric}_reduction_pct"] = 100 * saved / baseline if baseline else None
    return result


def measure_interactions(comparisons):
    """Compare absolute policy savings against fixed tile and workload baselines."""
    results = []
    for workload, tile in product(WORKLOADS, TILES):
        current = comparisons[workload, tile]
        tile_baseline = comparisons[workload, TILES[0]]

        # The difference of matched effects holds the other factor fixed.
        for metric in COMPARISON_METRICS:
            key = f"{metric}_saved"
            results.append({
                "workload": workload,
                "tile_entries": tile,
                "metric": metric,
                "tile_baseline_entries": TILES[0],
                "tile_by_policy": current[key] - tile_baseline[key],
                "policy_by_workload_scattered_minus_clustered": (
                    comparisons["scattered", tile][key] - comparisons["clustered", tile][key]
                    if workload == "scattered" else None
                ),
            })
    return results


def dominates(left, right):
    """Return whether the left design strictly dominates the right design."""
    objectives = ("rtl_sim_cycles", "logical_storage_bytes")
    return (all(left[key] <= right[key] for key in objectives)
            and any(left[key] < right[key] for key in objectives))


def pareto_frontier(rows):
    """Return the non-dominated designs for one workload, preserving ties."""
    return [row for row in rows if not any(dominates(other, row) for other in rows)]


def choose_design(designs):
    """Minimize worst-case measured cycles under the budget for both workloads."""
    candidates = []
    for tile, policy in product(TILES, POLICIES):
        rows = [designs[workload, tile, policy] for workload in WORKLOADS]
        storage = max(row["logical_storage_bytes"] for row in rows)
        if storage <= STORAGE_BUDGET_BYTES:
            cycles = {row["workload"]: row["rtl_sim_cycles"] for row in rows}
            candidates.append({
                "tile_entries": tile,
                "load_policy": policy,
                "logical_storage_bytes": storage,
                "rtl_sim_cycles_by_workload": cycles,
                "worst_case_rtl_sim_cycles": max(cycles.values()),
            })

    # Prefer smaller storage on a cycle tie, then use a stable design ordering.
    candidates.sort(key=lambda row: (row["worst_case_rtl_sim_cycles"], row["logical_storage_bytes"],
                                     row["tile_entries"], row["load_policy"]))
    return {
        "storage_budget_bytes": STORAGE_BUDGET_BYTES,
        "ranking": ["worst_case_rtl_sim_cycles", "logical_storage_bytes", "tile_entries", "load_policy"],
        "selected_design": candidates[0] if candidates else None,
        "feasible_designs": candidates,
    }


def write_csv(path, rows):
    """Write a nonempty sequence of same-schema records."""
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def analyze(records, out_dir):
    """Validate the input and write metrics, comparisons, frontiers, and decision."""
    # TODO A: independently validate uniqueness and matched-workload invariants.
    validated = validate(records)

    # TODO B: compute command counts, bytes, logical storage, and optimistic bound.
    designs = {key: derive_metrics(validated[key]) for key in product(WORKLOADS, TILES, POLICIES)}

    # TODO C: compute paired full-vs-selective improvements by workload and tile.
    comparisons = {
        (workload, tile): compare_policies(designs[workload, tile, "full"], designs[workload, tile, "selective"])
        for workload, tile in product(WORKLOADS, TILES)
    }

    # TODO D: enumerate non-dominated designs under cycles + logical storage.
    frontier = [
        row for workload in WORKLOADS
        for row in pareto_frontier([row for row in designs.values() if row["workload"] == workload])
    ]

    # TODO E: choose a configuration under a 6-KiB budget; report both workloads.
    decision = choose_design(designs)

    # Create output only after the complete input has passed validation.
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / "design_metrics.csv", list(designs.values()))
    write_csv(out_dir / "matched_comparisons.csv", list(comparisons.values()))
    write_csv(out_dir / "interactions.csv", measure_interactions(comparisons))
    write_csv(out_dir / "pareto_frontiers.csv", frontier)
    (out_dir / "decision.json").write_text(json.dumps(decision, indent=2) + "\n", encoding="utf-8")


def main():
    """Parse CLI arguments and report input or output errors."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)

    # Resolve the default relative to the directory where the command runs.
    parser.add_argument(
        "--out", type=Path, default=Path("output"),
        help="output directory (default: %(default)s/)",
    )
    args = parser.parse_args()

    try:
        analyze(read_rows(args.input), args.out)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
