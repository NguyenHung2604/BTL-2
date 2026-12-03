"""Split concatenated NIST Harwell--Boeing set files into CBMP graph instances.

Run from the repository root:
    py -3.14 scripts/build_harwell_boeing_dataset.py

The script writes normalized graph JSON files plus separate benchmark and
edgeless-exclusion manifests. Raw source files are never modified.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = REPO_ROOT / "src"
if str(SRC_ROOT) not in sys.path:
    sys.path.insert(0, str(SRC_ROOT))

from cbmp.harwell_boeing import read_harwell_boeing_many  # noqa: E402
from cbmp.manifest import graph_statistics, normalized_graph_sha256, sha256_file  # noqa: E402

SOURCE_URLS = {
    "bcsstruc1": "https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/bcsstruc1/bcsstruc1.html",
    "dwt": "https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/dwt/dwt.html",
    "pores": "https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/pores/pores.html",
    "sherman": "https://math.nist.gov/MatrixMarket/data/Harwell-Boeing/sherman/sherman.html",
}
FIELDS = [
    "instance", "dataset", "source_url", "raw_path", "raw_record_index",
    "graph_path", "matrix_type", "n", "m", "max_degree", "isolated_vertices",
    "raw_sha256", "graph_sha256", "normalized_graph_sha256",
]
EXCLUDED_FIELDS = FIELDS + ["exclusion_reason"]


def _instance_name(dataset: str, title: str, index: int) -> str:
    upper = title.upper()
    patterns = {
        "bcsstruc1": r"\bBCSST[KM]\d+\b",
        "dwt": r"\bDWT\s+(\d+)\b",
        "pores": r"\bPORES\s+(\d+)\b",
        "sherman": r"\bSHERMAN\d+\b",
    }
    match = re.search(patterns[dataset], upper)
    if not match:
        return f"{dataset}_{index:03d}"
    token = re.sub(r"_+", "_", match.group(0).replace(" ", "_")).lower()
    return token


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def build(raw_dir: Path, output_dir: Path, manifest_path: Path, excluded_path: Path) -> tuple[int, int]:
    graphs_dir = output_dir / "graphs"
    graphs_dir.mkdir(parents=True, exist_ok=True)
    benchmark_rows: list[dict[str, object]] = []
    excluded_rows: list[dict[str, object]] = []
    seen: set[str] = set()

    for dataset in SOURCE_URLS:
        raw_path = raw_dir / f"{dataset}.data.gz"
        if not raw_path.is_file():
            raise FileNotFoundError(f"Missing raw Harwell--Boeing set: {raw_path}")
        raw_hash = sha256_file(raw_path)
        matrices = read_harwell_boeing_many(raw_path)
        for index, matrix in enumerate(matrices, start=1):
            instance = _instance_name(dataset, matrix.title, index)
            if instance in seen:
                raise ValueError(f"Duplicate instance identifier generated: {instance}")
            seen.add(instance)
            graph_path = graphs_dir / f"{instance}.json"
            payload = {
                "name": instance,
                "n": matrix.n,
                "edges": [list(edge) for edge in matrix.edges],
            }
            graph_bytes = (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
            graph_path.write_bytes(graph_bytes)
            stats = graph_statistics(matrix.n, matrix.edges)
            row: dict[str, object] = {
                "instance": instance,
                "dataset": dataset,
                "source_url": SOURCE_URLS[dataset],
                "raw_path": raw_path.relative_to(REPO_ROOT).as_posix(),
                "raw_record_index": index,
                "graph_path": graph_path.relative_to(REPO_ROOT).as_posix(),
                "matrix_type": matrix.matrix_type,
                **stats,
                "raw_sha256": raw_hash,
                "graph_sha256": hashlib.sha256(graph_bytes).hexdigest(),
                "normalized_graph_sha256": normalized_graph_sha256(matrix.n, matrix.edges),
            }
            if matrix.num_edges == 0:
                excluded_rows.append({**row, "exclusion_reason": "edgeless_after_diagonal_removal"})
            else:
                benchmark_rows.append(row)

    _write_csv(manifest_path, FIELDS, benchmark_rows)
    _write_csv(excluded_path, EXCLUDED_FIELDS, excluded_rows)
    return len(benchmark_rows), len(excluded_rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, default=REPO_ROOT / "data" / "raw")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "data" / "benchmarks" / "harwell_boeing_sets")
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "data" / "harwell_boeing_manifest.csv")
    parser.add_argument("--excluded", type=Path, default=REPO_ROOT / "data" / "harwell_boeing_excluded.csv")
    args = parser.parse_args()
    raw_dir = args.raw_dir.resolve()
    output_dir = args.output_dir.resolve()
    manifest = args.manifest.resolve()
    excluded = args.excluded.resolve()
    if not raw_dir.is_relative_to(REPO_ROOT) or not output_dir.is_relative_to(REPO_ROOT):
        parser.error("raw and output directories must be inside the repository")
    if not manifest.is_relative_to(REPO_ROOT) or not excluded.is_relative_to(REPO_ROOT):
        parser.error("manifest paths must be inside the repository")
    included, omitted = build(raw_dir, output_dir, manifest, excluded)
    print(f"Prepared {included} benchmark graph(s); documented {omitted} edgeless matrix/matrices.")
    print(f"Benchmark manifest: {manifest.relative_to(REPO_ROOT)}")
    print(f"Excluded manifest:  {excluded.relative_to(REPO_ROOT)}")
    print(f"Graph files:        {output_dir.relative_to(REPO_ROOT) / 'graphs'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
