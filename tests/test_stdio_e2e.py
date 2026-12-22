"""End-to-end: spawn the server over stdio and talk MCP to it."""

import json
import sys
from datetime import date, timedelta

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

pytestmark = pytest.mark.live


def payload(result):
    assert not result.isError, result.content
    if result.structuredContent:
        return result.structuredContent
    return json.loads(result.content[0].text)


async def test_stdio_end_to_end():
    params = StdioServerParameters(command=sys.executable, args=["-m", "mas_mcp"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            assert init.serverInfo.name == "mas-singapore-data"
            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            assert len(names) == 6 and "get_latest_sora" in names

            fx = payload(await session.call_tool("get_latest_exchange_rates", {"currencies": ["USD"]}))
            assert fx["rates"][0]["currency"] == "USD"
            assert date.fromisoformat(fx["as_of"]) >= date.today() - timedelta(days=10)

            sora = payload(await session.call_tool("get_latest_sora", {}))
            assert sora["sora_percent"] > 0

            sgs = payload(await session.call_tool("get_sgs_benchmark_yields", {"series": ["10y"]}))
            assert sgs["values"]["sgs_10y"] > 0

            bad = await session.call_tool("get_latest_exchange_rates", {"currencies": ["XYZ"]})
            assert bad.isError and "Unknown currency" in bad.content[0].text
