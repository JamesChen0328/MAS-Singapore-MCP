"""End-to-end check: spawn `python -m mas_mcp` over stdio and call its tools."""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def payload(result):
    if result.isError:
        return {"isError": True, "message": result.content[0].text}
    return result.structuredContent or json.loads(result.content[0].text)


async def main() -> None:
    params = StdioServerParameters(command=sys.executable, args=["-m", "mas_mcp"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            init = await session.initialize()
            print(f"Connected to {init.serverInfo.name} v{init.serverInfo.version}")
            tools = await session.list_tools()
            print("Tools:", ", ".join(sorted(t.name for t in tools.tools)))
            calls = [
                ("get_latest_exchange_rates", {"currencies": ["USD", "EUR", "JPY", "MYR"]}),
                ("get_exchange_rate_history", {"start_date": "2026-12-14", "end_date": "2026-12-21", "currencies": ["USD"]}),
                ("get_latest_sora", {}),
                ("get_sgs_benchmark_yields", {}),
                ("get_latest_exchange_rates", {"currencies": ["XYZ"]}),
            ]
            for name, args in calls:
                res = payload(await session.call_tool(name, args))
                print(f"\n=== {name}({json.dumps(args)})")
                print(json.dumps(res, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
