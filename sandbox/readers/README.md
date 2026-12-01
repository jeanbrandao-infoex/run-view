# Leitores do executor

Biblioteca fixa que os scripts das Rotinas usam dentro do sandbox. Nada aqui acessa a rede.

- **Ler para calcular:** `readers.read(arquivo, receita)` devolve as linhas (valores em centavos inteiros, datas
  `AAAA-MM-DD`) e os totais impressos no arquivo. `readers.file_proofs(resultado)` confere a soma das linhas
  contra esses totais.
- **Ler para entender (montagem):** `readers.to_markdown(arquivo)` usa o MarkItDown, sem plugins e só com os
  conversores locais.
- **Layout:** `readers.signature(arquivo)` dá a assinatura do layout; `readers.select_recipe(arquivo, receitas)`
  escolhe a receita da versão que reconhece o arquivo. Com a assinatura na receita, um layout diferente é recusado
  (`LayoutUnknown`) antes de ler.

O formato da receita (o "jeito de ler") está no topo de `readers/recipe.py`.

## Linha de comando

```
python -m readers markdown ARQUIVO
python -m readers signature ARQUIVO
python -m readers read ARQUIVO RECEITA.json [--force]
```

## Testes

Os arquivos de teste são fictícios e gerados na hora (`tests/fixtures.py`): dois layouts de extrato em PDF, OFX
SGML, CSV em Windows-1252 e um razão em Excel. Rodam só o código da biblioteca, nunca um script de job.

```
python -m venv .venv
.venv/bin/pip install -e "sandbox/readers[understand]" -r sandbox/readers/requirements-dev.txt
cd sandbox/readers && ../../.venv/bin/python -m pytest -q
```
