"""OFX de extrato bancário, SGML (1.x, o comum nos bancos brasileiros) ou XML (2.x).

Leitor próprio e tolerante: banco brasileiro costuma deixar tags sem fechar e usar vírgula no valor. Os campos
são fixos; a receita só escolhe de onde vem a descrição (MEMO, NAME ou os dois)."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from .model import ReadError, ReadResult
from .values import to_cents, to_date

_BLOCK = re.compile(r"<STMTTRN>(.*?)(?=</STMTTRN>|<STMTTRN>|</BANKTRANLIST>|\Z)", re.S | re.I)
_TAG = re.compile(r"<([A-Z0-9.]+)>([^<\r\n]*)", re.I)
_LEDGER = re.compile(r"<LEDGERBAL>(.*?)(?=</LEDGERBAL>|<AVAILBAL>|</STMTRS>|\Z)", re.S | re.I)


def _decode(data: bytes) -> str:
    head = data[:1024].decode("latin-1").upper()
    if "CHARSET:1252" in head or "ENCODING=\"WINDOWS-1252\"" in head:
        return data.decode("cp1252")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def _tags(block: str) -> dict[str, str]:
    return {name.upper(): value.strip() for name, value in _TAG.findall(block) if value.strip()}


def _text(path) -> str:
    text = _decode(Path(path).read_bytes())
    if "<OFX>" not in text.upper():
        raise ReadError("não parece um OFX (falta a tag <OFX>)")
    return text


def read_ofx(path, recipe: dict) -> ReadResult:
    text = _text(path)
    blocks = _BLOCK.findall(text)
    if not blocks and "<BANKTRANLIST>" not in text.upper():
        raise ReadError("o OFX não tem lista de lançamentos (BANKTRANLIST)")
    rows = []
    for number, block in enumerate(blocks, start=1):
        tags = _tags(block)
        source = f"FITID {tags['FITID']}" if tags.get("FITID") else f"lançamento {number}"
        try:
            date = to_date(tags.get("DTPOSTED"))
            amount = to_cents(tags.get("TRNAMT"))
        except ValueError as error:
            raise ReadError(f"{source}: {error}") from error
        memo, name = tags.get("MEMO", ""), tags.get("NAME", "")
        if recipe.get("description") == "name":
            description = name or memo
        elif recipe.get("description") == "memo+name":
            description = " ".join(part for part in (memo, name) if part)
        else:
            description = memo or name
        rows.append({
            "date": date,
            "amount": amount,
            "description": " ".join(description.split()),
            "document": tags.get("CHECKNUM") or tags.get("REFNUM") or "",
            "id": tags.get("FITID", ""),
            "type": tags.get("TRNTYPE", ""),
            "_source": source,
        })
    printed: dict[str, int] = {}
    ledger = _LEDGER.search(text)
    if ledger:
        balance = _tags(ledger.group(1)).get("BALAMT")
        if balance:
            try:
                printed["closing_balance"] = to_cents(balance)
            except ValueError as error:
                raise ReadError(f"saldo do OFX (LEDGERBAL): {error}") from error
    head = _tags(text.split("<BANKTRANLIST>", 1)[0] if "<BANKTRANLIST>" in text else text)
    period = _tags(text.split("<BANKTRANLIST>", 1)[1]) if "<BANKTRANLIST>" in text else {}
    meta = {
        "bank": head.get("BANKID", ""),
        "account": head.get("ACCTID", ""),
        "currency": head.get("CURDEF", ""),
    }
    for key, tag in (("start", "DTSTART"), ("end", "DTEND")):
        if period.get(tag):
            try:
                meta[key] = to_date(period[tag])
            except ValueError:
                pass
    return ReadResult(kind="ofx", rows=rows, printed=printed, signature=ofx_signature(path), meta=meta)


def ofx_signature(path) -> str:
    text = _text(path)
    flavour = "xml" if "<?XML" in text[:400].upper() or "<?OFX" in text[:400].upper() else "sgml"
    names = sorted({name for block in _BLOCK.findall(text) for name in _tags(block)})
    return hashlib.sha256(f"ofx|{flavour}|{'|'.join(names)}".encode("utf-8")).hexdigest()[:16]
