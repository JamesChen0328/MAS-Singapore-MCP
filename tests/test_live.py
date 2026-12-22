"""Live smoke tests against the real MAS website. Run with: pytest -m live"""

from datetime import date, timedelta

import pytest

from mas_mcp import server
from mas_mcp.client import MASClient
from test_tools import call

pytestmark = pytest.mark.live


@pytest.fixture(autouse=True)
def real_client():
    server.set_client(MASClient())
    yield
    server.set_client(None)


def recent(iso: str, days: int = 10) -> bool:
    return date.fromisoformat(iso) >= server.today_sgt() - timedelta(days=days)


async def test_live_latest_fx():
    out = await call("get_latest_exchange_rates", {"currencies": ["USD", "JPY"]})
    assert recent(out["as_of"])
    rates = {r["currency"]: r["rate"] for r in out["rates"]}
    assert 0.8 < rates["USD"] < 2.5
    assert 0.1 < rates["JPY"] < 3


async def test_live_fx_history():
    end = server.today_sgt()
    start = end - timedelta(days=30)
    out = await call(
        "get_exchange_rate_history",
        {"start_date": start.isoformat(), "end_date": end.isoformat(), "currencies": ["USD", "MYR"]},
    )
    assert out["observations"] >= 15
    assert all("USD" in r["rates"] for r in out["rows"])


async def test_live_sora():
    out = await call("get_latest_sora")
    assert recent(out["as_of"])
    assert 0 < out["sora_percent"] < 10
    assert out["compounded_sora_3m_percent"] is not None


async def test_live_sgs():
    out = await call("get_sgs_benchmark_yields")
    assert recent(out["as_of"])
    assert 0 < out["values"]["sgs_10y"] < 10
    assert 0 < out["values"]["tbill_6m"] < 10
