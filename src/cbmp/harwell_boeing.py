"""Reader for one or more concatenated Harwell--Boeing sparse matrices.

The NIST Matrix Market collection distributes some Harwell--Boeing sets as a
single file containing several complete HB records concatenated together.
Each record is converted to a simple undirected CBMP graph.
"""

from __future__ import annotations

from dataclasses import dataclass
import gzip
import hashlib
import re
from pathlib import Path
from typing import TextIO

from .graph import Graph


@dataclass(frozen=True)
class HBGraph:
    """Simple undirected graph extracted from one HB matrix record."""

    n: int
    edges: tuple[tuple[int, int], ...]
    checksum: str
    matrix_type: str
    title: str = ""

    @property
    def num_edges(self) -> int:
        return len(self.edges)


def _format_width(fmt: str) -> tuple[int, int, str]:
    """Return (repeat, field_width, descriptor) from a basic Fortran format."""
    match = re.search(
        r"\(\s*(?:[+-]?\d+\s*P\s*)?(\d*)\s*([IDEFG])\s*(\d+)(?:\.\d+)?\s*\)",
        fmt.upper(),
    )
    if not match:
        raise ValueError(f"Unsupported Fortran format: {fmt}")
    return int(match.group(1) or 1), int(match.group(3)), match.group(2)


def _read_formatted_values(lines: list[str], fmt: str, expected_count: int) -> list[str]:
    """Read exactly ``expected_count`` fixed-width fields from HB data cards."""
    if expected_count == 0:
        return []
    repeat, width, _ = _format_width(fmt)
    values: list[str] = []
    for line in lines:
        for index in range(repeat):
            field = line[index * width:(index + 1) * width].strip()
            if field:
                values.append(field)
            if len(values) == expected_count:
                return values
    if len(values) != expected_count:
        raise ValueError(
            f"Expected {expected_count} values, found {len(values)} for format {fmt}"
        )
    return values


def _parse_fortran_number(value: str) -> float:
    return float(value.replace("D", "E").replace("d", "e"))


def _parse_card_counts(line: str) -> tuple[int, int, int, int, int]:
    """Parse the five 14-column HB card counts, with whitespace fallback."""
    try:
        values = tuple(int(line[i:i + 14]) for i in range(0, 70, 14))
        if len(values) == 5:
            return values  # type: ignore[return-value]
    except ValueError:
        pass
    fields = line.split()
    if len(fields) < 5:
        raise ValueError("Cannot parse HB card counts")
    try:
        return tuple(map(int, fields[:5]))  # type: ignore[return-value]
    except ValueError as exc:
        raise ValueError("Cannot parse HB card counts") from exc


def _parse_record(lines: list[str], start: int) -> tuple[HBGraph, int]:
    """Parse one HB record at ``start`` and return it plus next record offset."""
    if start + 4 > len(lines):
        raise ValueError(f"Incomplete Harwell-Boeing header at line {start + 1}")

    title = lines[start].strip()
    total_cards, ptr_cards, ind_cards, val_cards, rhs_cards = _parse_card_counts(lines[start + 1])
    header = lines[start + 2].split()
    if len(header) < 5:
        raise ValueError(f"Invalid HB matrix header at line {start + 3}")
    matrix_type = header[0].upper()
    try:
        nrow, ncol, nnzero, _ = map(int, header[1:5])
    except ValueError as exc:
        raise ValueError(f"Invalid HB dimensions at line {start + 3}") from exc

    if nrow != ncol:
        raise ValueError(f"CBMP requires a square matrix; got {nrow} x {ncol}")
    if nrow <= 0:
        raise ValueError("Matrix must contain at least one vertex")
    if len(matrix_type) != 3 or matrix_type[0] not in "RCP" or matrix_type[1] not in "SUA":
        raise ValueError(f"Unsupported or invalid HB matrix type: {matrix_type}")
    if matrix_type[2] == "E":
        raise NotImplementedError("Elemental Harwell-Boeing matrices are not supported")
    if min(total_cards, ptr_cards, ind_cards, val_cards, rhs_cards, nnzero) < 0:
        raise ValueError("HB card counts and nonzero count must be nonnegative")
    if matrix_type[0] == "P" and val_cards != 0:
        raise ValueError("Pattern HB matrices must not contain value cards")

    formats = re.findall(r"\([^)]*\)", lines[start + 3])
    required_formats = 2 if matrix_type[0] == "P" else 3
    if len(formats) < required_formats:
        raise ValueError(f"Cannot parse HB data formats for {matrix_type} matrix")
    ptr_fmt, ind_fmt = formats[:2]
    val_fmt = formats[2] if required_formats == 3 else None

    rhs_header_cards = 1 if rhs_cards > 0 else 0
    data_start = start + 4 + rhs_header_cards
    record_end = data_start + total_cards
    if record_end > len(lines):
        raise ValueError(
            f"HB record at line {start + 1} declares {total_cards} data cards, "
            "but the file ends before the record is complete"
        )
    if total_cards != ptr_cards + ind_cards + val_cards + rhs_cards:
        raise ValueError("HB total card count does not equal its section card counts")

    ptr_lines = lines[data_start:data_start + ptr_cards]
    ind_start = data_start + ptr_cards
    ind_lines = lines[ind_start:ind_start + ind_cards]
    val_start = ind_start + ind_cards
    val_lines = lines[val_start:val_start + val_cards]

    pointers = [int(v) for v in _read_formatted_values(ptr_lines, ptr_fmt, ncol + 1)]
    row_indices = [int(v) for v in _read_formatted_values(ind_lines, ind_fmt, nnzero)]
    if not pointers or pointers[0] != 1 or pointers[-1] != nnzero + 1:
        raise ValueError("Invalid HB column pointers")
    if any(a > b for a, b in zip(pointers, pointers[1:])):
        raise ValueError("HB column pointers must be nondecreasing")
    if any(index < 1 or index > nrow for index in row_indices):
        raise ValueError("HB row index is outside the matrix")

    value_kind = matrix_type[0]
    if value_kind == "P":
        nonzero_flags = [True] * nnzero
    else:
        assert val_fmt is not None
        value_count = nnzero * (2 if value_kind == "C" else 1)
        raw_values = _read_formatted_values(val_lines, val_fmt, value_count)
        if value_kind == "C":
            nonzero_flags = [
                _parse_fortran_number(raw_values[2 * i]) != 0
                or _parse_fortran_number(raw_values[2 * i + 1]) != 0
                for i in range(nnzero)
            ]
        else:
            nonzero_flags = [_parse_fortran_number(value) != 0 for value in raw_values]

    edges: set[tuple[int, int]] = set()
    for column in range(ncol):
        for entry in range(pointers[column] - 1, pointers[column + 1] - 1):
            row = row_indices[entry] - 1
            if nonzero_flags[entry] and row != column:
                edges.add((min(row, column), max(row, column)))

    normalized_edges = tuple(sorted(edges))
    checksum_input = f"n={nrow}\n" + "".join(f"{u},{v}\n" for u, v in normalized_edges)
    checksum = hashlib.sha256(checksum_input.encode("ascii")).hexdigest()
    return HBGraph(nrow, normalized_edges, checksum, matrix_type, title), record_end


def _read_lines(path: Path) -> list[str]:
    opener = gzip.open if path.suffix.lower() == ".gz" else open
    with opener(path, "rt", encoding="ascii") as stream:
        return stream.read().splitlines()


def read_harwell_boeing_many(path: str | Path) -> tuple[HBGraph, ...]:
    """Read every concatenated HB matrix record from a file.

    Blank lines between records are ignored. The function fails on malformed
    trailing content rather than silently dropping a matrix.
    """
    path = Path(path)
    lines = _read_lines(path)
    matrices: list[HBGraph] = []
    offset = 0
    while offset < len(lines):
        while offset < len(lines) and not lines[offset].strip():
            offset += 1
        if offset >= len(lines):
            break
        matrix, next_offset = _parse_record(lines, offset)
        if next_offset <= offset:
            raise ValueError("HB parser did not advance to the next record")
        matrices.append(matrix)
        offset = next_offset
    if not matrices:
        raise ValueError(f"No Harwell-Boeing matrices found in {path}")
    return tuple(matrices)


def read_harwell_boeing(path: str | Path) -> HBGraph:
    """Read exactly one HB matrix; use ``read_harwell_boeing_many`` for sets."""
    matrices = read_harwell_boeing_many(path)
    if len(matrices) != 1:
        raise ValueError(
            f"Expected one Harwell-Boeing matrix in {path}, found {len(matrices)}; "
            "use read_harwell_boeing_many() for a multi-matrix set"
        )
    return matrices[0]


def read_matrix(path: Path) -> Graph:
    """Read Matrix Market input, combine duplicates and build a simple graph."""
    from scipy.io import mmread
    from scipy.sparse import coo_matrix

    opener = gzip.open if path.suffix.lower() == ".gz" else open
    with opener(path, "rb") as stream:
        matrix = coo_matrix(mmread(stream, spmatrix=False))
    n, columns = matrix.shape
    if n != columns:
        raise ValueError("Expected a square matrix")
    matrix.sum_duplicates()
    matrix.eliminate_zeros()
    edges = {
        (int(min(i, j)), int(max(i, j)))
        for i, j in zip(matrix.row, matrix.col)
        if i != j
    }
    name = path.name.removesuffix(".gz").removesuffix(".mtx")
    return Graph(name, n, tuple(sorted(edges)))
