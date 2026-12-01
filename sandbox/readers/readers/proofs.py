"""Provas que o próprio arquivo permite: a soma das linhas lidas contra os totais impressos."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .model import ReadResult


@dataclass
class Proof:
    key: str
    name: str
    ok: bool
    expected: int   # o que o arquivo imprime (centavos, ou a quantidade em "count")
    found: int      # o que as linhas somam
    detail: str

    def to_json(self) -> dict:
        return asdict(self)


def brl(cents: int) -> str:
    """Centavos em reais no formato brasileiro, com o sinal: −1.234,56."""
    sign = "−" if cents < 0 else ""
    integer, fraction = divmod(abs(cents), 100)
    return f"{sign}{integer:,}".replace(",", ".") + f",{fraction:02d}"


def file_proofs(result: ReadResult, field: str = "amount") -> list[Proof]:
    """As provas possíveis com os totais impressos. Lista vazia quando o arquivo não imprime nenhum total."""
    amounts = [row[field] for row in result.rows if row.get(field) is not None]
    credits = sum(amount for amount in amounts if amount > 0)
    debits = -sum(amount for amount in amounts if amount < 0)
    net = credits - debits
    printed = result.printed
    proofs: list[Proof] = []

    def add(key: str, name: str, expected: int, found: int, money: bool = True) -> None:
        show = brl if money else str
        detail = (f"igual ao impresso ({show(expected)})" if expected == found
                  else f"o arquivo imprime {show(expected)} e as linhas somam {show(found)}")
        proofs.append(Proof(key, name, expected == found, expected, found, detail))

    if "total_credits" in printed:
        add("total_credits", "Soma dos créditos = total impresso", printed["total_credits"], credits)
    if "total_debits" in printed:
        add("total_debits", "Soma dos débitos = total impresso", printed["total_debits"], debits)
    if "total" in printed:
        add("total", "Soma das linhas = total impresso", printed["total"], net)
    if "opening_balance" in printed and "closing_balance" in printed:
        add("balance", "Saldo inicial + movimentos = saldo final", printed["closing_balance"],
            printed["opening_balance"] + net)
    if "count" in printed:
        add("count", "Quantidade de linhas = impressa", printed["count"], len(result.rows), money=False)
    return proofs
