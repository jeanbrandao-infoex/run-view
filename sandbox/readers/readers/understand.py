"""Ler para entender (só na montagem): o arquivo em Markdown para o modelo ver o formato.

MarkItDown com a versão fixada, sem plugins e só com os conversores locais. OFX não é formato do MarkItDown e
volta como o próprio texto."""

from __future__ import annotations

from pathlib import Path

from .api import detect_kind
from .model import ReadError

_LIMIT = 400_000  # caracteres; o resto fica de fora com um aviso no fim


def to_markdown(path) -> str:
    kind = detect_kind(path)
    if kind == "ofx":
        from .ofx_reader import _decode

        text = _decode(Path(path).read_bytes())
        return _cut(f"```ofx\n{text}\n```")
    try:
        from markitdown import MarkItDown
    except ImportError as error:
        raise ReadError("o MarkItDown não está instalado nesta imagem") from error
    converter = MarkItDown(enable_plugins=False)
    try:
        result = converter.convert_local(str(path))
    except Exception as error:  # noqa: BLE001 - cada conversor levanta o seu tipo
        raise ReadError(f"não foi possível converter para Markdown: {error}") from error
    return _cut(result.markdown)


def _cut(text: str) -> str:
    if len(text) <= _LIMIT:
        return text
    return text[:_LIMIT] + f"\n\n[cortado: o arquivo tem {len(text)} caracteres e foram mostrados {_LIMIT}]"
