"""Generate audited tables and cnsplots figures for the 60-matrix (58 distinct)
Harwell-Boeing v4 benchmark (Order SAT with Sinz AMO and dihedral symmetry
breaking across all six methods) and 300-second SAT runs."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cbmp.graph import load_graph
from cbmp.validator import certify_record, validated_bandwidth

REPORT = ROOT / "report"
FIG_DIR = REPORT / "figures"
SEC_DIR = REPORT / "sections"
SUMMARY_DIR = ROOT / "results/summary/hb60_audit"

V4_JSONL = ROOT / "results/raw/harwell_boeing_60_six_methods_30s_v4_sym.jsonl"
SAT_SYM_300S_JSONL = ROOT / "results/raw/sat_sym_300s_rerun.jsonl"
MANIFEST_CSV = ROOT / "data/harwell_boeing_60_manifest.csv"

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
    if r.get("trivial_bound_closure"):
        return f"\\textbf{{{r['incumbent']}}}\\textsuperscript{{\\textdagger}}"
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
    if r.get("trivial_bound_closure"):
        return "OPT_TRIVIAL"
    if r.get("error_type") == "preflight_model_size_limit":
        return "Guard"
    if r["termination_reason"] == "license_error":
        return "License"
    if r["status"] == "OPTIMAL":
        return "OPT_SOLVER"
    if r["status"] == "FEASIBLE":
        return "FEASIBLE"
    return "NO_SOLUTION"


def load_hb60_v4():
    with MANIFEST_CSV.open(newline="", encoding="utf-8") as f:
        manifest_rows = list(csv.DictReader(f))
    manifest = {r["instance"]: r for r in manifest_rows}
    records = [
        json.loads(line)
        for line in V4_JSONL.read_text(encoding="utf-8").splitlines()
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
        certify_record(r, g.n, g.edges)
        by_graph[gid][r["method"]] = r
    return manifest_rows, manifest, by_graph


def update_bcsstk01_and_bcspwr02_300s():
    import cnsplots as cns
    import pandas as pd

    sym_runs = {
        (r["graph_id"], r["method"]): r
        for r in (
            json.loads(line)
            for line in SAT_SYM_300S_JSONL.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )
    }
    pw_bcs = sym_runs[("bcsstk01", "sat_pairwise")]
    pw_pwr = sym_runs[("bcspwr02", "sat_pairwise")]
    ord_sinz_bcs = sym_runs[("bcsstk01", "sat_order")]
    ord_sinz_pwr = sym_runs[("bcspwr02", "sat_order")]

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

    g_bcs = load_graph(ROOT / "data/benchmarks/harwell_boeing/graphs/bcsstk01.json")
    g_pwr = load_graph(ROOT / "data/benchmarks/harwell_boeing/graphs/bcspwr02.json")
    validated_bandwidth(g_bcs.n, g_bcs.edges, pw_bcs["labeling"], pw_bcs["incumbent"])
    validated_bandwidth(g_pwr.n, g_pwr.edges, pw_pwr["labeling"], pw_pwr["incumbent"])
    validated_bandwidth(g_bcs.n, g_bcs.edges, ord_new_bcs["labeling"], ord_new_bcs["incumbent"])
    validated_bandwidth(g_pwr.n, g_pwr.edges, ord_new_pwr["labeling"], ord_new_pwr["incumbent"])
    validated_bandwidth(g_bcs.n, g_bcs.edges, ord_sinz_bcs["labeling"], ord_sinz_bcs["incumbent"])
    validated_bandwidth(g_pwr.n, g_pwr.edges, ord_sinz_pwr["labeling"], ord_sinz_pwr["incumbent"])

    n, m = g_bcs.n, len(g_bcs.edges)
    pw_hist = {h["k"]: h for h in pw_bcs["decision_history"]}
    ord_hist = {h["k"]: h for h in ord_new_bcs["decision_history"]}
    ord_sinz_hist = {h["k"]: h for h in ord_sinz_bcs["decision_history"]}
    rows_k = [
        r"\begin{table}[pos=htbp]\centering\scriptsize",
        r"\caption{BCSSTK01 ($n=48$, $m=176$) variable/clause counts and build times at the first ($K=23$) and last common ($K=12$) thresholds of the 300-second runs. Build time includes loading Glucose3. Pairwise (SB) and Order $O(mn)$+Sinz AMO (SB) include dihedral symmetry breaking (\texttt{sat\_sym\_300s\_rerun.jsonl}, \texttt{4e0b939}* / \texttt{a41a6616}); Order $O(mn)$+PW AMO is the intermediate ablation without Sinz AMO or SB (\texttt{order\_fixed\_300s\_rerun.jsonl}).}",
        r"\label{tab:k23}\setlength{\tabcolsep}{4pt}\begin{tabular}{llrrrr}\hline",
        r"Threshold & Encoding & Variables & Edge clauses & All clauses & Build (s)\\\hline",
    ]
    for k in (23, 12):
        pw_edge = m * n * (n - min(n, 2 * k + 1))
        ord_edge = 2 * m * (n - k - 1)
        h_pw = pw_hist[k]
        h_ord = ord_hist[k]
        h_sinz = ord_sinz_hist[k]
        rows_k.append(
            f"$K={k}$ & Pairwise (SB) & {h_pw['num_variables']:,} & {pw_edge:,} & {h_pw['num_clauses']:,} & {h_pw['build_time']:.3f}\\\\"
        )
        rows_k.append(
            f"$K={k}$ & Order, $O(mn)$+PW AMO & {h_ord['num_variables']:,} & {ord_edge:,} & {h_ord['num_clauses']:,} & {h_ord['build_time']:.3f}\\\\"
        )
        rows_k.append(
            f"$K={k}$ & Order, $O(mn)$+Sinz AMO (SB) & {h_sinz['num_variables']:,} & {ord_edge:,} & {h_sinz['num_clauses']:,} & {h_sinz['build_time']:.3f}\\\\"
        )
    rows_k.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "k23_table.tex").write_text("\n".join(rows_k) + "\n", encoding="utf-8")

    rows_pwr = [
        r"\begin{table}[pos=htbp]\centering\scriptsize",
        r"\caption{BCSPWR02 ($n=49$, $m=59$), 300 seconds per encoding. Clauses are those of the first formula ($K=23$) and of $K=7$; build time is cumulative over all formulas; Calls counts decisions with positive solver time. Sources: Pairwise (SB) and Order $O(mn)$+Sinz AMO (SB), \texttt{sat\_sym\_300s\_rerun.jsonl} (\texttt{4e0b939}* / \texttt{a41a6616}); Order $O(mn)$+PW AMO, \texttt{order\_fixed\_300s\_rerun.jsonl}.}",
        r"\label{tab:larger}\setlength{\tabcolsep}{3.5pt}\begin{tabular}{lrrrrrrc}\hline",
        r"Encoding & Vars & Clauses ($K{=}23$) & Clauses ($K{=}7$) & Build (s) & Calls & [LB, UB] & Reason\\\hline",
    ]
    for label, rec in [
        ("Pairwise (SB)", pw_pwr),
        ("Order, $O(mn)$+PW AMO", ord_new_pwr),
        ("Order, $O(mn)$+Sinz AMO (SB)", ord_sinz_pwr),
    ]:
        h = {x["k"]: x for x in rec["decision_history"]}
        calls = sum(x["solve_time"] > 0 for x in rec["decision_history"])
        rows_pwr.append(
            f"{label} & {rec['num_variables']:,} & {h[23]['num_clauses']:,} & {h[7]['num_clauses']:,} "
            f"& {rec['build_time']:.3f} & {calls} & [{rec['lower_bound']}, {rec['incumbent']}] & {rec['termination_reason']}\\\\"
        )
    rows_pwr.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "bcspwr02_table.tex").write_text("\n".join(rows_pwr) + "\n", encoding="utf-8")

    plot_rows = []
    for k in range(23, 10, -1):
        if k in pw_hist:
            plot_rows.append({"K": k, "Encoding": "Pairwise O(n^3+mn^2) (SB)", "Clauses": pw_hist[k]["num_clauses"]})
        if k in ord_hist:
            plot_rows.append({"K": k, "Encoding": "Order O(n^3+mn) (PW AMO)", "Clauses": ord_hist[k]["num_clauses"]})
        if k in ord_sinz_hist:
            plot_rows.append({"K": k, "Encoding": "Order O(n^2+mn) (Sinz AMO, SB)", "Clauses": ord_sinz_hist[k]["num_clauses"]})

    cns.setup_matplotlib()
    fig = cns.figure(width=390, height=195, unit="pt")
    ax = fig.add_subplot(111)
    cns.lineplot(data=pd.DataFrame(plot_rows), x="K", y="Clauses", hue="Encoding", marker="o", ax=ax)
    ax.invert_xaxis()
    ax.set(xlabel="Bandwidth threshold K (descending search order)", ylabel="Input clauses at one K")
    ax.legend(loc="upper left", fontsize=6.5, frameon=True)
    cns.savefig(str(FIG_DIR / "bcsstk01_thresholds.pdf"), fig=fig)


def generate_hb60_tables_and_figures(manifest_rows, manifest, by_graph):
    import cnsplots as cns
    import matplotlib.pyplot as plt
    import pandas as pd

    SUMMARY_DIR.mkdir(parents=True, exist_ok=True)

    distinct_rows = [r for r in manifest_rows if not r.get("duplicate_of")]
    dup_rows = [r for r in manifest_rows if r.get("duplicate_of")]
    assert len(manifest_rows) == 60 and len(distinct_rows) == 58

    def compute_stats(rows_subset):
        counts = {m: Counter() for m, _ in METHODS}
        improved = {m: 0 for m, _ in METHODS}
        eq_identity_nontrivial = {m: 0 for m, _ in METHODS}
        worse_than_identity = {m: 0 for m, _ in METHODS}
        max_n_opt_solver = {m: 0 for m, _ in METHODS}
        max_n_improved = {m: 0 for m, _ in METHODS}
        for row in rows_subset:
            gid = row["instance"]
            n = int(row["n"])
            for m, _ in METHODS:
                r = by_graph[gid][m]
                cat = _classify(r)
                counts[m][cat] += 1
                id_bw = r["identity_bandwidth"]
                inc = r["incumbent"]
                if r.get("improved_over_identity"):
                    improved[m] += 1
                    max_n_improved[m] = max(max_n_improved[m], n)
                if cat == "OPT_SOLVER":
                    max_n_opt_solver[m] = max(max_n_opt_solver[m], n)
                if not r.get("trivial_bound_closure") and inc is not None:
                    if inc == id_bw:
                        eq_identity_nontrivial[m] += 1
                    elif inc > id_bw:
                        worse_than_identity[m] += 1
        return counts, improved, eq_identity_nontrivial, worse_than_identity, max_n_opt_solver, max_n_improved

    c60, imp60, eq60, worse60, maxopt60, maximp60 = compute_stats(manifest_rows)
    c58, imp58, eq58, worse58, maxopt58, maximp58 = compute_stats(distinct_rows)

    over_budget = []
    hard_killed = []
    for row in manifest_rows:
        gid = row["instance"]
        for m, _ in METHODS:
            r = by_graph[gid][m]
            if r["total_time"] > 35.0:
                over_budget.append((gid, m, round(r["total_time"], 2), r["status"], r.get("error_type")))
            if r.get("error_type") == "hard_timeout_killed":
                hard_killed.append((gid, m, round(r["total_time"], 2)))

    print("=== V4 (SYMMETRY BREAKING) AUDIT: 58 DISTINCT GRAPHS (60 MATRICES) ===")
    print("Duplicate matrices:", [(r["instance"], r["duplicate_of"]) for r in dup_rows])
    print("Runs > 35s:", over_budget)
    print("Hard-killed runs:", hard_killed)
    print("\n--- 58 DISTINCT GRAPHS ---")
    for m, label in METHODS:
        c = c58[m]
        print(
            f"{label:14s} | OPT_S={c['OPT_SOLVER']:2d} OPT_T={c['OPT_TRIVIAL']:2d} "
            f"FEAS={c['FEASIBLE']:2d} NS={c['NO_SOLUTION']:2d} Guard={c['Guard']:2d} Lic={c['License']:2d} | "
            f"Impr={imp58[m]:2d} EqId(nt)={eq58[m]:2d} WorseId={worse58[m]:2d} | "
            f"max_optS={maxopt58[m]:4d} max_impr={maximp58[m]:4d}"
        )
    print("\n--- 60 MATRICES ---")
    for m, label in METHODS:
        c = c60[m]
        print(
            f"{label:14s} | OPT_S={c['OPT_SOLVER']:2d} OPT_T={c['OPT_TRIVIAL']:2d} "
            f"FEAS={c['FEASIBLE']:2d} NS={c['NO_SOLUTION']:2d} Guard={c['Guard']:2d} Lic={c['License']:2d} | "
            f"Impr={imp60[m]:2d} EqId(nt)={eq60[m]:2d} WorseId={worse60[m]:2d}"
        )

    # 1. hb60_summary_table.tex (reports 58 distinct graphs, with 60-matrix note in caption)
    sum_lines = [
        r"\begin{table}[pos=htbp]\centering\scriptsize",
        r"\caption{Outcome summary on the 58 distinct Harwell--Boeing graphs (60 staged matrices; \texttt{bcsstk07}$\equiv$\texttt{bcsstk06} and \texttt{bcsstk12}$\equiv$\texttt{bcsstk11} are excluded from distinct counts) under the uniform 30-second budget with dihedral symmetry breaking across all six methods (v4, \texttt{4e0b939}* / \texttt{a41a6616}; Order SAT uses Sinz AMO; one thread, seed 0). \emph{OPT (solver)} counts optimality certified by the solver; \emph{OPT (triv.)} counts trivial bound closures ($\lceil\Delta/2\rceil = B_{\text{id}}$ or $\lfloor n/2\rfloor$) checked uniformly before size guards; \emph{Impr.} counts graphs strictly improving over the identity permutation. On unsolved graphs, the lower bound equals $\lceil\Delta(G)/2\rceil$ everywhere except Gurobi MIP on \texttt{ibm32} (7 vs.\ 6) and CP Optimizer on \texttt{bcspwr02} (6 vs.\ 3), \texttt{dwt\_59} (4 vs.\ 3), and \texttt{dwt\_72} (4 vs.\ 2).}",
        r"\label{tab:hb60-summary}\setlength{\tabcolsep}{4pt}\begin{tabular}{lrrrrrrrr}\hline",
        r"Method & OPT (solver) & OPT (triv.) & FEAS & No sol. & Guard & Impr. & Max $n$ (OPT\textsubscript{s}) & Max $n$ (Impr.)\\\hline",
    ]
    for m, label in METHODS:
        c = c58[m]
        sum_lines.append(
            f"{label} & {c['OPT_SOLVER']} & {c['OPT_TRIVIAL']} & {c['FEASIBLE']} & {c['NO_SOLUTION']} "
            f"& {c['Guard']} & {imp58[m]} & {maxopt58[m] if maxopt58[m] else '--'} "
            f"& {maximp58[m] if maximp58[m] else '--'}\\\\"
        )
    sum_lines.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "hb60_summary_table.tex").write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    # 2. hb60_small_table.tex (all 12 graphs with n <= 112, all distinct)
    small_rows = [r for r in distinct_rows if int(r["n"]) <= 112]
    sm_lines = [
        r"\begin{table}[pos=htbp]\centering\scriptsize",
        r"\caption{Detailed six-method results (v4, 30-second budget, dihedral symmetry breaking across all six methods; Order SAT uses Sinz AMO) on all 12 Harwell--Boeing graphs with $n \le 112$. \emph{Id.} is the identity-permutation bandwidth. Bold entries are proven optima; \textsuperscript{\textdagger} marks trivial bound closures ($\lceil\Delta/2\rceil = B_{\text{id}}$ or $\lfloor n/2\rfloor$). Intervals give $[\text{LB}, \text{UB}]$ at timeout, where LB is the degree bound $\lceil\Delta(G)/2\rceil$ except for Gurobi MIP on \texttt{ibm32} (LB 7) and CP Optimizer on \texttt{bcspwr02} (LB 6), \texttt{dwt\_59} (LB 4), and \texttt{dwt\_72} (LB 4).}",
        r"\label{tab:hb60-small}\setlength{\tabcolsep}{2.8pt}\begin{tabular}{lrrrcccccc}\hline",
        r"Instance & $n$ & $m$ & Id. & Pairwise SAT & Order SAT & CP-SAT & CP Optimizer & CPLEX MIP & Gurobi MIP\\\hline",
    ]
    print("\n=== 12 SMALL/MEDIUM GRAPHS (n <= 112) ===")
    for row in small_rows:
        gid = row["instance"]
        n, m_edges = int(row["n"]), int(row["m"])
        deg_lb = (int(row["max_degree"]) + 1) // 2
        id_bw = by_graph[gid]["sat_order"]["identity_bandwidth"]
        cells = [_fmt_cell(by_graph[gid][m], deg_lb) for m, _ in METHODS]
        sm_lines.append(
            f"\\texttt{{{_tex_escape(gid)}}} & {n} & {m_edges:,} & {id_bw} & " + " & ".join(cells) + r"\\"
        )
        print(
            f"{gid:10s} n={n:3d} m={m_edges:4d} id={id_bw:2d} | "
            + " | ".join(
                c.replace("\\textbf{", "").replace("}\\textsuperscript{\\textdagger}", "T").replace("}", "*")
                for c in cells
            )
        )
    sm_lines.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "hb60_small_table.tex").write_text("\n".join(sm_lines) + "\n", encoding="utf-8")

    # 3. hb60_large_table.tex (46 distinct graphs with n > 112, 48 matrices including 2 duplicates)
    large_distinct = [r for r in distinct_rows if int(r["n"]) > 112]
    tiers = [
        ("Medium ($132 \\le n \\le 361$)", 113, 361),
        ("Large ($419 \\le n \\le 878$)", 362, 878),
        ("Very large ($918 \\le n \\le 1{,}473$)", 879, 1473),
        ("Extreme ($2{,}003 \\le n \\le 5{,}005$)", 1474, 10000),
    ]
    lg_lines = [
        r"\begin{table}[pos=htbp]\centering\scriptsize",
        r"\caption{Scalability summary on the 46 distinct larger Harwell--Boeing graphs ($132 \le n \le 5{,}005$, 30-second budget, v4 with dihedral symmetry breaking). Pairwise SAT and both MIP methods are rejected by the one-million-clause/constraint guard on all 46 graphs; Order SAT (Sinz AMO) clears the guard on all 9 Medium graphs with $132 \le n \le 245$ (returning the identity bandwidth at timeout) and is guarded for $n \ge 307$ (see Table~\ref{tab:hb60-appendix}). Columns show graphs with a validated feasible layout (Feas.), strict improvements over identity (Impr.), timeouts without a layout (No sol.), and head-to-head CP comparisons.}",
        r"\label{tab:hb60-large}\setlength{\tabcolsep}{3.5pt}\begin{tabular}{lrccccccccc}\hline",
        r" & & \multicolumn{3}{c}{CP-SAT} & \multicolumn{3}{c}{CP Optimizer} & \multicolumn{3}{c}{Both feasible}\\",
        r"Size tier & Graphs & Feas. & Impr. & No sol. & Feas. & Impr. & No sol. & Shared & CP-SAT & CP Opt.\\\hline",
    ]
    for label, lo, hi in tiers:
        sub = [r for r in large_distinct if lo <= int(r["n"]) <= hi]
        cps_f = sum(_classify(by_graph[r["instance"]]["cp_sat"]) in ("OPT_SOLVER", "OPT_TRIVIAL", "FEASIBLE") for r in sub)
        cps_i = sum(bool(by_graph[r["instance"]]["cp_sat"].get("improved_over_identity")) for r in sub)
        cps_ns = len(sub) - cps_f
        cpo_f = sum(_classify(by_graph[r["instance"]]["cplex_cp"]) in ("OPT_SOLVER", "OPT_TRIVIAL", "FEASIBLE") for r in sub)
        cpo_i = sum(bool(by_graph[r["instance"]]["cplex_cp"].get("improved_over_identity")) for r in sub)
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
            f"{label} & {len(sub)} & {cps_f} & {cps_i} & {cps_ns} & {cpo_f} & {cpo_i} & {cpo_ns} "
            f"& {shared} & {cps_win} & {cpo_win}\\\\"
        )
    lg_lines.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "hb60_large_table.tex").write_text("\n".join(lg_lines) + "\n", encoding="utf-8")

    # 4. Full 48-matrix appendix table (with Id. column and duplicate footnotes)
    large_all = [r for r in manifest_rows if int(r["n"]) > 112]
    half = (len(large_all) + 1) // 2
    app_lines = [
        r"\begin{table}[pos=htbp]\centering\scriptsize",
        r"\caption{Complete 30-second v4 (dihedral symmetry breaking) results for Order SAT (Ord, Sinz AMO), CP-SAT (CP-S), and IBM CP Optimizer (CP-O) on all 48 larger Harwell--Boeing matrices ($n \ge 132$; 46 distinct graphs, with \textsuperscript{*} marking exact duplicates \texttt{bcsstk07}$\equiv$\texttt{bcsstk06} and \texttt{bcsstk12}$\equiv$\texttt{bcsstk11}). Pairwise SAT and both MIP methods are guarded on all 48 matrices. LB is $\lceil\Delta(G)/2\rceil$; Id.\ is identity bandwidth; \texttt{G} denotes preflight guard; \texttt{--} denotes timeout without a layout.}",
        r"\label{tab:hb60-appendix}\setlength{\tabcolsep}{1.8pt}\begin{tabular}{lrrrrccc|lrrrrccc}\hline",
        r"Instance & $n$ & $m$ & LB & Id. & Ord & CP-S & CP-O & Instance & $n$ & $m$ & LB & Id. & Ord & CP-S & CP-O\\\hline",
    ]
    for i in range(half):
        left = large_all[i]
        right = large_all[i + half] if i + half < len(large_all) else None

        def fmt_side(row):
            if row is None:
                return "& & & & & & &"
            gid = row["instance"]
            n, me = int(row["n"]), int(row["m"])
            lb = (int(row["max_degree"]) + 1) // 2
            id_bw = by_graph[gid]["cplex_cp"]["identity_bandwidth"]
            o_rec = by_graph[gid]["sat_order"]
            if o_rec.get("error_type") == "preflight_model_size_limit":
                so = "G"
            elif o_rec["incumbent"] is not None:
                so = str(o_rec["incumbent"])
            else:
                so = "--"
            a = by_graph[gid]["cp_sat"]["incumbent"]
            b = by_graph[gid]["cplex_cp"]["incumbent"]
            sa = str(a) if a is not None else "--"
            sb = str(b) if b is not None else "--"
            star = r"\textsuperscript{*}" if row.get("duplicate_of") else ""
            return f"\\texttt{{{_tex_escape(gid)}}}{star} & {n} & {me:,} & {lb} & {id_bw} & {so} & {sa} & {sb}"

        app_lines.append(f"{fmt_side(left)} & {fmt_side(right)}\\\\")
    app_lines.append(r"\hline\end{tabular}\end{table}")
    (SEC_DIR / "hb60_appendix_table.tex").write_text("\n".join(app_lines) + "\n", encoding="utf-8")

    # 5. cnsplots Figure: 58 distinct graphs outcomes & bandwidth ratio vs identity
    cns.setup_matplotlib()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.2))

    method_labels = [lbl for _, lbl in METHODS]
    cats = ["OPT_SOLVER", "OPT_TRIVIAL", "FEASIBLE", "NO_SOLUTION", "Guard"]
    cat_names = {
        "OPT_SOLVER": "OPT (solver)",
        "OPT_TRIVIAL": "OPT (trivial)",
        "FEASIBLE": "FEASIBLE",
        "NO_SOLUTION": "No sol.",
        "Guard": "Guard",
    }
    cat_colors = {
        "OPT_SOLVER": "#0868ac",
        "OPT_TRIVIAL": "#43a2ca",
        "FEASIBLE": "#7bccc4",
        "NO_SOLUTION": "#fdae6b",
        "Guard": "#bdbdbd",
    }
    left_acc = [0] * len(METHODS)
    y_pos = list(range(len(METHODS)))
    for cat in cats:
        vals = [c58[m][cat] for m, _ in METHODS]
        if any(vals):
            ax1.barh(
                y_pos, vals, left=left_acc, label=cat_names[cat],
                color=cat_colors[cat], edgecolor="white", linewidth=0.5,
            )
            left_acc = [a + b for a, b in zip(left_acc, vals)]
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(method_labels)
    ax1.invert_yaxis()
    ax1.set_xlabel("Number of distinct graphs (out of 58)")
    ax1.set_title("(a) Outcome breakdown (30 s, v4 + SB)")
    ax1.legend(loc="lower right", fontsize=6.5, frameon=True)

    scatter_rows = []
    for row in distinct_rows:
        gid = row["instance"]
        n = int(row["n"])
        for m, lbl in [
            ("sat_order", "Order SAT (O(n^2+mn), Sinz + SB)"),
            ("cp_sat", "CP-SAT"),
            ("cplex_cp", "CP Optimizer"),
        ]:
            r = by_graph[gid][m]
            inc = r["incumbent"]
            id_bw = r["identity_bandwidth"]
            if inc is not None and id_bw > 0:
                scatter_rows.append({"n": n, "Ratio": inc / id_bw, "Method": lbl})
    df_sc = pd.DataFrame(scatter_rows)
    cns.scatterplot(data=df_sc, x="n", y="Ratio", hue="Method", style="Method", s=24, alpha=0.85, ax=ax2)
    ax2.axhline(1.0, color="#636363", linestyle="--", linewidth=0.8)
    ax2.set_xscale("log")
    ax2.set_xlabel("Number of vertices n (log scale)")
    ax2.set_ylabel("Incumbent / identity bandwidth")
    ax2.set_title("(b) Solution quality vs. identity (58 graphs)")
    ax2.legend(loc="lower right", fontsize=6.5, frameon=True)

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
                "duplicate_of": row.get("duplicate_of", ""),
                "n": row["n"],
                "m": row["m"],
                "max_degree": row["max_degree"],
                "identity_bandwidth": r["identity_bandwidth"],
                "method": m,
                "category": _classify(r),
                "trivial_bound_closure": r.get("trivial_bound_closure"),
                "improved_over_identity": r.get("improved_over_identity"),
                "status": r["status"],
                "termination_reason": r["termination_reason"],
                "lower_bound": r["lower_bound"],
                "incumbent": r["incumbent"],
                "build_time": r["build_time"],
                "solve_time": r["solve_time"],
                "total_time": r["total_time"],
                "num_variables": r["num_variables"],
                "num_clauses": r["num_clauses"],
                "license_id": r.get("license_id"),
                "commit_hash": r.get("commit_hash"),
            })
    with (SUMMARY_DIR / "hb60_30s_v4_sym_ledger.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0].keys()))
        w.writeheader()
        w.writerows(csv_rows)
    print(f"\nWrote v4 tables to {SEC_DIR} and figures to {FIG_DIR}")


def main():
    manifest_rows, manifest, by_graph = load_hb60_v4()
    update_bcsstk01_and_bcspwr02_300s()
    generate_hb60_tables_and_figures(manifest_rows, manifest, by_graph)


if __name__ == "__main__":
    main()
