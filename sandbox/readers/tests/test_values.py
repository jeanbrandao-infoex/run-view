from decimal import Decimal
import datetime as dt

import pytest

from readers.values import normalize, to_cents, to_date


@pytest.mark.parametrize(
    ("text", "cents"),
    [
        ("1.234,56", 123456),
        ("1,234.56", 123456),
        ("-189,00", -18900),
        ("189,00-", -18900),
        ("189,00 D", -18900),
        ("1.380.728,79 C", 138072879),
        ("(90,00)", -9000),
        ("R$ 18.450,00", 1845000),
        ("R$ 18.450,00", 1845000),
        ("+1.248,33", 124833),
        ("1.234", 123400),
        ("1234.5", 123450),
        ("0,05", 5),
        ("100", 10000),
    ],
)
def test_text_amounts(text, cents):
    assert to_cents(text) == cents


@pytest.mark.parametrize("text", ["", "abc", "1,234,56", "1.23.45", "1,2345", "D", "12,345.678", "1.234,567"])
def test_invalid_amounts(text):
    with pytest.raises(ValueError):
        to_cents(text)


def test_numbers_from_excel():
    assert to_cents(1500) == 150000
    assert to_cents(18450.0) == 1845000
    assert to_cents(1406517.4700000002) == 140651747  # ruído binário de fórmula
    assert to_cents(Decimal("12.34")) == 1234
    with pytest.raises(ValueError):
        to_cents(12.345)
    with pytest.raises(ValueError):
        to_cents(None)


@pytest.mark.parametrize(
    ("value", "iso"),
    [
        ("31/12/2026", "2026-12-31"),
        ("31/12/26", "2026-12-31"),
        ("31-12-2026", "2026-12-31"),
        ("2026-12-31", "2026-12-31"),
        ("20261231120000[-3:BRT]", "2026-12-31"),
        (dt.datetime(2026, 11, 5, 0, 0), "2026-11-05"),
        (dt.date(2026, 11, 5), "2026-11-05"),
    ],
)
def test_dates(value, iso):
    assert to_date(value) == iso


def test_date_without_year():
    assert to_date("05/11", default_year=2026) == "2026-11-05"
    with pytest.raises(ValueError, match="sem ano"):
        to_date("05/11")


def test_month_first_and_invalid():
    assert to_date("11/05/2026", order="mdy") == "2026-11-05"
    with pytest.raises(ValueError):
        to_date("31/02/2026")


def test_normalize():
    assert normalize("  Histórico   do Lançamento ") == "historico do lancamento"
