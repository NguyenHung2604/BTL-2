"""Read simple undirected graphs with vertices numbered from zero."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Graph:
    name: str
    n: int
    edges: tuple[tuple[int, int], ...]

    @property
    def vertices(self) -> range:
        return range(self.n)


def load_graph(path: str | Path) -> Graph:
    """Read name, n and edges, retaining isolated vertices via n."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not {"name", "n", "edges"} <= data.keys():
        raise ValueError("Expected name, n and edges")
    name, n, edges = data["name"], data["n"], data["edges"]
    if not isinstance(name, str) or type(n) is not int or n < 0 or not isinstance(edges, list):
        raise ValueError("Invalid graph name, size or edge list")
    normalized = set()
    for edge in edges:
        if not isinstance(edge, list) or len(edge) != 2:
            raise ValueError(f"Expected two endpoints: {edge!r}")
        if any(type(v) is not int or not 0 <= v < n for v in edge):
            raise ValueError(f"Endpoint outside vertex domain: {edge!r}")
        u, v = edge
        if u == v:
            raise ValueError(f"Self-loop in simple graph: {edge!r}")
        normalized.add((min(u, v), max(u, v)))
    return Graph(name, n, tuple(sorted(normalized)))


def symmetry_anchors(
    n: int, edges: tuple[tuple[int, int], ...] | list[tuple[int, int]]
) -> tuple[int | None, int | None]:
    """Select dihedral symmetry-breaking anchors (v_star, u_star).

    v_star has maximum degree (tie-break: smallest vertex index) and is fixed at
    position 0. If v_star has at least one neighbor, u_star is its highest-degree
    neighbor (tie-break: smallest vertex index) constrained to position <= n // 2.
    """
    if n < 2:
        return None, None
    degrees = [0] * n
    adj: list[list[int]] = [[] for _ in range(n)]
    for u, v in edges:
        degrees[u] += 1
        degrees[v] += 1
        adj[u].append(v)
        adj[v].append(u)
    v_star = max(range(n), key=lambda v: (degrees[v], -v))
    if not adj[v_star]:
        return v_star, None
    u_star = max(adj[v_star], key=lambda u: (degrees[u], -u))
    return v_star, u_star


def canonical_identity_labeling(
    n: int, edges: tuple[tuple[int, int], ...] | list[tuple[int, int]]
) -> list[int]:
    """Rotate/reflect the identity layout to satisfy symmetry breaking with unchanged bandwidth."""
    if n <= 0:
        return []
    v_star, u_star = symmetry_anchors(n, edges)
    if v_star is None:
        return list(range(n))
    labels = [(v - v_star) % n for v in range(n)]
    if u_star is not None and n >= 3 and labels[u_star] > n // 2:
        labels = [(n - pos) % n for pos in labels]
    return labels
