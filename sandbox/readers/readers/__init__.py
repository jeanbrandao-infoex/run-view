"""Leitores fixos do executor das Rotinas.

Dois usos:
- ler para entender (montagem): ``to_markdown`` converte o arquivo em Markdown para o modelo ver o formato;
- ler para calcular (todo mês): ``read`` devolve as linhas e os totais impressos no arquivo, com valores em
  centavos inteiros, seguindo o "jeito de ler" (a receita) congelado na versão da rotina.

Nada aqui acessa a rede. Os erros são em português porque chegam a quem monta e a quem confere.
"""

from .api import detect_kind, read, select_recipe, signature
from .model import LayoutUnknown, ReadError, ReadResult, RecipeError
from .proofs import Proof, file_proofs

__version__ = "0.1.0"

__all__ = [
    "LayoutUnknown",
    "Proof",
    "ReadError",
    "ReadResult",
    "RecipeError",
    "detect_kind",
    "file_proofs",
    "read",
    "select_recipe",
    "signature",
    "__version__",
]


def to_markdown(path):
    """Converte o arquivo em Markdown (montagem). Carrega o MarkItDown só quando chamado."""
    from .understand import to_markdown as convert

    return convert(path)
