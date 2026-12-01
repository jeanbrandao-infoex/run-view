"""PDF de texto selecionável (extratos, relatórios do ERP): as palavras com a posição de cada uma, agrupadas em
linhas, e cada palavra na coluna da receita pela posição horizontal. PDF escaneado fica de fora (sem OCR)."""

from __future__ import annotations

import hashlib
import re

from .lines import Line, process
from .model import ReadError, ReadResult
from .values import normalize

_LINE_TOLERANCE = 3.0
_DATE_START = re.compile(r"^\d{1,2}/\d{1,2}(/\d{2,4})?$")


def _open(path):
    import pdfplumber

    try:
        return pdfplumber.open(path)
    except Exception as error:  # noqa: BLE001 - o pdfminer levanta vários tipos
        raise ReadError(f"não foi possível abrir o PDF: {error}") from error


def _page_lines(page) -> list[list[dict]]:
    words = page.extract_words(keep_blank_chars=False, x_tolerance=1.5, y_tolerance=2, use_text_flow=False)
    words.sort(key=lambda word: (word["top"], word["x0"]))
    lines: list[list[dict]] = []
    for word in words:
        if lines and abs(word["top"] - lines[-1][0]["top"]) <= _LINE_TOLERANCE:
            lines[-1].append(word)
        else:
            lines.append([word])
    for line in lines:
        line.sort(key=lambda word: word["x0"])
    return lines


def read_pdf(path, recipe: dict) -> ReadResult:
    columns = recipe["columns"]
    wanted = recipe.get("pages", "all")
    lines: list[Line] = []
    with _open(path) as pdf:
        total_words = 0
        for number, page in enumerate(pdf.pages, start=1):
            if wanted != "all" and number not in wanted:
                continue
            for index, words in enumerate(_page_lines(page), start=1):
                total_words += len(words)
                cells: dict[str, str] = {}
                for word in words:
                    center = (word["x0"] + word["x1"]) / 2
                    for name, column in columns.items():
                        if column["x0"] <= center < column["x1"]:
                            cells[name] = f"{cells[name]} {word['text']}" if name in cells else word["text"]
                            break
                text = " ".join(word["text"] for word in words)
                lines.append(Line(source=f"p{number} l{index}", cells=cells, text=text))
        if total_words == 0:
            raise ReadError("o PDF não tem texto selecionável (pode ser escaneado)")
        pages = len(pdf.pages)
    rows, printed, warnings = process(lines, recipe)
    return ReadResult(kind="pdf", rows=rows, printed=printed, signature=pdf_signature(path), meta={"pages": pages},
                      warnings=warnings)


def pdf_signature(path) -> str:
    """Assinatura do layout: o cabeçalho das colunas da primeira página (palavras e posição aproximada).

    O cabeçalho é a última linha só de palavras (sem número) antes do primeiro lançamento com data.
    """
    with _open(path) as pdf:
        if not pdf.pages:
            raise ReadError("o PDF não tem páginas")
        lines = _page_lines(pdf.pages[0])
    header = None
    for index, words in enumerate(lines):
        if _DATE_START.match(words[0]["text"]):
            for previous in reversed(lines[:index]):
                texts = [word["text"] for word in previous]
                if len(texts) >= 2 and not any(any(char.isdigit() for char in text) for text in texts):
                    header = previous
                    break
            break
    if header is None:
        header = [word for words in lines[:3] for word in words if not any(char.isdigit() for char in word["text"])]
    payload = "pdf|" + ";".join(f"{normalize(word['text'])}@{round(word['x0'] / 10)}" for word in header)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
