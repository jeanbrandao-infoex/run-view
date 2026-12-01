import pytest

from readers import ReadError, detect_kind, read, signature

from fixtures import closing, ofx, transactions


@pytest.mark.parametrize("comma", [False, True])
def test_ofx_sgml_reads_amounts_dates_and_ledger_balance(tmp_path, comma):
    txs = transactions()
    path = ofx(tmp_path / "extrato.ofx", txs, comma=comma)
    assert detect_kind(path) == "ofx"
    result = read(path, {"kind": "ofx"})

    assert [row["amount"] for row in result.rows] == [tx.cents for tx in txs]
    assert [row["date"] for row in result.rows] == [tx.date.isoformat() for tx in txs]
    assert [row["description"] for row in result.rows] == [tx.description for tx in txs]
    assert result.rows[0]["id"].startswith("20261101")
    assert result.printed == {"closing_balance": closing(txs)}
    assert result.meta["bank"] == "001" and result.meta["account"] == "12345-6"
    assert result.meta["start"] == "2026-11-01" and result.meta["end"] == "2026-11-30"


def test_ofx_signature_is_stable_across_months(tmp_path):
    first = ofx(tmp_path / "a.ofx", transactions())
    second = ofx(tmp_path / "b.ofx", transactions(seed=5, count=12))
    assert signature(first) == signature(second)


def test_ofx_without_transactions_list(tmp_path):
    path = tmp_path / "vazio.ofx"
    path.write_text("OFXHEADER:100\n\n<OFX><SIGNONMSGSRSV1></SIGNONMSGSRSV1></OFX>", encoding="utf-8")
    with pytest.raises(ReadError, match="BANKTRANLIST"):
        read(path, {"kind": "ofx"})
