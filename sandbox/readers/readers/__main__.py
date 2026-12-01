"""Linha de comando dos leitores, usada pelo job ``convert`` e pela montagem.

    python -m readers markdown ARQUIVO
    python -m readers signature ARQUIVO
    python -m readers read ARQUIVO RECEITA.json [--force]

``read`` imprime JSON com as linhas, os totais impressos, as provas e os avisos. Erro sai com código 2 e
``{"error": "..."}``.
"""

from __future__ import annotations

import json
import sys

from . import file_proofs, read, signature, to_markdown
from .model import LayoutUnknown, ReadError, RecipeError


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] not in ("markdown", "signature", "read"):
        print(__doc__, file=sys.stderr)
        return 64
    command, path = argv[0], argv[1]
    try:
        if command == "markdown":
            sys.stdout.write(to_markdown(path))
            return 0
        if command == "signature":
            print(json.dumps({"signature": signature(path)}))
            return 0
        if len(argv) < 3:
            print(__doc__, file=sys.stderr)
            return 64
        with open(argv[2], encoding="utf-8") as file:
            recipe = json.load(file)
        result = read(path, recipe, force="--force" in argv[3:])
        output = result.to_json()
        output["proofs"] = [proof.to_json() for proof in file_proofs(result)]
        print(json.dumps(output, ensure_ascii=False))
        return 0
    except LayoutUnknown as error:
        print(json.dumps({"error": str(error), "layout": error.found}, ensure_ascii=False))
        return 2
    except (ReadError, RecipeError, OSError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
