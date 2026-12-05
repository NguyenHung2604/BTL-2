"""Audit v2 benchmark records against AGENTS.md hard rules and report LaTeX tables/text."""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cbmp.graph import load_graph
from cbmp.manifest import graph_statistics
from cbmp.validator import certify_record, validated_bandwidth

MANIFEST = ROOT / "data/harwell_boeing_60_manifest.csv"
V2_JSONL = ROOT / "results/raw/harwell_boeing_60_six_methods_30s_v2.jsonl"
REPORT = ROOT / "report"


def main() -> int:
    rows = list(csv.DictReader(MANIFEST.open(newline="", encoding="utf-8")))
    mf = {r["instance"]: r for r in rows}
    distinct = [r for r in rows if not r.get("duplicate_of")]
    recs = [json.loads(l) for l in V2_JSONL.read_text(encoding="utf-8").splitlines() if l.strip()]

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

    # Verify summary table numbers against v2 distinct 58 graphs
    summary_tex = (REPORT / "sections/hb60_summary_table.tex").read_text(encoding="utf-8")
    main_tex = (REPORT / "main.tex").read_text(encoding="utf-8")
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

    # Verify abstract & conclusion key numbers
    for text_name, txt in [("main.tex", main_tex), ("conclusion.tex", concl_tex)]:
        for needle in ["58 distinct", "2874474", "0.683", "5.746", "3.390", "3 nontrivial optima", "2 nontrivial optima", "24 distinct graphs", "44 distinct graphs"]:
            if needle not in txt:
                errors.append(f"{text_name} missing expected audited figure/phrase: '{needle}'")

    print(f"Records checked: {len(recs)} | Validated labelings: {validated_count} | Discrepancies: {len(errors)}")
    for e in errors:
        print("  ERROR:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
