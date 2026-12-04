"""Generate audited tables and cnsplots figures for the 60-graph Harwell-Boeing study
and the fixed O(mn) Order SAT encoding."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cbmp.graph import load_graph
from cbmp.validator import validated_bandwidth

REPORT = ROOT / "report"
FIG_DIR = REPORT / "figures"
SEC_DIR = REPORT / "sections"
SUMMARY_DIR = ROOT / "results/summary/hb60_audit"

METHODS = [
    ("sat_pairwise", "Pairwise SAT"),
    ("sat_order", "Order SAT"),
    ("cp_sat", "CP-SAT"),
    ("cplex_cp", "CP Optimizer"),
    ("cplex_mip", "CPLEX MIP"),
    ("gurobi_mip", "Gurobi MIP"),
]


def _tex_escape(text: str) -> str:
    return text.replace("_", r"\_")


def _fmt_cell(r: dict, degree_lb: int) -> str:
    if r.get("error_type") == "preflight_model_size_limit":
        return "Guard"
    if r["termination_reason"] == "license_error":
        return "License"
    if r["status"] == "OPTIMAL":
        return f"\\textbf{{{r['incumbent']}}}"
    if r["status"] == "FEASIBLE":
        lb = degree_lb
        if r["lower_bound"] is not None:
            lb = max(lb, int(round(r["lower_bound"])))
        return f"[{lb}, {r['incumbent']}]"
    return "No sol."


def _classify(r: dict) -> str:
    if r.get("error_type") == "preflight_model_size_limit":
        return "Guard"
    if r["termination_reason"] == "license_error":
        return "License"
    if r["status"] == "OPTIMAL":
        return "OPTIMAL"
    if r["status"] == "FEASIBLE":
        return "FEASIBLE"
    return "NO_SOLUTION"


def load_hb60():
    with (ROOT / "data/harwell_boeing_60_manifest.csv").open(newline="", encoding="utf-8") as f:
        manifest_rows = list(csv.DictReader(f))
    manifest = {r["instance"]: r for r in manifest_rows}
    records = [
        json.loads(line)
        for line in (ROOT / "results/raw/harwell_boeing_60_six_methods_30s.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    assert len(records) == 360, f"Expected 360 records, got {len(records)}"

    by_graph: dict[str, dict[str, dict]] = defaultdict(dict)
    graphs_cache = {}
    for r in records:
        gid = r["graph_id"]
        if gid not in graphs_cache:
            graphs_cache[gid] = load_graph(ROOT / manifest[gid]["graph_path"])
        g = graphs_cache[gid]
        if r["labeling"] is not None:
            validated_bandwidth(g.n, g.edges, r["labeling"], r["incumbent"])
        by_graph[gid][r["method"]] = r
    return manifest_rows, manifest, by_graph


def update_bcsstk01_and_bcspwr02_300s():
    import cnsplots as cns
    import pandas as pd

    # Load historical 300s pairwise on BCSSTK01 (commit 9df7be6)
    main_commit = "9df7be63e3a7c843c8b1eae836ef4fe3c440351d"
    hist_main = [
        json.loads(line)
        for line in (ROOT / "results/raw/six_method_benchmark.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    [pw_bcs] = [
        r for r in hist_main
        if r.get("commit_hash") == main_commit
        and r["graph_id"] == "bcsstk01"
        and r["method"] == "sat_pairwise"
    ]
    [ord_old_bcs] = [
        r for r in hist_main
        if r.get("commit_hash") == main_commit
        and r["graph_id"] == "bcsstk01"
        and r["method"] == "sat_order"
    ]

    # Load historical 300s pairwise on BCSPWR02
    hist_pwr = [
        json.loads(line)
        for line in (ROOT / "results/raw/bcspwr02_final.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    [pw_pwr] = [r for r in hist_pwr if r["method"] == "sat_pairwise"]

    # Load new 300s fixed order SAT runs
    fixed_runs = {
        r["graph_id"]: r
        for r in (
            json.loads(line)
            for line in (ROOT / "results/raw/order_fixed_300s_rerun.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        )
    }
    ord_new_bcs = fixed_runs["bcsstk01"]
    ord_new_pwr = fixed_runs["bcspwr02"]

    # Validate new labelings
    g_bcs = load_graph(ROOT / "data/benchmarks/harwell_boeing/graphs/bcsstk01.json")
    g_pwr = load_graph(ROOT / "data/benchmarks/harwell_boeing/graphs/bcspwr02.json")
    validated_bandwidth(g_bcs.n, g_bcs.edges, ord_new_bcs["labeling"], ord_new_bcs["incumbent"])
    validated_bandwidth(g_pwr.n, g_pwr.edges, ord_new_pwr["labeling"], ord_new_pwr["incumbent"])

    # 1. Update k23_table.tex (now comparing K=23 and K=12 on BCSSTK01)
    n, m = g_bcs.n, len(g_bcs.edges)
    pw_hist = {h["k"]: h for h in pw_bcs["decision_history"]}
    ord_hist = {h["k"]: h for h in ord_new_bcs["decision_history"]}
    rows_k = [
        r"\begin{table}[htbp]\centering\small",
        r"\caption{BCSSTK01 ($n=48$, $m=176$) clause counts and build times for Pairwise and the $O(mn)$ Order encoding at the first ($K=23$) and optimal ($K=12$) thresholds in the 300-second runs. Build time includes loading Glucose3.}",
        r"\label{tab:k23}\begin{tabular}{llrrrr}\hline",
        r"Threshold & Encoding & Variables & Edge clauses & All clauses & Build (s)\\\hline",
    ]
    for k in (23, 12):
        pw_edge = m * n * (n - min(n, 2 * k + 1))
        ord_edge = 2 * m * (n - k - 1)
        h_pw = pw_hist[k]
        h_ord = ord_hist[k]
        rows_k.append(
            f"$K={k}$ & Pairwise & {h_pw['num_variables']:,} & {pw_edge:,} & {h_pw['num_clauses']:,} & {h_pw['build_time']:.3f}\\\\"
        )
        rows_k.append(
            f"$K={k}$ & Order ($O(mn)$) & {h_ord['num_variables']:,} & {ord_edge:,} & {h_ord['num_clauses']:,} & {h_ord['build_time']:.3f}\\\\"
        )
    rows_k.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "k23_table.tex").write_text("\n".join(rows_k) + "\n", encoding="utf-8")

    # 2. Update bcspwr02_table.tex
    rows_pwr = [
        r"\begin{table}[htbp]\centering\small",
        r"\caption{BCSPWR02 ($n=49$, $m=59$), 300 seconds per encoding. Variables, clauses at $K=23$ and $K=7$, cumulative build time across all calls, decision count, final bounds, and termination reason.}",
        r"\label{tab:larger}\begin{tabular}{lrrrrrrc}\hline",
        r"Encoding & Vars & Clauses ($K{=}23$) & Clauses ($K{=}7$) & Build (s) & Calls & [LB, UB] & Reason\\\hline",
    ]
    for label, rec in [("Pairwise", pw_pwr), ("Order ($O(mn)$)", ord_new_pwr)]:
        h = {x["k"]: x for x in rec["decision_history"]}
        calls = sum(x["solve_time"] > 0 for x in rec["decision_history"])
        rows_pwr.append(
            f"{label} & {rec['num_variables']:,} & {h[23]['num_clauses']:,} & {h[7]['num_clauses']:,} "
            f"& {rec['build_time']:.3f} & {calls} & [{rec['lower_bound']}, {rec['incumbent']}] & {rec['termination_reason']}\\\\"
        )
    rows_pwr.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "bcspwr02_table.tex").write_text("\n".join(rows_pwr) + "\n", encoding="utf-8")

    # 3. Plot bcsstk01_thresholds.pdf (Pairwise vs Order O(mn^2) old vs Order O(mn) fixed)
    plot_rows = []
    for k in range(23, 10, -1):
        if k in pw_hist:
            plot_rows.append({"K": k, "Encoding": "Pairwise", "Clauses": pw_hist[k]["num_clauses"]})
        if k in ord_hist:
            plot_rows.append({"K": k, "Encoding": "Order (interval O(mn))", "Clauses": ord_hist[k]["num_clauses"]})
    ord_old_hist = {h["k"]: h for h in ord_old_bcs["decision_history"]}
    for k in range(23, 11, -1):
        if k in ord_old_hist:
            plot_rows.append({"K": k, "Encoding": "Order (pointwise O(mn^2))", "Clauses": ord_old_hist[k]["num_clauses"]})

    cns.setup_matplotlib()
    fig = cns.figure(width=390, height=190, unit="pt")
    ax = fig.add_subplot(111)
    cns.lineplot(data=pd.DataFrame(plot_rows), x="K", y="Clauses", hue="Encoding", marker="o", ax=ax)
    ax.invert_xaxis()
    ax.set(xlabel="Bandwidth threshold K (descending search order)", ylabel="Input clauses at one K")
    cns.savefig(str(FIG_DIR / "bcsstk01_thresholds.pdf"), fig=fig)

    print("BCSSTK01 300s fixed Order:", ord_new_bcs["status"], f"[{ord_new_bcs['lower_bound']},{ord_new_bcs['incumbent']}]",
          f"total_clauses={ord_new_bcs['num_clauses']:,} build={ord_new_bcs['build_time']:.3f}s")
    print("BCSPWR02 300s fixed Order:", ord_new_pwr["status"], f"[{ord_new_pwr['lower_bound']},{ord_new_pwr['incumbent']}]",
          f"total_clauses={ord_new_pwr['num_clauses']:,} build={ord_new_pwr['build_time']:.3f}s")


def generate_hb60_tables_and_figures(manifest_rows, manifest, by_graph):
    import cnsplots as cns
    import matplotlib.pyplot as plt
    import pandas as pd

    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)

    # Summary stats per method
    counts = {m: Counter() for m, _ in METHODS}
    max_n_opt = {m: 0 for m, _ in METHODS}
    max_n_feas = {m: 0 for m, _ in METHODS}

    for row in manifest_rows:
        gid = row["instance"]
        n = int(row["n"])
        for m, _ in METHODS:
            r = by_graph[gid][m]
            cat = _classify(r)
            counts[m][cat] += 1
            if cat == "OPTIMAL":
                max_n_opt[m] = max(max_n_opt[m], n)
                max_n_feas[m] = max(max_n_feas[m], n)
            elif cat == "FEASIBLE":
                max_n_feas[m] = max(max_n_feas[m], n)

    print("\n=== 60-GRAPH SUMMARY (30s budget) ===")
    for m, label in METHODS:
        c = counts[m]
        print(f"{label:14s} | OPT={c['OPTIMAL']:2d} FEAS={c['FEASIBLE']:2d} NS={c['NO_SOLUTION']:2d} "
              f"Guard={c['Guard']:2d} Lic={c['License']:2d} | max_n_opt={max_n_opt[m]:4d} max_n_feas={max_n_feas[m]:4d}")

    # 1. hb60_summary_table.tex
    sum_lines = [
        r"\begin{table}[htbp]\centering\small",
        r"\caption{Outcome summary across all 60 verified Harwell--Boeing graphs ($9 \le n \le 5{,}005$) under a uniform 30-second budget (one thread, seed 0). Guard denotes preflight size-limit rejection; License denotes solver license limits.}",
        r"\label{tab:hb60-summary}\begin{tabular}{lrrrrrrr}\hline",
        r"Method & OPT & FEAS & No sol. & Guard & License & Max $n$ (OPT) & Max $n$ (Feas.)\\\hline",
    ]
    for m, label in METHODS:
        c = counts[m]
        sum_lines.append(
            f"{label} & {c['OPTIMAL']} & {c['FEASIBLE']} & {c['NO_SOLUTION']} & {c['Guard']} & {c['License']} "
            f"& {max_n_opt[m] if max_n_opt[m] else '--'} & {max_n_feas[m] if max_n_feas[m] else '--'}\\\\"
        )
    sum_lines.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "hb60_summary_table.tex").write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    # 2. hb60_small_table.tex (all 12 graphs with n <= 112 where at least one SAT/MIP passes guard)
    small_rows = [r for r in manifest_rows if int(r["n"]) <= 112]
    sm_lines = [
        r"\begin{table}[htbp]\centering\scriptsize",
        r"\caption{Detailed six-method results on all 12 Harwell--Boeing graphs with $n \le 112$ under the uniform 30-second budget. Bold numbers are proven optima; intervals give $[\text{LB}, \text{UB}]$ at timeout. Notice that the $O(mn)$ Order SAT encoding passes the one-million-clause guard on all 12 graphs, whereas Pairwise SAT and both MIP models are guarded on \texttt{bcsstk02}, \texttt{dwt\_87}, and \texttt{bcsstk03}.}",
        r"\label{tab:hb60-small}\setlength{\tabcolsep}{3.5pt}\begin{tabular}{lrrcccccc}\hline",
        r"Instance & $n$ & $m$ & Pairwise SAT & Order SAT & CP-SAT & CP Optimizer & CPLEX MIP & Gurobi MIP\\\hline",
    ]
    print("\n=== 12 SMALL/MEDIUM GRAPHS (n <= 112) ===")
    for row in small_rows:
        gid = row["instance"]
        n, m_edges = int(row["n"]), int(row["m"])
        deg_lb = (int(row["max_degree"]) + 1) // 2
        cells = [_fmt_cell(by_graph[gid][m], deg_lb) for m, _ in METHODS]
        sm_lines.append(f"\\texttt{{{_tex_escape(gid)}}} & {n} & {m_edges:,} & " + " & ".join(cells) + r"\\")
        print(f"{gid:10s} n={n:3d} m={m_edges:4d} | " + " | ".join(c.replace("\\textbf{", "").replace("}", "*") for c in cells))
    sm_lines.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "hb60_small_table.tex").write_text("\n".join(sm_lines) + "\n", encoding="utf-8")

    # 3. hb60_large_table.tex (48 large graphs n > 112 summarized by size tier + full appendix table)
    large_rows = [r for r in manifest_rows if int(r["n"]) > 112]
    tiers = [
        ("Medium ($132 \\le n \\le 361$)", 113, 361),
        ("Large ($419 \\le n \\le 878$)", 362, 878),
        ("Very large ($918 \\le n \\le 1{,}473$)", 879, 1473),
        ("Extreme ($2{,}003 \\le n \\le 5{,}005$)", 1474, 10000),
    ]
    lg_lines = [
        r"\begin{table}[htbp]\centering\small",
        r"\caption{Scalability summary on the 48 larger Harwell--Boeing graphs ($132 \le n \le 5{,}005$, 30-second budget). All four SAT and MIP methods are rejected by the one-million-clause/constraint preflight guard on every graph in this tier. Columns show how many graphs return a validated feasible layout (Feas.), how many time out without a layout (No sol.), and the median incumbent bandwidth over graphs where both CP engines found a layout.}",
        r"\label{tab:hb60-large}\begin{tabular}{lrccccccc}\hline",
        r" & & \multicolumn{2}{c}{CP-SAT} & \multicolumn{2}{c}{CP Optimizer} & \multicolumn{3}{c}{Head-to-head (both feas.)}\\",
        r"Size tier & Graphs & Feas. & No sol. & Feas. & No sol. & Shared & CP-SAT better & CP Opt. better\\\hline",
    ]
    for label, lo, hi in tiers:
        sub = [r for r in large_rows if lo <= int(r["n"]) <= hi]
        cps_f = sum(_classify(by_graph[r["instance"]]["cp_sat"]) in ("OPTIMAL", "FEASIBLE") for r in sub)
        cps_ns = len(sub) - cps_f
        cpo_f = sum(_classify(by_graph[r["instance"]]["cplex_cp"]) in ("OPTIMAL", "FEASIBLE") for r in sub)
        cpo_ns = len(sub) - cpo_f
        shared, cps_win, cpo_win = 0, 0, 0
        for r in sub:
            a = by_graph[r["instance"]]["cp_sat"]
            b = by_graph[r["instance"]]["cplex_cp"]
            if a["incumbent"] is not None and b["incumbent"] is not None:
                shared += 1
                if a["incumbent"] < b["incumbent"]:
                    cps_win += 1
                elif b["incumbent"] < a["incumbent"]:
                    cpo_win += 1
        lg_lines.append(
            f"{label} & {len(sub)} & {cps_f} & {cps_ns} & {cpo_f} & {cpo_ns} & {shared} & {cps_win} & {cpo_win}\\\\"
        )
    lg_lines.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "hb60_large_table.tex").write_text("\n".join(lg_lines) + "\n", encoding="utf-8")

    # 4. Full 48-graph appendix table (two side-by-side panels of 24 rows each so it fits cleanly on 1 page!)
    half = (len(large_rows) + 1) // 2
    app_lines = [
        r"\begin{table}[htbp]\centering\scriptsize",
        r"\caption{Complete 30-second results for CP-SAT and IBM CP Optimizer on all 48 larger Harwell--Boeing graphs ($n \ge 132$). All SAT and MIP methods are guarded by the preflight limit on these graphs. Entries show validated incumbent bandwidth (or \texttt{--} when no layout was found before timeout); LB is the degree bound $\lceil\Delta(G)/2\rceil$.}",
        r"\label{tab:hb60-appendix}\setlength{\tabcolsep}{3pt}\begin{tabular}{lrrrcc|lrrrcc}\hline",
        r"Instance & $n$ & $m$ & LB & CP-SAT & CP Opt. & Instance & $n$ & $m$ & LB & CP-SAT & CP Opt.\\\hline",
    ]
    for i in range(half):
        left = large_rows[i]
        right = large_rows[i + half] if i + half < len(large_rows) else None

        def fmt_side(row):
            if row is None:
                return "& & & & &"
            gid = row["instance"]
            n, me = int(row["n"]), int(row["m"])
            lb = (int(row["max_degree"]) + 1) // 2
            a = by_graph[gid]["cp_sat"]["incumbent"]
            b = by_graph[gid]["cplex_cp"]["incumbent"]
            sa = str(a) if a is not None else "--"
            sb = str(b) if b is not None else "--"
            return f"\\texttt{{{_tex_escape(gid)}}} & {n} & {me:,} & {lb} & {sa} & {sb}"

        app_lines.append(f"{fmt_side(left)} & {fmt_side(right)}\\\\")
    app_lines.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "hb60_appendix_table.tex").write_text("\n".join(app_lines) + "\n", encoding="utf-8")

    # 5. cnsplots Figure: 60-graph outcomes & CP scalability
    cns.setup_matplotlib()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.1))

    # Panel A: stacked horizontal bar of outcomes across 60 graphs
    method_labels = [lbl for _, lbl in METHODS]
    cats = ["OPTIMAL", "FEASIBLE", "NO_SOLUTION", "Guard", "License"]
    cat_colors = {
        "OPTIMAL": "#2b8cbe",
        "FEASIBLE": "#7bccc4",
        "NO_SOLUTION": "#fdae6b",
        "Guard": "#bdbdbd",
        "License": "#e34a33",
    }
    left_acc = [0] * len(METHODS)
    y_pos = list(range(len(METHODS)))
    for cat in cats:
        vals = [counts[m][cat] for m, _ in METHODS]
        if any(vals):
            ax1.barh(y_pos, vals, left=left_acc, label=cat, color=cat_colors[cat], edgecolor="white", linewidth=0.5)
            left_acc = [a + b for a, b in zip(left_acc, vals)]
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(method_labels)
    ax1.invert_yaxis()
    ax1.set_xlabel("Number of graphs (out of 60)")
    ax1.set_title("(a) Outcome breakdown (30 s budget)")
    ax1.legend(loc="lower right", fontsize=7, frameon=True)

    # Panel B: incumbent bandwidth vs n (log x) for CP-SAT, CP Optimizer, and Order SAT
    scatter_rows = []
    for row in manifest_rows:
        gid = row["instance"]
        n = int(row["n"])
        for m, lbl in [("sat_order", "Order SAT"), ("cp_sat", "CP-SAT"), ("cplex_cp", "CP Optimizer")]:
            inc = by_graph[gid][m]["incumbent"]
            if inc is not None:
                scatter_rows.append({"n": n, "Bandwidth": inc, "Method": lbl})
    df_sc = pd.DataFrame(scatter_rows)
    cns.scatterplot(data=df_sc, x="n", y="Bandwidth", hue="Method", style="Method", s=24, alpha=0.85, ax=ax2)
    ax2.set_xscale("log")
    ax2.set_yscale("log")
    ax2.set_xlabel("Number of vertices n (log scale)")
    ax2.set_ylabel("Validated incumbent bandwidth (log scale)")
    ax2.set_title("(b) Incumbent bandwidth across 60 graphs")
    ax2.legend(loc="upper left", fontsize=7, frameon=True)

    fig.tight_layout()
    cns.savefig(str(FIG_DIR / "hb60_scalability.pdf"), fig=fig)

    # Save CSV summary ledger
    csv_rows = []
    for row in manifest_rows:
        gid = row["instance"]
        for m, _ in METHODS:
            r = by_graph[gid][m]
            csv_rows.append({
                "instance": gid,
                "n": row["n"],
                "m": row["m"],
                "max_degree": row["max_degree"],
                "method": m,
                "category": _classify(r),
                "status": r["status"],
                "termination_reason": r["termination_reason"],
                "lower_bound": r["lower_bound"],
                "incumbent": r["incumbent"],
                "build_time": r["build_time"],
                "solve_time": r["solve_time"],
                "total_time": r["total_time"],
                "num_variables": r["num_variables"],
                "num_clauses": r["num_clauses"],
            })
    with (SUMMARY_DIR / "hb60_30s_ledger.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)
    print(f"\nWrote tables to {SEC_DIR} and figures to {FIG_DIR}")


def main():
    manifest_rows, manifest, by_graph = load_hb60()
    update_bcsstk01_and_bcspwr02_300s()
    generate_hb60_tables_and_figures(manifest_rows, manifest, by_graph)


if __name__ == "__main__":
    main()
