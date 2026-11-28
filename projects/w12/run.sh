#!/usr/bin/env bash
# Run the Week 12 lab against the bundled dataset and refresh output/.
set -euo pipefail

lab_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
solution="$lab_dir/scripts/run_DSE.py"
dataset="$lab_dir/input/W12_DSE_input_dataset.csv"
python="$lab_dir/.venv/bin/python"
results="$lab_dir/output"
log="$lab_dir/run.log"
work_dir=""

# Serialize runs so setup and result replacement cannot race.
lock_dir="$lab_dir/.dse-run.lock"
if ! mkdir -- "$lock_dir"; then
    printf 'Could not acquire lab run lock: %s\n' "$lock_dir" >&2
    exit 1
fi

cleanup() {
    local status=$?

    # Restore the previous results if publication stopped after moving them aside.
    if [[ -n "$work_dir" ]]; then
        if [[ -d "$work_dir/previous" && ! -e "$results" && ! -L "$results" ]]; then
            if ! mv -- "$work_dir/previous" "$results"; then
                printf 'Previous results are available at %s\n' "$work_dir/previous" >&2
                rmdir -- "$lock_dir"
                return 1
            fi
        fi
        rm -rf -- "$work_dir"
    fi
    rmdir -- "$lock_dir"
    return "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# Start a fresh log after acquiring the lock so runs cannot mix output.
: > "$log"
first_command=true

run_command() {
    # Space command blocks and quote arguments for replay in Bash.
    {
        if [[ "$first_command" == false ]]; then
            printf '\n\n\n'
        fi
        printf '$'
        printf ' %q' "$@"
        printf '\n\n'
    } | tee -a "$log"
    first_command=false

    "$@" 2>&1 | tee -a "$log"
}

if [[ ! -x "$python" ]]; then
    run_command python3.11 -m venv "$lab_dir/.venv"
fi
run_command "$python" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 11) else "The lab requires Python 3.11 in .venv.")'

# Pip reuses installed packages that already satisfy the requirements.
run_command "$python" -m pip install -r "$lab_dir/requirements.txt"
run_command "$python" -c 'import optuna; print("Optuna:", optuna.__version__)'

for stage in inspect audit selftest analyze; do
    run_command "$python" "$solution" "$stage" --data "$dataset"
done

# The search command creates its output directory. Publish only after it succeeds.
work_dir=$(mktemp -d "$lab_dir/.dse-run.XXXXXX")
run_command "$python" "$solution" search --data "$dataset" --out "$work_dir/results"
if [[ -L "$results" || ( -e "$results" && ! -d "$results" ) ]]; then
    printf 'Expected a directory at %s\n' "$results" >&2
    exit 1
fi
if [[ -d "$results" ]]; then
    mv -- "$results" "$work_dir/previous"
fi
mv -- "$work_dir/results" "$results"
printf 'Search results: %s\n' "$results" | tee -a "$log"
