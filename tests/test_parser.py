from datetime import date
from pathlib import Path

import pytest

from mas_mcp.client import parse_form, parse_mas_csv
from mas_mcp.datasets import resolve_currency, resolve_sgs_series

FIX = Path(__file__).parent / "fixtures"


def load(name):
    return parse_mas_csv((FIX / name).read_text(encoding="utf-8"))


def test_exchange_rates_parse():
    tables = load("exchange_rates_daily.csv")
    assert len(tables) == 1
    recs = tables[0].records
    assert recs[0].date == date(2026, 12, 1)
    assert recs[-1].date == date(2026, 12, 21)
    assert recs[-1].values["S$ Per Unit of US Dollar"] == 1.3022
    assert recs[-1].values["S$ Per 100 Units of Japanese Yen"] == 0.8051
    assert len(recs[-1].values) == 21


def test_sgs_parse_unlabelled_header():
    tables = load("sgs_benchmark_daily.csv")
    assert len(tables) == 1
    last = tables[0].records[-1]
    assert last.date == date(2026, 12, 21)
    assert last.values["Average Buying Rates of Govt Securities Dealers 10-Year Bond Yield"] == 2.15
    assert last.values["Average Buying Rates of Govt Securities Dealers 7-Year Bond Yield"] is None


def test_domestic_rates_two_tables_and_publication_date():
    tables = load("domestic_interest_rates_daily.csv")
    assert len(tables) == 2
    detail = {r.date: r for r in tables[1].records}
    rec = detail[date(2026, 12, 18)]
    assert rec.values["SORA"] == 1.661
    assert rec.values["SORA Publication Date"] == "2026-12-21"
    assert detail[date(2026, 12, 21)].values["SORA"] is None
    base = {r.date: r for r in tables[0].records}
    assert base[date(2026, 11, 2)].values["SF Deposit Rate"] == 1.02
    assert base[date(2026, 11, 2)].values["Interbank Overnight"] is None  # '-' -> None


def test_footnotes_do_not_create_records():
    text = (FIX / "exchange_rates_daily.csv").read_text(encoding="utf-8")
    recs = parse_mas_csv(text)[0].records
    assert all(r.date.year == 2026 for r in recs)
    assert len(recs) == 15


def test_parse_form_fields():
    from conftest import FORM_HTML

    fields, boxes = parse_form(FORM_HTML)
    assert fields["__VIEWSTATE"] == "abc123"
    assert fields["ctl00$ContentPlaceHolder1$FrequencyDropDownList"] == "M"
    assert fields["ctl00$ContentPlaceHolder1$StartMonthDropDownList"] == "1"
    assert len(boxes) == 2


@pytest.mark.parametrize(
    "raw,code",
    [("usd", "USD"), ("US Dollar", "USD"), ("yen", "JPY"), ("RMB", "CNY"),
     ("S$ Per 100 Units of Thai Baht", "THB"), ("eur", "EUR")],
)
def test_resolve_currency(raw, code):
    assert resolve_currency(raw).code == code


def test_resolve_currency_unknown():
    assert resolve_currency("XYZ") is None


@pytest.mark.parametrize(
    "raw,key",
    [("10y", "sgs_10y"), ("sgs_10y", "sgs_10y"), ("6-month t-bill", "tbill_6m"),
     ("1Y", "tbill_1y"), ("sgs_30y_price", "sgs_30y_price"), ("2-Year Bond Yield", "sgs_2y")],
)
def test_resolve_sgs(raw, key):
    assert resolve_sgs_series(raw) == key
