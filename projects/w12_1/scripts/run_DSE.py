#!/usr/bin/env python3
"""Week 12 instructor reference implementation. Do not distribute as starter code.
No simulator is launched. The CSV contains archived simulator observations and
analytical command-model results. Missing measurements are deliberately blank.
"""
import argparse
import csv
import hashlib
import itertools
import json
import statistics
import sys
from pathlib import Path

PATTERNS = ('clustered', 'scattered')
POLICIES = ('full', 'selective')  # Keep this order for seeded comparisons.
TILES = {'measured': [256, 512, 1024, 2048], 'model': [2**i for i in range(12)]}
DATA = Path(__file__).resolve().parent.parent / 'input' / 'W12_DSE_input_dataset.csv'


def load_data(path):
    """Read CSV; convert numeric columns to integers, not missing values to zero."""
    with path.open(newline='', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    integers = ('tile', 'rows', 'cols', 'macs', 'x_loads', 'command_count',
                'command_bytes', 'local_array_bytes', 'optimistic_core_cycles',
                'rtl_cycles', 'dram_cycles', 'dram_requests', 'dram_completed',
                'dram_outstanding')
    for row in rows:
        for field in integers:
            row[field] = int(row[field]) if row[field] else None
    return rows


def key(row):
    """Return the tile size and loading policy that identify a design within a block."""
    return (row['tile'], row['policy'])


def block(rows, space, pattern):
    """One workload and one evidence type only. Verify full Cartesian coverage."""
    subset = [r for r in rows if r['space'] == space and r['pattern'] == pattern]
    expected = set(itertools.product(TILES[space], POLICIES))
    if len(subset) != len(expected) or {key(r) for r in subset} != expected:
        raise ValueError('Missing or duplicate design keys')
    return subset


def validate(row):
    """TODO 1: reject invalid evidence before returning objectives.
    Check dimensions and stored MAC count; storage and cycle-bound formulas;
    command bytes = 8*(2 + MACs + X loads). For measured rows also check
    command_count, PASS, hash format, positive cycles >= bound and DRAM drain.
    For model rows require MODEL_ONLY and absent measurement/status/hash fields.
    Raise ValueError on any failed check; do not return invented objectives.
    """
    def require(ok, message):
        """Raise ValueError with the reason when a validation check fails."""
        if not ok:
            raise ValueError(message)

    R, T, M, L = (row[k] for k in ('rows', 'tile', 'macs', 'x_loads'))
    require(row['space'] in TILES and row['pattern'] in PATTERNS, 'unknown block')
    require(T in TILES[row['space']] and row['policy'] in POLICIES, 'invalid design')
    require((R, row['cols'], M) == (1024, 4096, 8192), 'workload dimensions/count')
    require(isinstance(L, int) and 0 < L <= 4096, 'invalid X loads')
    require(row['local_array_bytes'] == 2*T+4*R, 'storage mismatch')
    require(row['optimistic_core_cycles'] == 2+3*R+L+2*M, 'cycle bound mismatch')
    require(row['command_bytes'] == 8*(2+M+L), 'command bytes mismatch')

    if row['space'] == 'measured':
        require(row['evidence'] == 'RTL_AND_STANDALONE_DDR3' and row['correctness'] == 'PASS', 'not verified')
        digest = row['oracle_sha256']
        require(len(digest) == 64 and all(c in '0123456789abcdef' for c in digest), 'invalid reference hash')
        require(row['command_count'] == 2+M+L, 'command count mismatch')
        require(isinstance(row['rtl_cycles'], int) and row['rtl_cycles'] >= row['optimistic_core_cycles'], 'invalid RTL cycles')
        require(isinstance(row['dram_cycles'], int) and row['dram_cycles'] > 0, 'invalid DRAM cycles')
        require(isinstance(row['dram_requests'], int) and row['dram_requests'] > 0 and
                row['dram_requests'] == row['dram_completed'] and row['dram_outstanding'] == 0, 'incomplete DRAM replay')
    else:
        require(row['evidence'] == 'MODEL_ONLY', 'wrong evidence type')
        require(all(row[k] is None for k in ('command_count', 'rtl_cycles', 'dram_cycles', 'dram_requests', 'dram_completed', 'dram_outstanding')), 'unexpected measurement')
        require(not row['correctness'] and not row['oracle_sha256'], 'unexpected archived status/hash')


def objectives(row):
    """TODO 2: call validate; return (cycles, logical bytes), both minimized.
    Measured: rtl_cycles. Model: optimistic_core_cycles. Derive storage from T,R.
    """
    validate(row)
    cycles = row['rtl_cycles'] if row['space'] == 'measured' else row['optimistic_core_cycles']
    return (cycles, 2*row['tile'] + 4*row['rows'])


def dominates(a, b):
    """TODO 3a: vectors a,b; no worse in every component, better in >=1.
    Equal vectors do NOT dominate each other.
    """
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def frontier(rows):
    """TODO 3b: enumerate independently; return set of non-dominated design keys.
    Do not use Optuna to build the reference frontier. Preserve tied designs.
    """
    pairs = {key(row): objectives(row) for row in rows}
    return {k for k, a in pairs.items() if not any(dominates(b, a) for b in pairs.values())}


def run_study(rows, space, method, seed, budget):
    """TODO 4: implement sampler selection, objective and study execution.
    Use categorical tile and policy (same ordering as TILES and POLICIES).
    GridSampler(space, seed=seed), RandomSampler(seed=seed), or
    NSGAIISampler(seed=seed, population_size=4). Use two minimize directions,
    n_trials=budget, n_jobs=1; return the study. Let invalid rows fail explicitly.
    No simulator call: objective looks up the key and returns objectives(row).
    """
    import optuna
    lookup = {key(r): r for r in rows}
    domains = {'tile': TILES[space], 'policy': list(POLICIES)}

    if method == 'grid':
        sampler = optuna.samplers.GridSampler(domains, seed=seed)
    elif method == 'random':
        sampler = optuna.samplers.RandomSampler(seed=seed)
    elif method == 'nsga2':
        sampler = optuna.samplers.NSGAIISampler(seed=seed, population_size=4)
    else:
        raise ValueError('unknown sampler')

    def objective(trial):
        """Sample a design and return the objectives from its validated dataset row."""
        tile = trial.suggest_categorical('tile', domains['tile'])
        policy = trial.suggest_categorical('policy', domains['policy'])
        return objectives(lookup[(tile, policy)])

    study = optuna.create_study(directions=['minimize', 'minimize'], sampler=sampler)
    study.optimize(objective, n_trials=budget, n_jobs=1)
    return study


def summarize(study, rows):
    """TODO 5: calculate from trials and best_trials, not from hardcoded answers.
    Require all trials COMPLETE. Derive seen keys, observed front keys/pairs,
    reference keys/pairs from frontier(rows). Return a dict containing
    trials, unique, duplicates, coverage, configuration_recall, pair_recall,
    non_global_front. Coverage denominator = number of feasible designs.
    Deduplicate keys and objective pairs separately. Recalls are fractions.
    """
    from optuna.trial import TrialState
    if not all(t.state == TrialState.COMPLETE for t in study.trials):
        raise ValueError('failed trial; do not summarize as complete')
    lookup = {key(r): r for r in rows}
    reference = frontier(rows)
    reference_pairs = {objectives(lookup[k]) for k in reference}
    def trial_key(t):
        """Return the tile size and loading policy sampled by a trial."""
        return (t.params['tile'], t.params['policy'])
    seen = {trial_key(t) for t in study.trials}
    observed = {trial_key(t) for t in study.best_trials}
    observed_pairs = {tuple(t.values) for t in study.best_trials}
    return dict(trials=len(study.trials), unique=len(seen), duplicates=len(study.trials)-len(seen),
                coverage=len(seen)/len(rows), configuration_recall=len(observed & reference)/len(reference),
                pair_recall=len(observed_pairs & reference_pairs)/len(reference_pairs),
                non_global_front=len(observed-reference))


def audit(rows):
    """Check dataset coverage, row validity, and reference hashes within measured blocks."""
    if len(rows) != 64 or any(r['space'] not in TILES or r['pattern'] not in PATTERNS for r in rows):
        raise ValueError('Unexpected dataset shape')
    for space, pattern in itertools.product(TILES, PATTERNS):
        subset = block(rows, space, pattern)
        for row in subset:
            validate(row)
        if space == 'measured':
            if len({r['oracle_sha256'] for r in subset}) != 1:
                raise ValueError('Reference changed across designs')
    print('DATA_AUDIT=PASS (archived evidence checks, not fresh simulation)')


def analyze(rows):
    """Print paired conditional effects. Students calculate interaction in report."""
    for pattern in PATTERNS:
        subset = block(rows, 'measured', pattern)
        lookup = {key(r): r for r in subset}
        print('\n', pattern, 'frontier:', sorted(frontier(subset)))
        print('tile  cycles_saved  reduction_pct  X_loads_saved  bytes_saved  DDR3_cycles_saved')
        for tile in TILES['measured']:
            f, s = (lookup[(tile, p)] for p in POLICIES)
            saved = f['rtl_cycles'] - s['rtl_cycles']
            print(tile, saved, f"{100*saved/f['rtl_cycles']:.3f}",
                  f['x_loads']-s['x_loads'], f['command_bytes']-s['command_bytes'],
                  f['dram_cycles']-s['dram_cycles'])


def export(path, rows):
    """Write records to a new CSV using the first record's keys as column names."""
    with path.open('x', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def search(rows, out, data_path):
    """Run seeded studies by block and export metadata, summaries, and trial records."""
    import optuna
    if optuna.__version__ != '4.6.0':
        print('WARNING: lecture uses Optuna 4.6.0; results may differ with', optuna.__version__)
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    out.mkdir()  # Refuse to overwrite a prior run.

    # Record the versions and hashes needed to identify the inputs to this run.
    (out/'run_info.json').write_text(json.dumps({
        'python': sys.version, 'optuna': optuna.__version__,
        'dataset_sha256': hashlib.sha256(data_path.read_bytes()).hexdigest(),
        'script_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'evidence': 'cached RTL or analytical bound, no simulator calls',
        'seeds': list(range(5)), 'n_jobs': 1}, indent=2)+'\n')

    summaries, raw = [], []
    for space, pattern in itertools.product(TILES, PATTERNS):
        subset = block(rows, space, pattern)

        # Set budgets per evidence type and use the same seeds for randomized samplers.
        plan = [('grid', 0, len(subset))]
        plan += [('random', seed, 4 if space == 'measured' else 12) for seed in range(5)]
        if space == 'model':
            plan += [('nsga2', seed, 12) for seed in range(5)]

        for method, seed, budget in plan:
            try:
                study = run_study(subset, space, method, seed, budget)
                stats = summarize(study, subset)
            except Exception as exc:
                # Save the failing study's context before propagating the error.
                (out/'failure.json').write_text(json.dumps(dict(space=space, pattern=pattern,
                    method=method, seed=seed, error=repr(exc)), indent=2)+'\n')
                raise

            # Verify the trial budget and use exhaustive grid search to check the reference frontier.
            if stats['trials'] != budget:
                raise ValueError('Trial budget mismatch')
            if method == 'grid' and (stats['coverage'], stats['configuration_recall'],
                                     stats['pair_recall']) != (1, 1, 1):
                raise ValueError('Grid disagrees with independent frontier')

            # Store one summary per study and one record per evaluated trial.
            prefix = dict(space=space, pattern=pattern, method=method, seed=seed)
            summaries.append(dict(prefix, **stats))
            best_numbers = {t.number for t in study.best_trials}
            for t in study.trials:
                raw.append(dict(prefix, trial=t.number, tile=t.params['tile'],
                                policy=t.params['policy'], cycles=t.values[0],
                                local_array_bytes=t.values[1], observed_front=t.number in best_numbers))

    # Export complete results after every study passes the checks.
    export(out/'search_summary.csv', summaries)
    export(out/'search_trials.csv', raw)

    # Group runs by block and sampler for the terminal report.
    for space, pattern in itertools.product(TILES, PATTERNS):
        for method in ('grid', 'random', 'nsga2'):
            group = [r for r in summaries if (r['space'], r['pattern'], r['method']) == (space, pattern, method)]
            if group:
                print(space, pattern, method, 'coverage %',
                      round(100*statistics.mean(r['coverage'] for r in group), 2),
                      'mean duplicates', round(statistics.mean(r['duplicates'] for r in group), 2),
                      'pair recovery runs', sum(r['pair_recall'] == 1 for r in group), '/', len(group),
                      'mean config recall', round(statistics.mean(r['configuration_recall'] for r in group), 3))
    print('SEARCH_COMPLETE', out)


def selftest(rows):
    """Small public fixtures: useful feedback, not the answer to the real dataset."""
    assert dominates((1, 2), (2, 2))
    assert not dominates((1, 2), (1, 2))
    assert not dominates((1, 3), (2, 2))
    audit(rows)
    good = block(rows, 'measured', 'clustered')[0]
    for bad in (dict(good, dram_outstanding=1), dict(good, local_array_bytes=0),
                dict(good, correctness='FAIL'), dict(good, rtl_cycles=None)):
        try:
            objectives(bad)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid evidence accepted')
    print('PUBLIC_SELFTEST=PASS')


def main():
    """Parse arguments, load the dataset, and dispatch the requested lab stage."""
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['inspect', 'audit', 'selftest', 'analyze', 'search'])
    p.add_argument('--data', type=Path, default=DATA)
    p.add_argument('--out', type=Path, default=Path('week12_search'))
    a = p.parse_args()

    rows = load_data(a.data)
    print('Python:', sys.version.split()[0], 'CSV SHA256:', hashlib.sha256(a.data.read_bytes()).hexdigest())

    if a.stage == 'inspect':
        for space, pattern in itertools.product(TILES, PATTERNS):
            print(space, pattern, 'designs:', len(block(rows, space, pattern)))
        print('First row:', rows[0])
    elif a.stage == 'audit':
        audit(rows)
    elif a.stage == 'selftest':
        selftest(rows)
    elif a.stage == 'analyze':
        audit(rows)
        analyze(rows)
    else:
        audit(rows)
        search(rows, a.out, a.data)


if __name__ == '__main__':
    main()
