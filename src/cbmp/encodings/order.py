"""Pure threshold encoding. Positive y[v,t] means labels[v] <= t."""

from collections.abc import Sequence
from time import perf_counter
from typing import TypedDict

from ..graph import Graph, symmetry_anchors


class OrderMetadata(TypedDict):
    n: int
    var_map: dict[tuple[int, int], int]
    num_variables: int


def threshold(v: int, t: int, n: int) -> int:
    return 1 + v * (n - 1) + t


def different_from(v: int, i: int, n: int) -> list[int]:
    """Encode p[v] != i as p[v] <= i-1 OR p[v] > i, omitting false boundary terms."""
    literals: list[int] = []
    if i > 0:
        literals.append(threshold(v, i - 1, n))
    if i < n - 1:
        literals.append(-threshold(v, i, n))
    return literals


def _build_diff_table(n: int) -> list[list[list[int]]]:
    return [[different_from(v, i, n) for i in range(n)] for v in range(n)]


def _append_directed_distance_clauses(
    a: int,
    b: int,
    n: int,
    k: int,
    diff_a: list[list[int]],
    append,
) -> None:
    """Forbid k + 1 <= p[b] - p[a] <= n - k - 1 using O(n) interval clauses."""
    base_a = 1 + a * (n - 1)
    base_b = 1 + b * (n - 1)
    limit = n - k - 1
    y_ak = base_a + k
    for i in range(limit):
        y_b_lo = base_b + i + k
        if i <= k:
            hi = i + n - k - 1
            if hi < n - 1:
                append(diff_a[i] + [y_b_lo, -(base_b + hi)])
            else:
                append(diff_a[i] + [y_b_lo])
        else:
            # For k + 1 <= i <= n - k - 2, p[a] in [k+1, i] and p[b] >= i+k+1
            # always satisfy k + 1 <= p[b] - p[a] <= n - k - 2 < n - k.
            append([y_ak, -(base_a + i), y_b_lo])


def build(
    graph: Graph,
    k: int,
    *,
    deadline: float | None = None,
    use_symmetry_breaking: bool = True,
) -> tuple[list[list[int]], OrderMetadata]:
    """Monotone chains select one position. Forbid collisions (Sinz AMO) and distant edge pairs."""
    n = graph.n
    if deadline is not None and perf_counter() >= deadline:
        raise TimeoutError("CNF build deadline reached")

    var_map = {(v, t): threshold(v, t, n) for v in graph.vertices for t in range(n - 1)}
    if n < 2:
        total_vars = 0
    elif n == 2:
        total_vars = 2
    else:
        total_vars = 3 * n * n - 5 * n
    metadata: OrderMetadata = {"n": n, "var_map": var_map, "num_variables": total_vars}
    if k < 0:
        return [[]], metadata

    clauses: list[list[int]] = [
        [-var_map[v, t], var_map[v, t + 1]]
        for v in graph.vertices
        for t in range(n - 2)
    ]

    if n < 2:
        return clauses, metadata

    if n == 2:
        y0 = threshold(0, 0, 2)
        y1 = threshold(1, 0, 2)
        clauses.append([-y0, -y1])
        clauses.append([y0, y1])
    else:
        # Channeled Sequential Counter AMO (Sinz, 2005): O(n^2) variables and clauses.
        # Indicator x(v, i) for p(v) = i:
        #   i = 0     -> +y_{v,0}
        #   i = n - 1 -> -y_{v,n-2}
        #   1..n-2    -> fresh variable x_{v,i} with [y_{v,i-1}, -y_{v,i}, x_{v,i}]
        next_var = n * (n - 1) + 1
        x_base = next_var
        n_mid = n - 2
        next_var += n * n_mid
        s_base = next_var

        append_clause = clauses.append
        for v in range(n):
            if deadline is not None and (v & 63) == 0 and perf_counter() >= deadline:
                raise TimeoutError("CNF build deadline reached")
            y_v0 = 1 + v * (n - 1)
            x_v_off = x_base + v * n_mid - 1
            for i in range(1, n - 1):
                append_clause([y_v0 + i - 1, -(y_v0 + i), x_v_off + i])

        for i in range(n):
            if deadline is not None and (i & 31) == 0 and perf_counter() >= deadline:
                raise TimeoutError("CNF build deadline reached")
            if i == 0:
                x_lits = [1 + v * (n - 1) for v in range(n)]
            elif i == n - 1:
                x_lits = [-(1 + v * (n - 1) + (n - 2)) for v in range(n)]
            else:
                x_lits = [x_base + v * n_mid + (i - 1) for v in range(n)]

            s_off = s_base + i * n_mid - 1  # s_{u,i} for u in 1..n-2
            s1 = s_off + 1
            x0 = x_lits[0]
            x1 = x_lits[1]
            append_clause([-x0, s1])
            append_clause([-x1, s1])
            append_clause([-x0, -x1])
            for u in range(2, n - 1):
                s_prev = s_off + (u - 1)
                s_curr = s_off + u
                xu = x_lits[u]
                append_clause([-s_prev, s_curr])
                append_clause([-xu, s_curr])
                append_clause([-s_prev, -xu])
            append_clause([-(s_off + (n - 2)), -x_lits[n - 1]])

    # Forbid edge endpoints placed at positions exceeding cyclic distance k.
    if k < n // 2 and graph.edges:
        diff_table = _build_diff_table(n)
        edge_clauses: list[list[int]] = []
        append_edge = edge_clauses.append
        for idx, (u, v) in enumerate(graph.edges):
            if deadline is not None and (idx & 63) == 0 and perf_counter() >= deadline:
                raise TimeoutError("CNF build deadline reached")
            _append_directed_distance_clauses(u, v, n, k, diff_table[u], append_edge)
            _append_directed_distance_clauses(v, u, n, k, diff_table[v], append_edge)
        clauses.extend(edge_clauses)

    if use_symmetry_breaking:
        v_star, u_star = symmetry_anchors(n, graph.edges)
        if v_star is not None:
            clauses.append([threshold(v_star, 0, n)])
        if u_star is not None and n >= 3:
            clauses.append([threshold(u_star, n // 2, n)])

    return clauses, metadata


def decode(model: Sequence[int], metadata: OrderMetadata | dict[str, int]) -> list[int]:
    """Return the first true threshold in each chain, or n-1 for an all-false chain."""
    n = metadata["n"]
    positive = {lit for lit in model if lit > 0}
    var_map = metadata.get("var_map")
    if var_map is None:
        var_map = {(v, t): threshold(v, t, n) for v in range(n) for t in range(n - 1)}
    return [
        next((t for t in range(n - 1) if var_map[v, t] in positive), n - 1)
        for v in range(n)
    ]