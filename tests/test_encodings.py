from itertools import combinations
from pathlib import Path
import random

import pytest

from brute_force import optimum
from cbmp.encodings import order, pairwise
from cbmp.graph import Graph, canonical_identity_labeling, load_graph, symmetry_anchors
from cbmp.objective import bandwidth
from cbmp.solvers.sat import decide, solve as solve_sat
from cbmp.validator import validate_solution

TOY = Path(__file__).resolve().parents[1] / "data/toy"


@pytest.mark.parametrize("graph", [
    Graph("empty", 0, ()), Graph("single", 1, ()), Graph("isolates", 4, ()),
    Graph("disconnected", 5, ((0, 3), (2, 4))),
    Graph("star", 6, tuple((0, v) for v in range(1, 6))),
    Graph("complete", 5, tuple(combinations(range(5), 2))),
    load_graph(TOY / "cycle6.json"), load_graph(TOY / "path5.json"),
    load_graph(TOY / "scrambled_path8.json"),
    Graph("eight", 8, ((0, 7), (2, 4), (1, 5))),
], ids=lambda graph: graph.name)
@pytest.mark.parametrize("encoding", ["pairwise", "order"])
@pytest.mark.parametrize("use_symmetry_breaking", [True, False])
def test_all_thresholds_against_brute_force(graph, encoding, use_symmetry_breaking):
    best = optimum(graph)
    v_star, u_star = symmetry_anchors(graph.n, graph.edges)
    for k in range(-1, graph.n // 2 + 1):
        result = decide(graph, encoding, k, 10, use_symmetry_breaking=use_symmetry_breaking)
        assert result.status == ("SAT" if best <= k else "UNSAT")
        if best <= k:
            value = bandwidth(graph, result.labels)
            assert value <= k and validate_solution(graph, result.labels, value)
            if use_symmetry_breaking and v_star is not None:
                assert result.labels[v_star] == 0
                if u_star is not None and graph.n >= 3:
                    assert result.labels[u_star] <= graph.n // 2


def test_symmetry_anchors_tie_breaking_and_canonical_identity():
    # Vertex 2 has degree 3 (highest); its neighbors are 0 (deg 1), 1 (deg 2), 3 (deg 2).
    # Tie-break on u_star selects vertex 1 (smallest index among max-degree neighbors).
    g = Graph("tie_break", 5, ((0, 2), (1, 2), (2, 3), (1, 4), (3, 4)))
    assert symmetry_anchors(g.n, g.edges) == (2, 1)
    canon = canonical_identity_labeling(g.n, g.edges)
    assert canon[2] == 0 and canon[1] <= g.n // 2
    assert bandwidth(g, canon) == bandwidth(g, list(range(g.n)))
    assert symmetry_anchors(4, ()) == (0, None)
    assert symmetry_anchors(1, ()) == (None, None)


def test_symmetry_breaking_exhaustive_small_graphs_n_le_7():
    rng = random.Random(20261207)
    graphs = [
        Graph("pair_edge", 2, ((0, 1),)),
        Graph("pair_empty", 2, ()),
        Graph("tri_edge", 3, ((1, 2),)),
        Graph("star_center_3", 6, ((3, 0), (3, 1), (3, 2), (3, 4), (3, 5))),
        Graph("disconn_7", 7, ((1, 5), (5, 2), (2, 6), (3, 4))),
    ]
    for n in range(3, 8):
        for prob in (0.25, 0.5, 0.75):
            edges = tuple(
                (u, v) for u in range(n) for v in range(u + 1, n) if rng.random() < prob
            )
            graphs.append(Graph(f"rand_n{n}_p{prob}", n, edges))

    for g in graphs:
        best = optimum(g)
        v_star, u_star = symmetry_anchors(g.n, g.edges)
        for encoding in ("pairwise", "order"):
            res = solve_sat(g, encoding, 10, use_symmetry_breaking=True)
            assert res.status == "OPTIMAL"
            assert res.bandwidth == best
            assert validate_solution(g, res.labels, best)
            if v_star is not None and res.decision_history:
                # Only assert anchor positions when SAT actually produced the winning labeling
                # (trivial bound closure at identity may return identity without SAT call).
                if any(h["status"] == "SAT" for h in res.decision_history):
                    assert res.labels[v_star] == 0
                    if u_star is not None and g.n >= 3:
                        assert res.labels[u_star] <= g.n // 2


def test_symmetry_breaking_clause_counts_and_all_baselines_on_toys():
    from cbmp.solvers import cp_sat, cplex_cp, cplex_mip, gurobi_mip

    g = load_graph(TOY / "scrambled_path8.json")
    c_on, _ = order.build(g, 2, use_symmetry_breaking=True)
    c_off, _ = order.build(g, 2, use_symmetry_breaking=False)
    assert len(c_on) == len(c_off) + 2

    pw_on, _ = pairwise.build(g, 2, use_symmetry_breaking=True)
    pw_off, _ = pairwise.build(g, 2, use_symmetry_breaking=False)
    assert len(pw_on) == len(pw_off) + 1 + (g.n - 1 - g.n // 2)

    for toy_name in ("path5.json", "cycle6.json", "scrambled_path8.json"):
        tg = load_graph(TOY / toy_name)
        v_star, u_star = symmetry_anchors(tg.n, tg.edges)
        for solver_fn in (
            lambda x: solve_sat(x, "pairwise", 10, use_symmetry_breaking=True),
            lambda x: solve_sat(x, "order", 10, use_symmetry_breaking=True),
            lambda x: cp_sat.solve(x, 10, use_symmetry_breaking=True),
            lambda x: cplex_cp.solve(x, 10, use_symmetry_breaking=True),
            lambda x: cplex_mip.solve(x, 10, use_symmetry_breaking=True),
            lambda x: gurobi_mip.solve(x, 10, use_symmetry_breaking=True),
        ):
            r = solver_fn(tg)
            if r.termination_reason == "license_error":
                continue
            assert r.status == "OPTIMAL"
            assert r.bandwidth == 1
            assert validate_solution(tg, r.labels, 1)
            if r.method not in ("sat_pairwise", "sat_order") or any(
                h["status"] == "SAT" for h in (r.decision_history or [])
            ):
                assert r.labels[v_star] == 0
                if u_star is not None and tg.n >= 3:
                    assert r.labels[u_star] <= tg.n // 2
