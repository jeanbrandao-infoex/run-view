import pytest

from readers import LayoutUnknown, ReadError, file_proofs, read, select_recipe, signature

from fixtures import OPENING, RECIPE_A, RECIPE_B, closing, pdf_layout_a, pdf_layout_b, transactions


def proofs_by_key(result):
    return {proof.key: proof for proof in file_proofs(result)}


def test_layout_a_reads_every_line_and_the_balance_closes(tmp_path):
    txs = transactions()
    path = pdf_layout_a(tmp_path / "extrato-a.pdf", txs)
    result = read(path, RECIPE_A)

    assert len(result.rows) == len(txs)
    assert result.meta["pages"] >= 2  # quebra de página no meio dos lançamentos
    assert [row["amount"] for row in result.rows] == [tx.cents for tx in txs]
    assert [row["date"] for row in result.rows] == [tx.date.isoformat() for tx in txs]
    assert result.printed == {"opening_balance": OPENING, "closing_balance": closing(txs)}
    assert result.warnings == []
    assert proofs_by_key(result)["balance"].ok


def test_layout_a_joins_the_wrapped_description(tmp_path):
    txs = transactions()
    path = pdf_layout_a(tmp_path / "extrato-a.pdf", txs)
    result = read(path, RECIPE_A)
    long = [index for index, tx in enumerate(txs) if len(tx.description) > 34]
    assert long, "o sorteio precisa ter um histórico que quebra a linha"
    for index in long:
        assert result.rows[index]["description"] == txs[index].description


def test_wrong_printed_balance_fails_the_proof(tmp_path):
    txs = transactions()
    path = pdf_layout_a(tmp_path / "extrato-errado.pdf", txs, closing_override=closing(txs) + 1000)
    proof = proofs_by_key(read(path, RECIPE_A))["balance"]
    assert not proof.ok
    assert "imprime" in proof.detail and "somam" in proof.detail


def test_layout_b_with_credit_and_debit_columns_and_totals(tmp_path):
    txs = transactions(seed=11, count=50)
    path = pdf_layout_b(tmp_path / "extrato-b.pdf", txs)
    result = read(path, RECIPE_B)

    assert [row["amount"] for row in result.rows] == [tx.cents for tx in txs]
    assert result.rows[0]["date"] == "2026-11-01"  # data sem ano: o ano vem da receita
    assert [row["description"] for row in result.rows] == [" ".join(tx.description[:44].split()) for tx in txs]
    proofs = proofs_by_key(result)
    assert {"total_credits", "total_debits", "balance"} <= set(proofs)
    assert all(proof.ok for proof in proofs.values())


def test_signature_tells_the_layouts_apart(tmp_path):
    txs = transactions()
    a1 = pdf_layout_a(tmp_path / "a1.pdf", txs)
    a2 = pdf_layout_a(tmp_path / "a2.pdf", transactions(seed=99, count=30))
    b = pdf_layout_b(tmp_path / "b.pdf", txs)
    changed = pdf_layout_a(tmp_path / "a-novo.pdf", txs, balance_column=True)

    assert signature(a1) == signature(a2)  # mesmo layout, outro mês
    assert len({signature(a1), signature(b), signature(changed)}) == 3


def test_new_layout_is_refused_and_forcing_the_old_recipe_does_not_pass(tmp_path):
    txs = transactions()
    old = pdf_layout_a(tmp_path / "a.pdf", txs)
    recipe = dict(RECIPE_A, signature=signature(old))
    changed = pdf_layout_a(tmp_path / "a-novo.pdf", txs, balance_column=True)

    with pytest.raises(LayoutUnknown):
        read(changed, recipe)
    with pytest.raises(LayoutUnknown):
        select_recipe(changed, [recipe, dict(RECIPE_B, signature="0" * 16)])
    try:
        result = read(changed, recipe, force=True)
    except ReadError:
        return
    assert not all(proof.ok for proof in file_proofs(result))


def test_select_recipe_finds_the_layout_of_each_file(tmp_path):
    txs = transactions()
    a = pdf_layout_a(tmp_path / "a.pdf", txs)
    b = pdf_layout_b(tmp_path / "b.pdf", txs)
    recipes = [dict(RECIPE_A, signature=signature(a)), dict(RECIPE_B, signature=signature(b))]
    assert select_recipe(a, recipes)["columns"] == RECIPE_A["columns"]
    assert select_recipe(b, recipes)["columns"] == RECIPE_B["columns"]


def test_kind_mismatch_and_scanned_pdf(tmp_path):
    from reportlab.pdfgen import canvas

    txs = transactions()
    path = pdf_layout_a(tmp_path / "a.pdf", txs)
    with pytest.raises(ReadError, match="receita é para csv"):
        read(path, {"kind": "csv", "columns": {"date": {"header": "Data", "type": "date"}}})

    blank = tmp_path / "escaneado.pdf"
    pdf = canvas.Canvas(str(blank))
    pdf.rect(50, 50, 200, 200, fill=1)  # só desenho, sem texto
    pdf.save()
    with pytest.raises(ReadError, match="texto selecionável"):
        read(blank, RECIPE_A)
