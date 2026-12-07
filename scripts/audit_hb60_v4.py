"""Audit v4 benchmark records (dihedral symmetry breaking across all six methods)
and 300s symmetry-breaking SAT runs against report tables and prose."""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cbmp.graph import load_graph
from cbmp.manifest import graph_statistics
from cbmp.validator import certify_record, validated_bandwidth

MANIFEST = ROOT / "data/harwell_boeing_60_manifest.csv"
V4_JSONL = ROOT / "results/raw/harwell_boeing_60_six_methods_30s_v4_sym.jsonl"
SAT_SYM_300S_JSONL = ROOT / "results/raw/sat_sym_300s_rerun.jsonl"
REPORT = ROOT / "report"


def main() -> int:
    rows = list(csv.DictReader(MANIFEST.open(newline="", encoding="utf-8")))
    mf = {r["instance"]: r for r in rows}
    distinct = [r for r in rows if not r.get("duplicate_of")]
    recs = [json.loads(l) for l in V4_JSONL.read_text(encoding="utf-8").splitlines() if l.strip()]

    errors: list[str] = []
    if len(recs) != 360:
        errors.append(f"Expected 360 records, got {len(recs)}")

    by_graph: dict[str, dict[str, dict]] = defaultdict(dict)
    graphs = {}
    validated_count = 0

    for idx, r in enumerate(recs, 1):
        gid = r["graph_id"]
        if gid not in graphs:
            graphs[gid] = load_graph(ROOT / mf[gid]["graph_path"])
        g = graphs[gid]
        by_graph[gid][r["method"]] = r
        deg = graph_statistics(g.n, g.edges)["max_degree"]
        deg_lb = (deg + 1) // 2
        max_ub = g.n // 2

        if r["labeling"] is not None:
            bw = validated_bandwidth(g.n, g.edges, r["labeling"], r["incumbent"])
            validated_count += 1
            if bw > max_ub:
                errors.append(f"Line {idx} ({gid}/{r['method']}): incumbent {bw} > floor(n/2)={max_ub}")
        certify_record(r, g.n, g.edges)

        if r["total_time"] > 35.0:
            errors.append(f"Line {idx} ({gid}/{r['method']}): total_time {r['total_time']:.2f}s > 35s")
        if r.get("error_type") == "hard_timeout_killed":
            errors.append(f"Line {idx} ({gid}/{r['method']}): hard_timeout_killed")

        if r["status"] == "OPTIMAL":
            if not r["optimality_proven"]:
                errors.append(f"Line {idx} ({gid}/{r['method']}): OPTIMAL without optimality_proven")
            if r["termination_reason"] == "timeout":
                errors.append(f"Line {idx} ({gid}/{r['method']}): timeout marked OPTIMAL")
            if r["lower_bound"] is None or int(round(r["lower_bound"])) != r["incumbent"]:
                errors.append(f"Line {idx} ({gid}/{r['method']}): OPTIMAL with LB={r['lower_bound']} != UB={r['incumbent']}")
            if r["method"].startswith("sat_") and not r.get("trivial_bound_closure"):
                hist = r.get("decision_history") or []
                if r["incumbent"] != deg_lb and not any(h["k"] == r["incumbent"] - 1 and h["status"] == "UNSAT" for h in hist):
                    errors.append(f"Line {idx} ({gid}/{r['method']}): SAT OPTIMAL without UNSAT at B-1 or B==LB")

        if r["lower_bound"] is not None and r["incumbent"] is not None:
            if r["lower_bound"] < deg_lb - 1e-6:
                errors.append(f"Line {idx} ({gid}/{r['method']}): LB {r['lower_bound']} < deg_lb {deg_lb}")

        if r["method"] == "gurobi_mip" and r.get("error_type") != "preflight_model_size_limit" and not r.get("trivial_bound_closure"):
            if r.get("license_id") != 2874474 or r.get("size_limited") is not False:
                errors.append(f"Line {idx} ({gid}/gurobi_mip): unexpected license {r.get('license_id')}/{r.get('size_limited')}")

    # Validate 300s symmetry-breaking SAT runs
    sym_300 = {
        (r["graph_id"], r["method"]): r
        for r in (json.loads(l) for l in SAT_SYM_300S_JSONL.read_text(encoding="utf-8").splitlines() if l.strip())
    }
    for gid in ("bcsstk01", "bcspwr02"):
        for m in ("sat_pairwise", "sat_order"):
            if (gid, m) not in sym_300:
                errors.append(f"Missing ({gid}, {m}) in {SAT_SYM_300S_JSONL.name}")
                continue
            r = sym_300[(gid, m)]
            g = graphs[gid]
            validated_bandwidth(g.n, g.edges, r["labeling"], r["incumbent"])
            certify_record(r, g.n, g.edges)

    summary_tex = (REPORT / "sections/hb60_summary_table.tex").read_text(encoding="utf-8")
    k23_tex = (REPORT / "sections/k23_table.tex").read_text(encoding="utf-8")
    pwr_tex = (REPORT / "sections/bcspwr02_table.tex").read_text(encoding="utf-8")
    main_tex = (REPORT / "main.tex").read_text(encoding="utf-8")
    disc_tex = (REPORT / "sections/discussion.tex").read_text(encoding="utf-8")
    concl_tex = (REPORT / "sections/conclusion.tex").read_text(encoding="utf-8")

    method_labels = [
        ("sat_pairwise", "Pairwise SAT"),
        ("sat_order", "Order SAT"),
        ("cp_sat", "CP-SAT"),
        ("cplex_cp", "CP Optimizer"),
        ("cplex_mip", "CPLEX MIP"),
        ("gurobi_mip", "Gurobi MIP"),
    ]
    for m, label in method_labels:
        opt_s = sum(by_graph[r["instance"]][m]["status"] == "OPTIMAL" and not by_graph[r["instance"]][m].get("trivial_bound_closure") for r in distinct)
        opt_t = sum(bool(by_graph[r["instance"]][m].get("trivial_bound_closure")) for r in distinct)
        feas = sum(by_graph[r["instance"]][m]["status"] == "FEASIBLE" for r in distinct)
        ns = sum(by_graph[r["instance"]][m]["status"] == "NO_SOLUTION" and by_graph[r["instance"]][m].get("error_type") != "preflight_model_size_limit" for r in distinct)
        guard = sum(by_graph[r["instance"]][m].get("error_type") == "preflight_model_size_limit" for r in distinct)
        impr = sum(bool(by_graph[r["instance"]][m].get("improved_over_identity")) for r in distinct)
        expected_prefix = f"{label} & {opt_s} & {opt_t} & {feas} & {ns} & {guard} & {impr} &"
        if expected_prefix not in summary_tex:
            errors.append(f"Summary table mismatch for {label}: expected '{expected_prefix}'")

    bcs_ord = {h["k"]: h for h in sym_300[("bcsstk01", "sat_order")]["decision_history"]}
    bcs_pw = {h["k"]: h for h in sym_300[("bcsstk01", "sat_pairwise")]["decision_history"]}
    for k in (23, 12):
        for expected_c in (f"{bcs_ord[k]['num_clauses']:,}", f"{bcs_pw[k]['num_clauses']:,}"):
            if expected_c not in k23_tex:
                errors.append(f"k23_table.tex missing clause count {expected_c} at K={k}")

    pwr_ord = {h["k"]: h for h in sym_300[("bcspwr02", "sat_order")]["decision_history"]}
    for needle in [
        f"{sym_300[('bcspwr02', 'sat_order')]['num_variables']:,}",
        f"{pwr_ord[23]['num_clauses']:,}",
        f"{pwr_ord[7]['num_clauses']:,}",
        f"{sym_300[('bcspwr02', 'sat_order')]['build_time']:.3f}",
    ]:
        if needle not in pwr_tex:
            errors.append(f"bcspwr02_table.tex missing Sinz SB value '{needle}'")

    for text_name, txt in [("main.tex", main_tex), ("conclusion.tex", concl_tex)]:
        norm = " ".join(txt.split())
        for needle in [
            "58 distinct", "23{,}410", "302{,}664", "0.366", "41.22", "245",
            "5 nontrivial optima", "4 nontrivial optima", "24 distinct graphs", "39 distinct graphs",
        ]:
            if needle not in norm:
                errors.append(f"{text_name} missing expected audited figure/phrase: '{needle}'")

    norm_disc = " ".join(disc_tex.split())
    for needle in ["23{,}410", "0.366", "19{,}538", "245", "41.22", "26.64"]:
        if needle not in norm_disc:
            errors.append(f"discussion.tex missing expected audited figure/phrase: '{needle}'")

    print(f"Records checked: {len(recs)} (+4 300s SB SAT) | Validated labelings: {validated_count + 4} | Discrepancies: {len(errors)}")
    for e in errors:
        print("  ERROR:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
