import json
import subprocess
import sys

import pytest

from readers import to_markdown

from fixtures import RECIPE_A, csv_statement, ofx, pdf_layout_a, transactions, xlsx_ledger

markitdown = pytest.importorskip("markitdown")


def test_markdown_shows_the_format_of_each_file(tmp_path):
    txs = transactions(count=8)
    assert "Histórico" in to_markdown(xlsx_ledger(tmp_path / "razao.xlsx", txs))
    assert "Saldo anterior" in to_markdown(csv_statement(tmp_path / "extrato.csv", txs))
    assert "SALDO ANTERIOR" in to_markdown(pdf_layout_a(tmp_path / "extrato.pdf", txs))
    assert to_markdown(ofx(tmp_path / "extrato.ofx", txs)).startswith("```ofx")


def run_cli(*args):
    completed = subprocess.run([sys.executable, "-m", "readers", *map(str, args)], capture_output=True, text=True,
                               encoding="utf-8")
    return completed.returncode, json.loads(completed.stdout) if completed.stdout.strip().startswith("{") else completed.stdout


def test_cli_read_returns_rows_printed_totals_and_proofs(tmp_path):
    path = pdf_layout_a(tmp_path / "extrato.pdf", transactions())
    recipe = tmp_path / "receita.json"
    recipe.write_text(json.dumps(RECIPE_A), encoding="utf-8")
    code, output = run_cli("read", path, recipe)
    assert code == 0
    assert len(output["rows"]) == 70
    assert [proof["ok"] for proof in output["proofs"]] == [True]


def test_cli_error_is_json_with_exit_code_2(tmp_path):
    path = csv_statement(tmp_path / "a.csv", transactions(count=3))
    recipe = tmp_path / "receita.json"
    recipe.write_text(json.dumps({"kind": "pdf", "columns": {"d": {"x0": 1, "x1": 2}}}), encoding="utf-8")
    code, output = run_cli("read", path, recipe)
    assert code == 2
    assert "receita é para pdf" in output["error"]
