"""Excel (.xlsx) e CSV: as colunas pelo nome do cabeçalho (ou pela posição), com a linha do cabeçalho achada
sozinha ou dita pela receita."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
from pathlib import Path
from typing import Any

from .lines import Line, process
from .model import ReadError, ReadResult
from .values import normalize, to_cents, to_date

_HEADER_SCAN = 30


def _decode(data: bytes, encoding: str) -> tuple[str, str]:
    if encoding != "auto":
        try:
            return data.decode(encoding), encoding
        except (LookupError, UnicodeDecodeError) as error:
            raise ReadError(f"o arquivo não está em {encoding}: {error}") from error
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="strict"), "cp1252"


def _delimiter(text: str, delimiter: str) -> str:
    if delimiter != "auto":
        return delimiter
    sample = [line for line in text.splitlines()[:40] if line.strip()]
    best, best_score = ";", -1
    for candidate in (";", ",", "\t", "|"):
        counts = [line.count(candidate) for line in sample]
        positive = [count for count in counts if count > 0]
        if not positive:
            continue
        common = max(set(positive), key=positive.count)
        score = positive.count(common) * common
        if score > best_score:
            best, best_score = candidate, score
    return best


def _csv_rows(path, recipe: dict) -> tuple[list[list[Any]], dict]:
    data = Path(path).read_bytes()
    text, encoding = _decode(data, recipe.get("encoding", "auto"))
    delimiter = _delimiter(text, recipe.get("delimiter", "auto"))
    rows = [row for row in csv.reader(io.StringIO(text), delimiter=delimiter)]
    return rows, {"encoding": encoding, "delimiter": delimiter}


def _xlsx_rows(path, recipe: dict) -> tuple[list[list[Any]], dict]:
    from openpyxl import load_workbook

    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as error:  # noqa: BLE001 - o openpyxl levanta vários tipos
        raise ReadError(f"não foi possível abrir a planilha: {error}") from error
    try:
        sheet = recipe.get("sheet")
        if sheet is None:
            worksheet = workbook.worksheets[0]
        elif isinstance(sheet, int):
            if not 1 <= sheet <= len(workbook.worksheets):
                raise ReadError(f"a planilha não tem a aba {sheet}")
            worksheet = workbook.worksheets[sheet - 1]
        else:
            names = {normalize(name): name for name in workbook.sheetnames}
            if normalize(sheet) not in names:
                raise ReadError(f"a planilha não tem a aba {sheet!r} (tem: {', '.join(workbook.sheetnames)})")
            worksheet = workbook[names[normalize(sheet)]]
        rows = [list(row) for row in worksheet.iter_rows(values_only=True)]
        return rows, {"sheet": worksheet.title, "sheets": list(workbook.sheetnames)}
    finally:
        workbook.close()


def _looks_like_value(value: Any) -> bool:
    if isinstance(value, (int, float, dt.date)):
        return True
    text = str(value).strip()
    for parse in (to_cents, to_date):
        try:
            parse(text)
            return True
        except ValueError:
            continue
    return False


def _auto_header(rows: list[list[Any]]) -> int:
    """Primeira linha (base 0) com 2+ células de texto e nenhuma com cara de valor ou data."""
    for index, row in enumerate(rows[:_HEADER_SCAN]):
        filled = [cell for cell in row if cell is not None and str(cell).strip()]
        if len(filled) >= 2 and not any(_looks_like_value(cell) for cell in filled):
            return index
    raise ReadError("não achei a linha do cabeçalho")


def _header_index(rows: list[list[Any]], recipe: dict) -> int:
    header_row = recipe.get("header_row", "auto")
    if header_row == "auto":
        wanted = [normalize(column["header"]) for column in recipe["columns"].values() if column.get("header")]
        for index, row in enumerate(rows[:_HEADER_SCAN]):
            names = {normalize(cell) for cell in row if cell is not None}
            if wanted and all(name in names for name in wanted):
                return index
        return _auto_header(rows)
    if not isinstance(header_row, int) or not 1 <= header_row <= len(rows):
        raise ReadError(f"header_row fora da planilha: {header_row}")
    return header_row - 1


def _lines(rows: list[list[Any]], recipe: dict) -> list[Line]:
    header_at = _header_index(rows, recipe)
    header = [normalize(cell) for cell in rows[header_at]]
    positions: dict[str, int] = {}
    for name, column in recipe["columns"].items():
        if isinstance(column.get("index"), int):
            positions[name] = column["index"] - 1
            continue
        wanted = normalize(column["header"])
        if wanted not in header:
            raise ReadError(f"a coluna {column['header']!r} não está no cabeçalho (linha {header_at + 1})")
        positions[name] = header.index(wanted)
    lines = []
    for number, row in enumerate(rows[header_at + 1 :], start=header_at + 2):
        cells = {name: row[position] if position < len(row) else None for name, position in positions.items()}
        text = " ".join(_text(cell) for cell in row if cell is not None and str(cell).strip())
        lines.append(Line(source=f"linha {number}", cells=cells, text=text))
    return lines


def _text(cell: Any) -> str:
    if isinstance(cell, (dt.date, dt.datetime)):
        return cell.strftime("%d/%m/%Y")
    return str(cell).strip()


def read_csv(path, recipe: dict) -> ReadResult:
    rows, meta = _csv_rows(path, recipe)
    data, printed, warnings = process(_lines(rows, recipe), recipe)
    return ReadResult(kind="csv", rows=data, printed=printed, signature=csv_signature(path), meta=meta,
                      warnings=warnings)


def read_xlsx(path, recipe: dict) -> ReadResult:
    rows, meta = _xlsx_rows(path, recipe)
    data, printed, warnings = process(_lines(rows, recipe), recipe)
    return ReadResult(kind="xlsx", rows=data, printed=printed, signature=xlsx_signature(path, recipe.get("sheet")),
                      meta=meta, warnings=warnings)


def _hash(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def csv_signature(path) -> str:
    rows, meta = _csv_rows(path, {})
    header = rows[_auto_header(rows)]
    return _hash(f"csv|{meta['delimiter']}|" + "|".join(normalize(cell) for cell in header))


def xlsx_signature(path, sheet=None) -> str:
    rows, meta = _xlsx_rows(path, {"sheet": sheet} if sheet is not None else {})
    header = rows[_auto_header(rows)]
    return _hash(f"xlsx|{normalize(meta['sheet'])}|" + "|".join(normalize(cell) for cell in header if cell is not None))
