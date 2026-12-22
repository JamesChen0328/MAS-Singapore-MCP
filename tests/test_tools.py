"""Unit tests for the MCP tools using a mocked MAS website."""

from __future__ import annotations

import json
from datetime import date

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from conftest import use_mode
from mas_mcp import server


async def call(name, args=None):
    result = await server.mcp.call_tool(name, args or {})
    # FastMCP returns (content, structured) when the tool has structured output.
    if isinstance(result, tuple):
        return result[1]
    return json.loads(result[0].text)


async def test_list_tools_metadata():
    tools = await server.mcp.list_tools()
    names = {t.name for t in tools}
    assert names == {
        "list_supported_datasets",
        "get_latest_exchange_rates",
        "get_exchange_rate_history",
        "get_latest_sora",
        "get_sora_history",
        "get_sgs_benchmark_yields",
    }
    for t in tools:
        assert t.description and len(t.description) > 40
        assert t.annotations and t.annotations.readOnlyHint is True


async def test_list_supported_datasets(fake_mas):
    out = await call("list_supported_datasets")
    assert len(out["datasets"]) == 3
    assert len(out["currencies"]) == 21
    assert out["legacy_datastore_api"]["serving_json_now"] is False
    assert "not affiliated" in out["attribution"]


async def test_latest_exchange_rates_all(fake_mas):
    out = await call("get_latest_exchange_rates")
    assert out["as_of"] == "2026-12-21"
    assert len(out["rates"]) == 21
    assert out["dataset"] == "MAS Exchange Rates (Daily)"
    assert "Monetary Authority of Singapore" in out["attribution"]


async def test_latest_exchange_rates_filter_and_units(fake_mas):
    out = await call("get_latest_exchange_rates", {"currencies": ["usd", "Japanese Yen"]})
    by = {r["currency"]: r for r in out["rates"]}
    assert set(by) == {"USD", "JPY"}
    assert by["USD"]["rate"] == 1.3022 and by["USD"]["quoted_as"] == "SGD per 1 unit"
    assert by["JPY"]["rate"] == 0.8051 and by["JPY"]["sgd_per_unit"] == 0.008051


async def test_latest_exchange_rates_as_of_weekend_rolls_back(fake_mas):
    # 20 Dec 2026 is a Sunday: expect Friday 18 Dec.
    out = await call("get_latest_exchange_rates", {"currencies": ["USD"], "as_of": "2026-12-20"})
    assert out["as_of"] == "2026-12-18"
    assert out["rates"][0]["rate"] == 1.3008


async def test_download_form_requests_daily_and_all_columns(fake_mas):
    await call("get_latest_exchange_rates")
    post = fake_mas.posts[0]
    assert post["ctl00$ContentPlaceHolder1$FrequencyDropDownList"] == ["D"]
    assert post["__VIEWSTATE"] == ["abc123"]
    assert post["ctl00$ContentPlaceHolder1$ColumnsCheckBoxList$0"] == ["on"]
    assert post["ctl00$ContentPlaceHolder1$DownloadButton"] == ["Download"]
    assert post["ctl00$ContentPlaceHolder1$EndMonthDropDownList"] == [str(server.today_sgt().month)]


async def test_results_are_cached(fake_mas):
    await call("get_latest_exchange_rates")
    await call("get_latest_exchange_rates", {"currencies": ["EUR"]})
    assert fake_mas.gets == 1


async def test_exchange_rate_history(fake_mas):
    out = await call(
        "get_exchange_rate_history",
        {"start_date": "2026-12-01", "end_date": "2026-12-21", "currencies": ["USD"]},
    )
    assert out["observations"] == 15
    assert out["rows"][0] == {"date": "2026-12-01", "rates": {"USD": 1.2897}, "sgd_per_unit": {"USD": 1.2897}}
    ch = out["change_over_period"]["USD"]
    assert ch["first"] == 1.2897 and ch["last"] == 1.3022
    assert ch["change"] == pytest.approx(0.0125)


async def test_latest_sora(fake_mas):
    out = await call("get_latest_sora")
    assert out["as_of"] == "2026-12-18"
    assert out["sora_percent"] == 1.661
    assert out["publication_date"] == "2026-12-21"
    assert out["compounded_sora_3m_percent"] == 1.4934
    assert out["standing_facility_deposit_rate_percent"] == 1.29
    assert "domestic_interest_rates_daily" == out["dataset_key"]


async def test_sora_as_of(fake_mas):
    out = await call("get_latest_sora", {"as_of": "2026-12-03"})
    assert out["as_of"] == "2026-12-03"
    assert out["sora_percent"] == 1.4287


async def test_sora_history(fake_mas):
    out = await call("get_sora_history", {"start_date": "2026-12-01", "end_date": "2026-12-21"})
    assert out["observations"] == 14
    assert out["as_of"] == "2026-12-18"
    assert out["stats"]["first"] == 1.3657 and out["stats"]["last"] == 1.661


async def test_sgs_snapshot(fake_mas):
    out = await call("get_sgs_benchmark_yields")
    assert out["as_of"] == "2026-12-21"
    assert out["values"]["sgs_10y"] == 2.15
    assert out["values"]["tbill_6m"] == 2.14
    assert "sgs_10y_price" not in out["values"]


async def test_sgs_history_with_alias(fake_mas):
    out = await call(
        "get_sgs_benchmark_yields",
        {"series": ["10y", "sgs_10y_price"], "start_date": "2026-12-14", "end_date": "2026-12-21"},
    )
    assert out["observations"] == 6
    assert out["rows"][-1]["values"] == {"sgs_10y": 2.15, "sgs_10y_price": 100.87}


# ------------------------------ validation ------------------------------ #
@pytest.mark.parametrize(
    "tool,args,msg",
    [
        ("get_latest_exchange_rates", {"currencies": ["XYZ"]}, "Unknown currency"),
        ("get_latest_exchange_rates", {"currencies": []}, "empty"),
        ("get_latest_exchange_rates", {"as_of": "21/12/2026"}, "YYYY-MM-DD"),
        ("get_latest_exchange_rates", {"as_of": "2099-01-01"}, "future"),
        ("get_exchange_rate_history", {"start_date": "2026-12-10", "end_date": "2026-12-01"}, "after"),
        ("get_exchange_rate_history", {"start_date": "2024-01-01", "end_date": "2026-01-01"}, "maximum"),
        ("get_exchange_rate_history", {"start_date": "bad", "end_date": "2026-01-01"}, "start_date"),
        ("get_exchange_rate_history", {"start_date": "1980-01-01", "end_date": "1980-02-01"}, "starts in 1988"),
        ("get_sgs_benchmark_yields", {"series": ["99y"]}, "Unknown SGS series"),
        ("get_sgs_benchmark_yields", {"start_date": "2026-12-01"}, "both"),
        ("get_sgs_benchmark_yields", {"as_of": "2026-12-01", "start_date": "2026-12-01", "end_date": "2026-12-02"}, "not both"),
        ("get_latest_sora", {"as_of": "yesterday"}, "YYYY-MM-DD"),
    ],
)
async def test_validation_errors(fake_mas, tool, args, msg):
    with pytest.raises(ToolError) as exc:
        await call(tool, args)
    assert msg.lower() in str(exc.value).lower()


async def test_history_outside_fixture_range(fake_mas):
    # The fixture only has December 2026 rows; January returns nothing.
    with pytest.raises(ToolError, match="No MAS exchange rates"):
        await call("get_exchange_rate_history", {"start_date": "2026-01-05", "end_date": "2026-01-09"})


# ------------------------------ failures ------------------------------ #
@pytest.mark.parametrize(
    "mode,msg",
    [
        ("maintenance", "maintenance"),
        ("timeout", "Timed out"),
        ("connect_error", "Network error"),
        ("http_500", "HTTP 500"),
        ("html_instead_of_csv", "instead of CSV"),
        ("no_results", "No MAS exchange rates"),
    ],
)
async def test_api_failures_are_human_readable(mode, msg):
    use_mode(mode)
    try:
        with pytest.raises(ToolError) as exc:
            await call("get_latest_exchange_rates")
        assert msg.lower() in str(exc.value).lower()
    finally:
        server.set_client(None)


def test_today_is_sgt():
    assert isinstance(server.today_sgt(), date)
