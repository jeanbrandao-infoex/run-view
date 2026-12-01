"""Arquivos de teste fictícios: extratos em PDF (dois layouts), OFX, CSV e o razão em Excel.

Nenhum dado de cliente: os lançamentos são sorteados com semente fixa, e os totais impressos saem das próprias
linhas, para as provas fecharem (ou falharem de propósito)."""

from __future__ import annotations

import datetime as dt
import random
from dataclasses import dataclass
from pathlib import Path

OPENING = 138_072_879  # R$ 1.380.728,79

_NAMES = [
    "TED RECEBIDA MARMORARIA PEDRA BELA",
    "PIX RECEBIDO GRANITOS SUL LTDA",
    "DEPOSITO EM DINHEIRO",
    "RENDE FACIL",
    "PIX ENVIADO TRANSPORTES RIO DOCE",
    "PAG BOLETO PEDREIRA CAPIXABA",
    "TAR PACOTE SERVICOS",
    "TAR DOC/TED ELETRONICO",
    "CHEQUE COMPENSADO",
    "PAGAMENTO DE SALARIOS FOLHA NOVEMBRO REFERENCIA COMPLEMENTAR DO MES",
]
_DEBITS = ("PIX ENVIADO", "PAG BOLETO", "TAR ", "CHEQUE", "PAGAMENTO")


@dataclass(frozen=True)
class Tx:
    date: dt.date
    description: str
    document: str
    cents: int


def transactions(seed: int = 7, count: int = 70) -> list[Tx]:
    rnd = random.Random(seed)
    result = []
    for index in range(count):
        day = 1 + index * 29 // count
        name = rnd.choice(_NAMES)
        cents = rnd.randint(1_690, 4_500_000)
        if name.startswith(_DEBITS):
            cents = -cents
        result.append(Tx(dt.date(2026, 11, day), name, str(rnd.randint(1000, 999999)), cents))
    return result


def closing(txs: list[Tx], opening: int = OPENING) -> int:
    return opening + sum(tx.cents for tx in txs)


def brl(cents: int) -> str:
    integer, fraction = divmod(abs(cents), 100)
    return f"{integer:,}".replace(",", ".") + f",{fraction:02d}"


def _wrap(text: str, width: int = 34) -> tuple[str, str]:
    if len(text) <= width:
        return text, ""
    cut = text.rfind(" ", 0, width)
    cut = width if cut <= 0 else cut
    return text[:cut].strip(), text[cut:].strip()


def pdf_layout_a(path: Path, txs: list[Tx], opening: int = OPENING, *, closing_override: int | None = None,
                 balance_column: bool = False) -> Path:
    """Extrato com uma coluna de valor e o D/C no fim; histórico longo quebra em duas linhas.

    ``balance_column``: o banco mudou o layout e acrescentou o saldo à direita (o valor anda para a esquerda).
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    x_date, x_desc, x_doc = 36, 100, 340
    x_amount = 480 if balance_column else 560
    page = 1

    def header() -> float:
        top = height - 50
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(36, top, "EXTRATO DE CONTA CORRENTE")
        pdf.setFont("Helvetica", 9)
        pdf.drawString(36, top - 16, "Período: 01/11/2026 a 30/11/2026")
        line = top - 40
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(x_date, line, "Data")
        pdf.drawString(x_desc, line, "Histórico")
        pdf.drawString(x_doc, line, "Documento")
        pdf.drawRightString(x_amount, line, "Valor")
        if balance_column:
            pdf.drawRightString(560, line, "Saldo")
        pdf.setFont("Helvetica", 9)
        return line - 16

    def footer() -> None:
        pdf.drawString(36, 30, f"Página {page}")

    y = header()
    pdf.drawString(x_desc, y, "SALDO ANTERIOR")
    pdf.drawRightString(x_amount, y, f"{brl(opening)} C")
    y -= 14
    balance = opening
    for tx in txs:
        if y < 70:
            footer()
            pdf.showPage()
            page += 1
            y = header()
        first, rest = _wrap(tx.description)
        balance += tx.cents
        pdf.drawString(x_date, y, tx.date.strftime("%d/%m/%Y"))
        pdf.drawString(x_desc, y, first)
        pdf.drawString(x_doc, y, tx.document)
        pdf.drawRightString(x_amount, y, f"{brl(tx.cents)} {'C' if tx.cents > 0 else 'D'}")
        if balance_column:
            pdf.drawRightString(560, y, f"{brl(balance)} C")
        y -= 14
        if rest:
            pdf.drawString(x_desc, y, rest)
            y -= 14
    final = closing(txs, opening) if closing_override is None else closing_override
    pdf.drawString(x_desc, y, "SALDO FINAL")
    pdf.drawRightString(x_amount, y, f"{brl(final)} C")
    footer()
    pdf.save()
    return path


RECIPE_A = {
    "version": 1,
    "kind": "pdf",
    "columns": {
        "date": {"x0": 30, "x1": 95, "type": "date"},
        "description": {"x0": 95, "x1": 335, "type": "text"},
        "document": {"x0": 335, "x1": 450, "type": "text"},
        "amount": {"x0": 450, "x1": 600, "type": "amount", "required": True},
    },
    "row_start": {"field": "date", "pattern": r"^\d{2}/\d{2}/\d{4}$"},
    "continuation": "description",
    "ignore": [r"^EXTRATO", r"^Período", r"^Data ", r"^Página \d+"],
    "printed": [
        {"name": "opening_balance", "line": r"SALDO ANTERIOR", "field": "amount"},
        {"name": "closing_balance", "line": r"SALDO FINAL", "field": "amount"},
    ],
}


def pdf_layout_b(path: Path, txs: list[Tx], opening: int = OPENING) -> Path:
    """Extrato com crédito e débito em colunas, saldo a cada linha, data sem ano e totais no fim."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(path), pagesize=A4)
    _, height = A4
    page = 1

    def header() -> float:
        top = height - 50
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(36, top, "Extrato mensal - novembro de 2026")
        line = top - 30
        pdf.setFont("Helvetica-Bold", 9)
        pdf.drawString(36, line, "Data")
        pdf.drawString(90, line, "Lançamento")
        pdf.drawRightString(400, line, "Crédito")
        pdf.drawRightString(480, line, "Débito")
        pdf.drawRightString(560, line, "Saldo")
        pdf.setFont("Helvetica", 9)
        return line - 16

    y = header()
    pdf.drawString(90, y, "Saldo anterior")
    pdf.drawRightString(560, y, brl(opening))
    y -= 14
    balance = opening
    for tx in txs:
        if y < 90:
            pdf.drawString(36, 30, f"Página {page}")
            pdf.showPage()
            page += 1
            y = header()
        balance += tx.cents
        pdf.drawString(36, y, tx.date.strftime("%d/%m"))
        pdf.drawString(90, y, tx.description[:44])
        pdf.drawRightString(400 if tx.cents > 0 else 480, y, brl(tx.cents))
        pdf.drawRightString(560, y, brl(balance))
        y -= 14
    credits = sum(tx.cents for tx in txs if tx.cents > 0)
    debits = -sum(tx.cents for tx in txs if tx.cents < 0)
    pdf.drawString(90, y, "Total de créditos")
    pdf.drawRightString(400, y, brl(credits))
    y -= 14
    pdf.drawString(90, y, "Total de débitos")
    pdf.drawRightString(480, y, brl(debits))
    y -= 14
    pdf.drawString(90, y, "Saldo final")
    pdf.drawRightString(560, y, brl(balance))
    pdf.drawString(36, 30, f"Página {page}")
    pdf.save()
    return path


RECIPE_B = {
    "version": 1,
    "kind": "pdf",
    "columns": {
        "date": {"x0": 30, "x1": 85, "type": "date"},
        "description": {"x0": 85, "x1": 330, "type": "text"},
        "credit": {"x0": 330, "x1": 410, "type": "amount"},
        "debit": {"x0": 410, "x1": 490, "type": "amount", "negate": True},
        "balance": {"x0": 490, "x1": 600, "type": "amount"},
    },
    "row_start": {"field": "date", "pattern": r"^\d{2}/\d{2}$"},
    "default_year": 2026,
    "combine": {"amount": ["credit", "debit"]},
    "ignore": [r"^Extrato", r"^Data ", r"^Página \d+"],
    "printed": [
        {"name": "opening_balance", "line": r"^Saldo anterior", "field": "balance"},
        {"name": "closing_balance", "line": r"^Saldo final", "field": "balance"},
        {"name": "total_credits", "line": r"^Total de cr", "field": "credit"},
        {"name": "total_debits", "line": r"^Total de d", "field": "debit"},
    ],
}


def ofx(path: Path, txs: list[Tx], opening: int = OPENING, comma: bool = False) -> Path:
    """OFX SGML 1.02, como os bancos brasileiros exportam (tags de valor sem fechar)."""
    def amount(cents: int) -> str:
        text = f"{cents / 100:.2f}"
        return text.replace(".", ",") if comma else text

    items = []
    for index, tx in enumerate(txs, start=1):
        kind = "CREDIT" if tx.cents > 0 else "DEBIT"
        items.append(
            f"<STMTTRN>\n<TRNTYPE>{kind}\n<DTPOSTED>{tx.date:%Y%m%d}120000[-3:BRT]\n<TRNAMT>{amount(tx.cents)}\n"
            f"<FITID>{tx.date:%Y%m%d}{index:04d}\n<CHECKNUM>{tx.document}\n<MEMO>{tx.description}\n</STMTTRN>"
        )
    body = "\n".join(items)
    text = (
        "OFXHEADER:100\nDATA:OFXSGML\nVERSION:102\nSECURITY:NONE\nENCODING:USASCII\nCHARSET:1252\n"
        "COMPRESSION:NONE\nOLDFILEUID:NONE\nNEWFILEUID:NONE\n\n<OFX>\n<SIGNONMSGSRSV1><SONRS><STATUS><CODE>0"
        "<SEVERITY>INFO</STATUS><DTSERVER>20261201120000[-3:BRT]<LANGUAGE>POR</SONRS></SIGNONMSGSRSV1>\n"
        "<BANKMSGSRSV1><STMTTRNRS><TRNUID>1<STATUS><CODE>0<SEVERITY>INFO</STATUS>\n<STMTRS><CURDEF>BRL\n"
        "<BANKACCTFROM><BANKID>001<BRANCHID>1234<ACCTID>12345-6<ACCTTYPE>CHECKING</BANKACCTFROM>\n"
        f"<BANKTRANLIST><DTSTART>20261101<DTEND>20261130\n{body}\n</BANKTRANLIST>\n"
        f"<LEDGERBAL><BALAMT>{amount(closing(txs, opening))}<DTASOF>20261130</LEDGERBAL>\n"
        "</STMTRS></STMTTRNRS></BANKMSGSRSV1>\n</OFX>\n"
    )
    path.write_bytes(text.encode("cp1252"))
    return path


def csv_statement(path: Path, txs: list[Tx], opening: int = OPENING) -> Path:
    """Extrato em CSV como o internet banking exporta: ponto e vírgula, Windows-1252 e o sinal no valor."""
    lines = ["Data;Descrição;Documento;Valor;Saldo", f"01/11/2026;Saldo anterior;;;{brl(opening)}"]
    balance = opening
    for tx in txs:
        balance += tx.cents
        sign = "-" if tx.cents < 0 else ""
        lines.append(f"{tx.date:%d/%m/%Y};{tx.description};{tx.document};{sign}{brl(tx.cents)};{brl(balance)}")
    lines.append(f"30/11/2026;Saldo final;;;{brl(balance)}")
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("cp1252"))
    return path


RECIPE_CSV = {
    "version": 1,
    "kind": "csv",
    "columns": {
        "date": {"header": "Data", "type": "date"},
        "description": {"header": "Descrição", "type": "text"},
        "document": {"header": "Documento", "type": "text"},
        "amount": {"header": "Valor", "type": "amount", "required": True},
        "balance": {"header": "Saldo", "type": "amount"},
    },
    "printed": [
        {"name": "opening_balance", "line": r"Saldo anterior", "field": "balance"},
        {"name": "closing_balance", "line": r"Saldo final", "field": "balance"},
    ],
}


def xlsx_ledger(path: Path, txs: list[Tx], opening: int = OPENING) -> Path:
    """Razão da conta do banco em Excel: título, cabeçalho na linha 3, débito e crédito em colunas e o total."""
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Razão"
    sheet["A1"] = "Razão contábil · conta 1.1.1.02 Bancos conta movimento"
    sheet["A2"] = "Período: novembro de 2026"
    sheet.append(["Data", "Lançamento", "Histórico", "Débito", "Crédito", "Saldo"])
    sheet.append([None, None, "Saldo anterior", None, None, opening / 100])
    balance = opening
    debit_total = credit_total = 0
    for index, tx in enumerate(txs, start=1):
        balance += tx.cents
        debit = tx.cents if tx.cents > 0 else None
        credit = -tx.cents if tx.cents < 0 else None
        debit_total += debit or 0
        credit_total += credit or 0
        sheet.append([
            dt.datetime.combine(tx.date, dt.time()), 18000 + index, tx.description,
            debit / 100 if debit else None, credit / 100 if credit else None, balance / 100,
        ])
    sheet.append([None, None, "Total", debit_total / 100, credit_total / 100, None])
    sheet.append([None, None, "Saldo final", None, None, balance / 100])
    workbook.save(path)
    return path


RECIPE_XLSX = {
    "version": 1,
    "kind": "xlsx",
    "sheet": "Razão",
    "columns": {
        "date": {"header": "Data", "type": "date"},
        "entry": {"header": "Lançamento", "type": "integer"},
        "description": {"header": "Histórico", "type": "text"},
        "debit": {"header": "Débito", "type": "amount"},
        "credit": {"header": "Crédito", "type": "amount", "negate": True},
        "balance": {"header": "Saldo", "type": "amount"},
    },
    "combine": {"amount": ["debit", "credit"]},
    "printed": [
        {"name": "opening_balance", "line": r"Saldo anterior", "field": "balance"},
        {"name": "closing_balance", "line": r"Saldo final", "field": "balance"},
        {"name": "total_credits", "line": r"^Total", "field": "debit"},
        {"name": "total_debits", "line": r"^Total", "field": "credit"},
    ],
}
