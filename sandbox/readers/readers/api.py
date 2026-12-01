"""Entrada dos leitores: descobrir o tipo, ler pela receita, calcular a assinatura e escolher a receita."""

from __future__ import annotations

import zipfile
from pathlib import Path

from .model import LayoutUnknown, ReadError, ReadResult
from .ofx_reader import ofx_signature, read_ofx
from .pdf_reader import pdf_signature, read_pdf
from .recipe import validate
from .tabular import csv_signature, read_csv, read_xlsx, xlsx_signature


def detect_kind(path) -> str:
    """O tipo pelo conteúdo, nunca pela extensão: pdf, xlsx, ofx ou csv."""
    file = Path(path)
    if not file.is_file():
        raise ReadError(f"arquivo não encontrado: {file.name}")
    head = file.read_bytes()[:4096]
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(file) as archive:
                if "xl/workbook.xml" in archive.namelist():
                    return "xlsx"
        except zipfile.BadZipFile as error:
            raise ReadError("o arquivo parece um zip corrompido") from error
        raise ReadError("arquivo compactado que não é planilha do Excel (.xlsx)")
    upper = head.decode("latin-1").upper()
    if "OFXHEADER" in upper or "<OFX>" in upper:
        return "ofx"
    if b"\x00" in head:
        raise ReadError("tipo de arquivo não reconhecido (não é PDF, Excel, OFX nem CSV)")
    return "csv"


def signature(path, kind: str | None = None, sheet=None) -> str:
    kind = kind or detect_kind(path)
    if kind == "pdf":
        return pdf_signature(path)
    if kind == "xlsx":
        return xlsx_signature(path, sheet)
    if kind == "ofx":
        return ofx_signature(path)
    return csv_signature(path)


def read(path, recipe: dict, force: bool = False) -> ReadResult:
    """Lê o arquivo pela receita. Com a assinatura na receita, um layout diferente é recusado
    (``LayoutUnknown``), salvo com ``force=True`` (montagem testando uma receita nova)."""
    checked = validate(recipe)
    kind = detect_kind(path)
    if kind != checked["kind"]:
        raise ReadError(f"o arquivo é {kind} e a receita é para {checked['kind']}")
    expected = checked.get("signature")
    if expected and not force:
        # O layout é conferido antes de ler: um layout trocado é "layout novo", não um erro no meio do arquivo.
        found = signature(path, kind, checked.get("sheet") if kind == "xlsx" else None)
        if found != expected:
            raise LayoutUnknown(found, [expected])
    if kind == "pdf":
        return read_pdf(path, checked)
    if kind == "xlsx":
        return read_xlsx(path, checked)
    if kind == "ofx":
        return read_ofx(path, checked)
    return read_csv(path, checked)


def select_recipe(path, recipes: list[dict]) -> dict:
    """A receita da versão que reconhece o layout do arquivo (a versão guarda uma por layout)."""
    kind = detect_kind(path)
    candidates = [recipe for recipe in recipes if recipe.get("kind") == kind]
    found = {}
    for recipe in candidates:
        sheet = recipe.get("sheet") if kind == "xlsx" else None
        key = (kind, sheet)
        if key not in found:
            found[key] = signature(path, kind, sheet)
        if recipe.get("signature") == found[key]:
            return recipe
    any_signature = next(iter(found.values()), None) or signature(path, kind)
    raise LayoutUnknown(any_signature, [recipe.get("signature", "") for recipe in candidates])
