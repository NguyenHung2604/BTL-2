# Cyclic Bandwidth Minimization Problem

This repository implements and compares exact methods for the **Cyclic
Bandwidth Minimization Problem (CBMP)**.

Given a simple undirected graph $G=(V,E)$, assign each vertex a distinct
position $p(v)\in\{0,\ldots,n-1\}$ on a circle. The cyclic distance between
positions is

$$
d_n(i,j)=\min(|i-j|,\;n-|i-j|).
$$

The objective is to minimize the largest cyclic distance over all edges:

$$
\min_p\ \max_{\{u,v\}\in E} d_n(p(u),p(v)).
$$

For an edgeless graph, the objective is 0. Positions 0 and $n-1$ are
adjacent.

## Methods

The solver supports six methods:

- Pairwise SAT and order SAT encodings, solved with Glucose3.
- OR-Tools CP-SAT and IBM CP Optimizer.
- CPLEX MIP and Gurobi MIP, using the same assignment-based formulation.

Every reported labeling is checked by the independent validator. A feasible
labeling is not an optimality proof: `OPTIMAL` is reported only when the solver
proves the result or the incumbent meets a valid lower bound. Timeout,
unknown, size-guard, and license errors are kept distinct from infeasibility.
The wall-time budget covers model construction and the complete optimization
search, including all SAT thresholds.

## Requirements and installation

Python 3.10 or later is required. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Run the test suite with:

```powershell
python -m pytest -q
```

The `dev` extra includes the SAT and data dependencies. To install the optional
solver APIs as well:

```powershell
python -m pip install -e ".[dev,engines]"
```

CPLEX and Gurobi also require their native solver installations and valid
licenses. IBM CP Optimizer must be available as `cpoptimizer` on `PATH`.
Install the plotting dependencies only when regenerating report figures:

```powershell
python -m pip install -e ".[plots]"
```

## Run a solver

The command prints one JSON result. For example, solve `cycle6` with pairwise
SAT:

```powershell
python scripts/solve.py data/toy/cycle6.json --method sat_pairwise --time-limit-seconds 10
```

Supported `--method` values are `sat_pairwise`, `sat_order`, `cp_sat`,
`cplex_cp`, `cplex_mip`, and `gurobi_mip`. Use `--k K` with either SAT method
to solve the decision problem “is there a labeling with bandwidth at most
K?”. For `cycle6`, $K=1$ is satisfiable and $K=0$ is unsatisfiable.

Run the small six-method smoke configuration, writing to a new log so the
archived results remain untouched:

```powershell
python scripts/benchmark.py --config configs/smoke.json --output results/raw/local_smoke.jsonl
```

To inspect planned model sizes without starting the solvers:

```powershell
python scripts/benchmark.py --config configs/benchmark.json --dry-run
```

The full six-method configuration uses a 300-second target per
instance-method run, one thread, and a preflight model-size guard. To execute
it, install the optional solver APIs, ensure native solvers and licenses are
available, and choose a new output file:

```powershell
python scripts/benchmark.py --config configs/benchmark.json --output results/raw/local_benchmark.jsonl
```

The runner writes JSONL, validates incumbents, and resumes completed runs in
the selected output file. Use a new `--output` path to keep archived results
unchanged.

## Data and results

The normalized graph files and dataset metadata are listed in
[`data/manifest.csv`](data/manifest.csv). The main benchmark contains three
verified Harwell–Boeing graphs: JGL009 ($n=9,m=32$), BCSSTK01
($n=48,m=176$), and BP 400 ($n=822,m=4015$). Additional experiments cover
IBM32, BCSPWR01, and a separate BCSPWR02 comparison. Matrix entries are
normalized to simple undirected edges; the reported edge count is not the raw
matrix nonzero count.

### Main six-method benchmark

The table summarizes the 300-second, one-thread results in the final report.
Intervals show `[lower bound, validated incumbent]`; they do not imply that
the optimum is known.

| Instance | Result |
|---|---|
| JGL009 | All six methods proved the optimum 4. |
| BCSSTK01 | Pairwise SAT `[6,12]`; order SAT `[6,13]`; CP-SAT `[6,12]`; CPLEX MIP `[6,18]`; Gurobi MIP `[6,15]`; CP Optimizer `[6,12]`. None of these six runs proved optimality within this benchmark. |
| BP 400 | CP-SAT returned `[147,399]` and CP Optimizer `[147,263]`, without proving optimality. The other four methods were stopped by the preflight size guard before solving. |

In the separate 10-second supplement, both SAT encodings proved bandwidth 4
on BCSPWR01 and returned `[6,9]` on IBM32. On the separate 300-second
BCSPWR02 run, pairwise SAT, order SAT, and Gurobi MIP all returned `[3,7]`
without proving optimality.

These are results from a small set of selected instances, not evidence for a
general runtime ranking. A size-guard result is not a timeout or an
infeasibility result.

The final report is [`report/Report_BTL-final-end.pdf`](report/Report_BTL-final-end.pdf).
The main and supplemental manifests are `data/manifest.csv` and
`data/manifest_supplement.csv`. Raw benchmark records are stored in
`results/` and `results/raw/`; the report identifies the exact runs used for
each table.

## Reproduce report evidence

With the `plots` extra installed, rebuild the audited ledger, matched-threshold
table, and figure from the archived JSONL records:

```powershell
python scripts/report_evidence.py
```

This regenerates derived evidence files; it does not rerun the solvers or
compile the report PDF.

## Team contributions

| Member | Contribution | Responsibilities |
|---|---:|---|
| Nguyen Minh Hung | 34% | Led the project; developed the pairwise SAT encoding and shared SAT search procedure; contributed to the OR-Tools CP-SAT baseline; compared encoding size and construction time; wrote the discussion and integrated the report. |
| Nguyen Minh Duc | 33% | Developed the order SAT encoding and decoder; wrote its correctness proof; implemented the IBM CP Optimizer baseline; analyzed SAT/UNSAT outcomes across thresholds and compared rebuilt with incremental SAT solving. |
| Ninh Ngoc Hung | 33% | Developed the shared MIP model and IBM CPLEX MIP/Gurobi implementations; prepared Harwell–Boeing graphs; developed the independent validator and small-graph exhaustive checks; built the benchmark runner; integrated CP-SAT into the runner; produced tables and plots; analyzed model size and scalability. |

## Repository layout

- `src/cbmp/encodings/` — SAT encodings.
- `src/cbmp/solvers/` and `src/core/` — solver adapters and shared search.
- `src/cbmp/validator.py` — independent labeling validator.
- `tests/` — correctness and regression tests.
- `data/` and `configs/` — normalized graphs, manifests, and run settings.
- `scripts/` — solving, benchmarking, validation, and report utilities.
- `results/` — archived JSONL runs and generated summaries.
- `report/` — LaTeX source, figures, and the final PDF.
