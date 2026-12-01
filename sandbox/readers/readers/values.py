"""Conversão de valores e datas como aparecem em extratos, razões e planilhas brasileiras.

Dinheiro vira centavos inteiros (nunca float). Datas viram ``AAAA-MM-DD``.
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation

_SUFFIX = re.compile(r"^(?P<body>.*?)\s*(?P<mark>[DC])$")
_DIGITS = re.compile(r"^\d[\d.,]*$")


def to_cents(value) -> int:
    """Converte um valor em centavos.

    Aceita número do Excel (int, float, Decimal) e texto: ``1.234,56``, ``1,234.56``, ``-189,00``,
    ``189,00 D`` (débito), ``1.380.728,79 C`` (crédito), ``(90,00)``, ``R$ 18.450,00``.
    """
    if value is None or isinstance(value, bool):
        raise ValueError("valor vazio")
    if isinstance(value, int):
        return value * 100
    if isinstance(value, float):
        # Número do Excel: o resultado de fórmula traz ruído binário (1406517.4700000002).
        cents = Decimal(repr(value)) * 100
        rounded = cents.quantize(Decimal(1), rounding=ROUND_HALF_EVEN)
        if abs(cents - rounded) > Decimal("0.0001"):
            raise ValueError(f"valor com mais de duas casas: {value}")
        return int(rounded)
    if isinstance(value, Decimal):
        return _decimal_cents(value)
    return _text_cents(str(value))


def _decimal_cents(value: Decimal) -> int:
    cents = value * 100
    rounded = cents.quantize(Decimal(1), rounding=ROUND_HALF_EVEN)
    if rounded != cents:
        raise ValueError(f"valor com mais de duas casas: {value}")
    return int(rounded)


def _text_cents(text: str) -> int:
    raw = text.strip()
    work = raw.upper().replace(" ", " ").replace("R$", "").replace("BRL", "").strip()
    if not work:
        raise ValueError("valor vazio")
    negative = False
    if work.startswith("(") and work.endswith(")"):
        negative = True
        work = work[1:-1].strip()
    match = _SUFFIX.match(work)
    if match and match.group("body"):
        work = match.group("body").strip()
        negative = negative or match.group("mark") == "D"
    if work.endswith("-"):
        negative = True
        work = work[:-1].strip()
    if work.startswith("-"):
        negative = True
        work = work[1:].strip()
    elif work.startswith("+"):
        work = work[1:].strip()
    work = work.replace(" ", "")
    if not _DIGITS.match(work):
        raise ValueError(f"valor inválido: {raw!r}")
    number = _normalize_number(work, raw)
    try:
        cents = _decimal_cents(Decimal(number))
    except InvalidOperation as error:
        raise ValueError(f"valor inválido: {raw!r}") from error
    return -cents if negative else cents


def _normalize_number(work: str, raw: str) -> str:
    """Decide o separador decimal: o último entre ``.`` e ``,`` seguido de 1 ou 2 dígitos."""
    last_comma, last_dot = work.rfind(","), work.rfind(".")
    if last_comma == -1 and last_dot == -1:
        return work
    decimal_at = max(last_comma, last_dot)
    tail = work[decimal_at + 1 :]
    separator = work[decimal_at]
    other = "." if separator == "," else ","
    if len(tail) in (1, 2) and separator not in work[:decimal_at]:
        integer = work[:decimal_at]
        if not _grouped(integer, other):
            raise ValueError(f"valor inválido: {raw!r}")
        return integer.replace(other, "") + "." + tail
    # Sem parte decimal: os separadores são de milhar, em grupos de três.
    if not _grouped(work, separator) or other in work:
        raise ValueError(f"valor inválido: {raw!r}")
    return work.replace(separator, "")


def _grouped(integer: str, separator: str) -> bool:
    if separator not in integer:
        return integer.isdigit()
    head, *groups = integer.split(separator)
    return head.isdigit() and 1 <= len(head) <= 3 and all(len(group) == 3 and group.isdigit() for group in groups)


_DMY = re.compile(r"^(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2}|\d{4}))?$")
_YMD = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_OFX = re.compile(r"^(\d{4})(\d{2})(\d{2})")


def to_date(value, default_year: int | None = None, order: str = "dmy") -> str:
    """Converte uma data em ``AAAA-MM-DD``.

    Aceita data do Excel, ``31/12/2026``, ``31/12/26``, ``31-12-2026``, ``31/12`` (com ``default_year``),
    ``2026-12-31`` e a data do OFX (``20261231120000[-3:BRT]``). ``order="mdy"`` lê mês antes do dia.
    """
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if value is None:
        raise ValueError("data vazia")
    text = str(value).strip()
    match = _YMD.match(text)
    if match:
        return _make(int(match.group(1)), int(match.group(2)), int(match.group(3)), text)
    match = _DMY.match(text)
    if match:
        first, second, year = int(match.group(1)), int(match.group(2)), match.group(3)
        day, month = (second, first) if order == "mdy" else (first, second)
        if year is None:
            if default_year is None:
                raise ValueError(f"data sem ano e a receita não diz o ano: {text!r}")
            full_year = default_year
        else:
            full_year = int(year) + (2000 if len(year) == 2 else 0)
        return _make(full_year, month, day, text)
    match = _OFX.match(text)
    if match:
        return _make(int(match.group(1)), int(match.group(2)), int(match.group(3)), text)
    raise ValueError(f"data inválida: {text!r}")


def _make(year: int, month: int, day: int, text: str) -> str:
    try:
        return dt.date(year, month, day).isoformat()
    except ValueError as error:
        raise ValueError(f"data inválida: {text!r}") from error


def normalize(text) -> str:
    """Texto para comparar cabeçalhos: sem acento, minúsculo, espaços simples."""
    plain = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(plain.lower().split())
