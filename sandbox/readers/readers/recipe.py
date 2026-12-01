"""O "jeito de ler": a receita que a IRIS descobre na montagem e que fica congelada na versão da rotina.

Formato (JSON), comum a PDF, Excel e CSV::

    {
      "version": 1,
      "kind": "pdf" | "xlsx" | "csv" | "ofx",
      "signature": "a1b2...",                 # assinatura do layout (opcional; serve para escolher a receita)
      "columns": {                            # campo → coluna de origem
        "date":        {"x0": 30, "x1": 95, "type": "date"},          # PDF: faixa horizontal em pontos
        "description": {"header": "Histórico", "type": "text"},       # Excel e CSV: pelo cabeçalho
        "amount":      {"header": "Valor", "type": "amount", "negate": false}
      },
      "row_start": {"field": "date", "pattern": "^\\d{2}/\\d{2}"},  # linha que começa um lançamento
      "continuation": "description",          # linha seguinte só com este campo completa o anterior
      "ignore": ["^Página \\d+"],             # linhas que não são dado (cabeçalho, rodapé)
      "printed": [{"name": "closing_balance", "line": "SALDO FINAL", "field": "amount"}],
      "skip": ["^SALDO DO DIA"],              # linhas de saldo que não são lançamento nem total
      "combine": {"amount": ["credit", "debit"]},  # soma campos num só (crédito e débito em colunas)
      "default_year": 2026,                   # para datas sem ano ("31/12")
      "date_order": "dmy",
      "sheet": "Razão", "header_row": 3,      # Excel
      "encoding": "auto", "delimiter": "auto" # CSV
    }

Tipos de campo: ``text``, ``date``, ``amount`` (centavos) e ``integer``.
Nomes dos totais impressos: ``opening_balance``, ``closing_balance``, ``total_credits``, ``total_debits``,
``total`` e ``count``.
"""

from __future__ import annotations

import re
from typing import Any

from .model import RecipeError

KINDS = ("pdf", "xlsx", "csv", "ofx")
FIELD_TYPES = ("text", "date", "amount", "integer")
PRINTED = ("opening_balance", "closing_balance", "total_credits", "total_debits", "total", "count")


def validate(recipe: Any) -> dict:
    """Confere a receita e devolve uma cópia com os padrões preenchidos."""
    if not isinstance(recipe, dict):
        raise RecipeError("a receita precisa ser um objeto")
    if recipe.get("version", 1) != 1:
        raise RecipeError(f"versão de receita desconhecida: {recipe.get('version')}")
    kind = recipe.get("kind")
    if kind not in KINDS:
        raise RecipeError(f"tipo de arquivo desconhecido: {kind!r}")
    out = dict(recipe)
    out.setdefault("version", 1)
    if kind == "ofx":
        description = out.get("description", "memo")
        if description not in ("memo", "name", "memo+name"):
            raise RecipeError("description do OFX: memo, name ou memo+name")
        out["description"] = description
        return out
    columns = out.get("columns")
    if not isinstance(columns, dict) or not columns:
        raise RecipeError("a receita precisa das colunas")
    for name, column in columns.items():
        if not isinstance(column, dict):
            raise RecipeError(f"coluna {name}: precisa ser um objeto")
        if column.get("type", "text") not in FIELD_TYPES:
            raise RecipeError(f"coluna {name}: tipo {column.get('type')!r} desconhecido")
        if kind == "pdf":
            x0, x1 = column.get("x0"), column.get("x1")
            if not isinstance(x0, (int, float)) or not isinstance(x1, (int, float)) or x1 <= x0:
                raise RecipeError(f"coluna {name}: faixa x0 < x1 obrigatória no PDF")
        elif not column.get("header") and not isinstance(column.get("index"), int):
            raise RecipeError(f"coluna {name}: diga o cabeçalho (header) ou a posição (index)")
    row_start = out.get("row_start")
    if row_start is not None:
        if row_start.get("field") not in columns:
            raise RecipeError("row_start.field precisa ser uma das colunas")
        _compile(row_start.get("pattern"), "row_start.pattern")
    if out.get("continuation") is not None and out["continuation"] not in columns:
        raise RecipeError("continuation precisa ser uma das colunas")
    for pattern in out.get("ignore", []) + out.get("skip", []):
        _compile(pattern, "ignore/skip")
    for rule in out.get("printed", []):
        if rule.get("name") not in PRINTED:
            raise RecipeError(f"total impresso desconhecido: {rule.get('name')!r}")
        _compile(rule.get("line"), f"printed {rule.get('name')}")
        if rule.get("field") is not None and rule["field"] not in columns:
            raise RecipeError(f"printed {rule.get('name')}: o campo precisa ser uma das colunas")
    for target, sources in out.get("combine", {}).items():
        if not sources or any(source not in columns for source in sources):
            raise RecipeError(f"combine {target}: as origens precisam ser colunas")
    if out.get("date_order", "dmy") not in ("dmy", "mdy"):
        raise RecipeError("date_order: dmy ou mdy")
    return out


def _compile(pattern: Any, where: str) -> re.Pattern:
    if not isinstance(pattern, str) or not pattern:
        raise RecipeError(f"{where}: padrão vazio")
    try:
        return re.compile(pattern, re.IGNORECASE)
    except re.error as error:
        raise RecipeError(f"{where}: padrão inválido ({error})") from error
