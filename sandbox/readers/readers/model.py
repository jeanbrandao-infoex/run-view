"""Tipos comuns dos leitores."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class ReadError(ValueError):
    """O arquivo não pôde ser lido pela receita (valor inválido, coluna ausente, arquivo corrompido)."""


class RecipeError(ValueError):
    """A receita (o "jeito de ler") é inválida."""


class LayoutUnknown(LookupError):
    """Nenhuma receita da versão reconhece o layout do arquivo."""

    def __init__(self, found: str, known: list[str]):
        self.found = found
        self.known = known
        super().__init__(
            f"layout novo: a assinatura {found} não é nenhuma das conhecidas ({', '.join(known) or 'nenhuma'})"
        )


@dataclass
class ReadResult:
    """Linhas lidas, totais impressos no arquivo e a assinatura do layout.

    ``rows``: cada linha é um dict campo → valor (texto, data ISO ``AAAA-MM-DD`` ou centavos inteiros), com a
    origem em ``_source`` ("p2 l14", "linha 12").
    ``printed``: totais impressos em centavos (``opening_balance``, ``closing_balance``, ``total_credits``,
    ``total_debits``, ``total``) e ``count`` quando o arquivo imprime a quantidade.
    ``meta``: o que não é valor (conta, banco, período).
    """

    kind: str
    rows: list[dict[str, Any]]
    printed: dict[str, int]
    signature: str
    meta: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "rows": self.rows,
            "printed": self.printed,
            "signature": self.signature,
            "meta": self.meta,
            "warnings": self.warnings,
        }
