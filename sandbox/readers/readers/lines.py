"""O núcleo comum a PDF, Excel e CSV: cada leitor entrega linhas com as células por campo, e aqui as regras da
receita decidem o que é lançamento, continuação, total impresso ou linha a ignorar."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable

from .model import ReadError
from .values import to_cents, to_date


@dataclass
class Line:
    source: str              # "p2 l14", "linha 12"
    cells: dict[str, Any]    # campo → valor bruto (texto, número ou data do Excel)
    text: str                # a linha inteira, para as regras de padrão


def process(lines: Iterable[Line], recipe: dict) -> tuple[list[dict], dict[str, int], list[str]]:
    """Aplica a receita: devolve as linhas convertidas, os totais impressos e os avisos."""
    columns: dict = recipe["columns"]
    ignore = [re.compile(p, re.IGNORECASE) for p in recipe.get("ignore", [])]
    skip = [re.compile(p, re.IGNORECASE) for p in recipe.get("skip", [])]
    printed_rules = [(rule, re.compile(rule["line"], re.IGNORECASE)) for rule in recipe.get("printed", [])]
    row_start = recipe.get("row_start")
    start_pattern = re.compile(row_start["pattern"], re.IGNORECASE) if row_start else None
    continuation = recipe.get("continuation")

    raw_rows: list[tuple[str, dict[str, Any]]] = []
    printed: dict[str, int] = {}
    ignored: list[str] = []
    for line in lines:
        text = line.text.strip()
        if not text:
            continue
        if any(pattern.search(text) for pattern in ignore):
            continue
        matched = [rule for rule, pattern in printed_rules if pattern.search(text)]
        if matched:
            # Uma linha pode trazer mais de um total ("Total" com débitos e créditos em colunas).
            for rule in matched:
                printed[rule["name"]] = _printed_value(rule, line)
            continue
        if any(pattern.search(text) for pattern in skip):
            continue
        filled = {name: value for name, value in line.cells.items() if not _empty(value)}
        if start_pattern is None:
            raw_rows.append((line.source, dict(line.cells)))
            continue
        start_value = line.cells.get(row_start["field"])
        if not _empty(start_value) and start_pattern.search(_as_text(start_value)):
            raw_rows.append((line.source, dict(line.cells)))
            continue
        if continuation and raw_rows and set(filled) == {continuation}:
            previous = raw_rows[-1][1]
            joined = " ".join(part for part in (_as_text(previous.get(continuation)), _as_text(filled[continuation])) if part)
            previous[continuation] = joined
            continue
        ignored.append(f"{line.source}: {text[:80]}")

    rows = [_convert(source, cells, columns, recipe) for source, cells in raw_rows]
    warnings = []
    if ignored:
        sample = "; ".join(ignored[:3])
        warnings.append(f"{len(ignored)} linha(s) sem regra foram deixadas de fora: {sample}")
    return rows, printed, warnings


def _printed_value(rule: dict, line: Line) -> int:
    field = rule.get("field")
    if field is not None and not _empty(line.cells.get(field)):
        value = line.cells[field]
    else:
        value = _last_amount(line.text)
    try:
        cents = to_cents(value)
    except ValueError as error:
        raise ReadError(f"{line.source}: total impresso {rule['name']}: {error}") from error
    if rule["name"] in ("total_credits", "total_debits"):
        return abs(cents)
    if rule["name"] == "count":
        return cents // 100
    return cents


_AMOUNT_TOKEN = re.compile(r"-?\(?[\d.,]*\d,\d{2}\)?(?:\s*[DC])?(?!\d)|-?\(?[\d,]*\d\.\d{2}\)?(?:\s*[DC])?(?!\d)")


def _last_amount(text: str) -> str:
    matches = _AMOUNT_TOKEN.findall(text)
    if not matches:
        raise ReadError(f"nenhum valor na linha do total: {text[:80]!r}")
    return matches[-1]


def _convert(source: str, cells: dict[str, Any], columns: dict, recipe: dict) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for name, column in columns.items():
        value = cells.get(name)
        kind = column.get("type", "text")
        if _empty(value):
            if kind in ("date",) and column.get("required", True):
                raise ReadError(f"{source}: {name} vazio")
            row[name] = None
            continue
        try:
            if kind == "date":
                row[name] = to_date(value, recipe.get("default_year"), recipe.get("date_order", "dmy"))
            elif kind == "amount":
                cents = to_cents(value)
                row[name] = -cents if column.get("negate") else cents
            elif kind == "integer":
                row[name] = int(str(value).strip())
            else:
                row[name] = " ".join(_as_text(value).split())
        except ValueError as error:
            raise ReadError(f"{source}: {name}: {error}") from error
    for target, sources in recipe.get("combine", {}).items():
        parts = [row.get(source) for source in sources]
        if all(part is None for part in parts):
            raise ReadError(f"{source}: nenhum valor em {', '.join(sources)}")
        row[target] = sum(part for part in parts if part is not None)
    for name, column in columns.items():
        if column.get("type") == "amount" and column.get("required") and row.get(name) is None:
            raise ReadError(f"{source}: {name} vazio")
    row["_source"] = source
    return row


def _empty(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _as_text(value: Any) -> str:
    return "" if value is None else str(value).strip()
