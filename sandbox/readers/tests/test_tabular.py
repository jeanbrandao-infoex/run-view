import pytest

from readers import LayoutUnknown, ReadError, RecipeError, detect_kind, file_proofs, read, signature

from fixtures import OPENING, RECIPE_CSV, RECIPE_XLSX, closing, csv_statement, transactions, xlsx_ledger


def test_csv_in_windows_1252_with_semicolon(tmp_path):
    txs = transactions()
    path = csv_statement(tmp_path / "extrato.csv", txs)
    result = read(path, RECIPE_CSV)

    assert result.meta == {"encoding": "cp1252", "delimiter": ";"}
    assert [row["amount"] for row in result.rows] == [tx.cents for tx in txs]
    assert result.printed == {"opening_balance": OPENING, "closing_balance": closing(txs)}
    assert all(proof.ok for proof in file_proofs(result))


def test_xlsx_ledger_with_title_rows_total_and_debit_credit_columns(tmp_path):
    txs = transactions()
    path = xlsx_ledger(tmp_path / "razao.xlsx", txs)
    assert detect_kind(path) == "xlsx"
    result = read(path, RECIPE_XLSX)

    assert len(result.rows) == len(txs)
    assert [row["amount"] for row in result.rows] == [tx.cents for tx in txs]
    assert result.rows[0]["entry"] == 18001
    assert result.rows[0]["date"] == txs[0].date.isoformat()
    proofs = {proof.key: proof for proof in file_proofs(result)}
    assert {"total_credits", "total_debits", "balance"} == set(proofs)
    assert all(proof.ok for proof in proofs.values())


def test_missing_column_and_missing_sheet(tmp_path):
    path = xlsx_ledger(tmp_path / "razao.xlsx", transactions())
    recipe = dict(RECIPE_XLSX, columns=dict(RECIPE_XLSX["columns"], extra={"header": "Centro de custo"}))
    with pytest.raises(ReadError, match="Centro de custo"):
        read(path, recipe)
    with pytest.raises(ReadError, match="aba"):
        read(path, dict(RECIPE_XLSX, sheet="Bancos"))


def test_signature_of_tabular_files(tmp_path):
    txs = transactions()
    first = csv_statement(tmp_path / "a.csv", txs)
    second = csv_statement(tmp_path / "b.csv", transactions(seed=3, count=10))
    assert signature(first) == signature(second)
    ledger = xlsx_ledger(tmp_path / "razao.xlsx", txs)
    recipe = dict(RECIPE_XLSX, signature=signature(ledger, sheet="Razão"))
    assert read(ledger, recipe).rows
    with pytest.raises(LayoutUnknown):
        read(ledger, dict(RECIPE_XLSX, signature="f" * 16))


def test_bad_values_point_to_the_line(tmp_path):
    path = tmp_path / "ruim.csv"
    path.write_text("Data;Descrição;Documento;Valor;Saldo\n05/11/2026;TARIFA;1;dezenove;\n", encoding="utf-8")
    with pytest.raises(ReadError, match="linha 2: amount"):
        read(path, RECIPE_CSV)


@pytest.mark.parametrize(
    "recipe",
    [
        {"kind": "doc"},
        {"kind": "csv"},
        {"kind": "csv", "columns": {"date": {"type": "date"}}},
        {"kind": "pdf", "columns": {"date": {"x0": 10, "x1": 5}}},
        {"kind": "csv", "columns": {"date": {"header": "Data", "type": "moeda"}}},
        {"kind": "csv", "columns": {"date": {"header": "Data"}}, "printed": [{"name": "saldo", "line": "x"}]},
        {"kind": "csv", "columns": {"date": {"header": "Data"}}, "ignore": ["("]},
    ],
)
def test_invalid_recipes(tmp_path, recipe):
    path = csv_statement(tmp_path / "a.csv", transactions(count=3))
    with pytest.raises(RecipeError):
        read(path, recipe)
