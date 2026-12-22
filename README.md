# MAS Singapore MCP Server

**Live Monetary Authority of Singapore FX rates, SORA, and SGS benchmark yields for Claude & Cursor.**

Ask your AI assistant *"What's the latest SORA?"* or *"How did USD/SGD move this month?"* and get the
official MAS figure back in seconds, with the record date and source link attached. No API key, no
sign-up, no copy-pasting from statistics pages.

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![Protocol: MCP](https://img.shields.io/badge/protocol-MCP-6f42c1.svg)](https://modelcontextprotocol.io)
[![Tests: 56 passing](https://img.shields.io/badge/tests-56%20passing-brightgreen.svg)](#testing)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-yellow.svg)](LICENSE)

> **Disclaimer:** Independent open-source [Model Context Protocol](https://modelcontextprotocol.io) (MCP)
> server using public Monetary Authority of Singapore data; not affiliated with or endorsed by MAS.
> Data is provided for information only. Always check the official MAS website before relying on any figure.

## Why use it

- **No API key or registration.** Reads the CSV downloads published on the MAS statistics pages.
- **6 focused, read-only tools** with typed parameters, input validation and structured JSON output.
- **Every answer is sourced.** Each response includes the record date (`as_of`), the dataset name, the
  MAS source URL and an attribution line.
- **Clear failures.** Timeouts, MAS maintenance pages and bad input return human-readable errors
  instead of stack traces.
- **Tested.** 56 automated tests: unit tests with a mocked MAS site, live smoke tests, and an
  end-to-end stdio MCP test.

## Tools

| Tool | What it returns | Try asking |
|---|---|---|
| `list_supported_datasets` | Datasets with source URLs, the 21 supported currencies, the SGS series keys, and the status of the legacy MAS datastore API | "Which MAS datasets can you access?" |
| `get_latest_exchange_rates` | Latest daily SGD rates for one or more currencies on or before a date, with quote basis and `sgd_per_unit` | "Compare SGD against USD, JPY, MYR and CNY today." |
| `get_exchange_rate_history` | Daily rates over a range (max 366 days), plus the change and % change for each currency | "How did USD/SGD move between 1 Dec and 21 Dec 2026?" |
| `get_latest_sora` | Latest SORA, its publication date, compounded SORA (1M/3M/6M), SORA Index, volume, and Standing Facility rates | "What's the latest SORA, and what is 3-month compounded SORA?" |
| `get_sora_history` | Daily SORA series (max 366 days) with min/max/average | "Show me daily SORA for the first half of December 2026 and its average." |
| `get_sgs_benchmark_yields` | Latest snapshot of 6M/1Y T-bill and 2Y to 50Y SGS yields, or a daily history | "What are the current 6-month T-bill and 10-year SGS yields?" |

**Parameters:** `get_latest_exchange_rates(currencies?, as_of?)` · `get_exchange_rate_history(start_date, end_date, currencies?)` ·
`get_latest_sora(as_of?)` · `get_sora_history(start_date, end_date)` · `get_sgs_benchmark_yields(series?, as_of?, start_date?, end_date?)`.
Dates are `YYYY-MM-DD`.

Currencies can be given as ISO codes (`USD`), names (`US Dollar`) or aliases (`yen`, `RMB`). SGS series
accept keys (`sgs_10y`, `tbill_6m`, `sgs_10y_price`) or short forms (`10y`, `6-month t-bill`).

### Example output (live MAS data, retrieved 21 Dec 2026, 21:22 SGT)

`get_latest_exchange_rates({"currencies": ["USD", "EUR", "JPY", "MYR"]})`

```json
{
  "as_of": "2026-12-21",
  "rates": [
    {"currency": "USD", "currency_name": "US Dollar", "rate": 1.3022, "quoted_as": "SGD per 1 unit", "sgd_per_unit": 1.3022},
    {"currency": "EUR", "currency_name": "Euro", "rate": 1.391, "quoted_as": "SGD per 1 unit", "sgd_per_unit": 1.391},
    {"currency": "JPY", "currency_name": "Japanese Yen", "rate": 0.8051, "quoted_as": "SGD per 100 units", "sgd_per_unit": 0.008051},
    {"currency": "MYR", "currency_name": "Malaysian Ringgit", "rate": 31.08, "quoted_as": "SGD per 100 units", "sgd_per_unit": 0.3108}
  ],
  "summary": "MAS exchange rates as of 2026-12-21: USD 1.3022 (SGD per 1 unit); EUR 1.391 (SGD per 1 unit); JPY 0.8051 (SGD per 100 units); MYR 31.08 (SGD per 100 units)",
  "dataset": "MAS Exchange Rates (Daily)",
  "source_url": "https://eservices.mas.gov.sg/statistics/msb/ExchangeRates.aspx",
  "attribution": "Source: Monetary Authority of Singapore (MAS), https://eservices.mas.gov.sg/statistics. Independent open-source MCP server; not affiliated with or endorsed by MAS."
}
```

`get_latest_sora()`

```json
{
  "as_of": "2026-12-18",
  "sora_value_date": "2026-12-18",
  "sora_percent": 1.661,
  "publication_date": "2026-12-21",
  "compounded_sora_1m_percent": 1.5968,
  "compounded_sora_3m_percent": 1.4934,
  "compounded_sora_6m_percent": 1.3567,
  "sora_index": 1.1284367922,
  "aggregate_volume_sgd_millions": 3520.0,
  "standing_facility_deposit_rate_percent": 1.29,
  "standing_facility_borrowing_rate_percent": 2.29,
  "summary": "SORA for 2026-12-18 is 1.661% p.a. (published 2026-12-21); 3M compounded SORA 1.4934% p.a."
}
```

`get_sgs_benchmark_yields()` returns, as of 2026-12-21: 6M T-bill 2.14%, 1Y T-bill 2.06%, 2Y 2.03%,
5Y 2.00%, 10Y 2.15%, 15Y 2.21%, 20Y 2.21%, 30Y 2.28%, 50Y 2.46%.

## 30-second quickstart

Requires Python 3.10+.

```bash
git clone https://github.com/JamesChen0328/MAS-Singapore-MCP.git
cd MAS-Singapore-MCP
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Check it end-to-end with the bundled MCP client script (prints live MAS results)
python scripts/verify_stdio.py
```

With [uv](https://docs.astral.sh/uv/): `uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"`.

On Windows, create the venv with `py -m venv .venv` and activate it with `.venv\Scripts\Activate.ps1`.

### Claude Desktop

Add this to `claude_desktop_config.json` (macOS:
`~/Library/Application Support/Claude/claude_desktop_config.json`; Windows: `%APPDATA%\Claude\claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "mas-singapore-data": {
      "command": "/absolute/path/to/MAS-Singapore-MCP/.venv/bin/python",
      "args": ["-m", "mas_mcp"]
    }
  }
}
```

Restart Claude Desktop, then ask one of the example questions above.

### Cursor

Add the same block to `~/.cursor/mcp.json` (global) or `.cursor/mcp.json` (project):

```json
{
  "mcpServers": {
    "mas-singapore-data": {
      "command": "/absolute/path/to/MAS-Singapore-MCP/.venv/bin/python",
      "args": ["-m", "mas_mcp"]
    }
  }
}
```

Then enable the server under **Cursor Settings → MCP** and ask in Agent chat.

On Windows the interpreter is `C:\absolute\path\to\MAS-Singapore-MCP\.venv\Scripts\python.exe`
(escape each backslash as `\\`).

### Optional environment variables

| Variable | Default | Meaning |
|---|---|---|
| `MAS_MCP_TIMEOUT` | `20` | HTTP timeout in seconds for each MAS request |
| `MAS_MCP_CACHE_TTL` | `600` | Seconds to cache a downloaded table in memory |

## Architecture

- **Official MAS public statistics CSV feeds.** The server reads three public tables from the MAS
  statistics site: daily exchange rates, daily domestic interest rates (incl. SORA), and daily SGS
  benchmark prices and yields.
- **Zero API key required.** No account, token or secret is needed; the server only makes read-only
  requests to public pages.
- **How it works.** Each MAS page is an ASP.NET form. The server loads the page, posts the requested
  period with the "Download" button, parses the returned CSV, normalises currencies and series, and
  returns structured JSON over MCP stdio.
- **Stack.** Python 3.10+, the official `mcp` SDK (FastMCP, 1.x) and `httpx`, with a 10-minute
  in-memory cache.
- **56 automated tests.** Unit tests against recorded MAS CSV fixtures, live smoke tests, and an
  end-to-end stdio MCP client test.

```
Claude Desktop / Cursor  ──MCP (stdio)──▶  mas_mcp.server (6 tools)
                                              │
                                              ▼
                                          mas_mcp.client  ──HTTPS──▶  eservices.mas.gov.sg
                                          (download, parse, cache)      statistics CSV downloads
```

## Data sources (verified live on 21 Dec 2026)

| Dataset key | MAS table | Page |
|---|---|---|
| `exchange_rates_daily` | Exchange Rates (Daily), 21 currencies | <https://eservices.mas.gov.sg/statistics/msb/ExchangeRates.aspx> |
| `domestic_interest_rates_daily` | Domestic Interest Rates (Daily), incl. SORA | <https://eservices.mas.gov.sg/statistics/dir/DomesticInterestRates.aspx> |
| `sgs_benchmark_yields_daily` | SGS Prices and Yields, Benchmark Issues (Daily) | <https://eservices.mas.gov.sg/statistics/fdanet/BenchmarkPricesAndYields.aspx> |

These tables have no resource IDs because they are page downloads, not datastore resources. The older
MAS JSON datastore API
(`https://eservices.mas.gov.sg/api/action/datastore/search.json?resource_id=...`, e.g. daily exchange rates
`95932927-c8bc-4e7a-b484-68a66a24edfe`) was serving MAS's scheduled-maintenance page when this was built.
`list_supported_datasets` reports whether that API is serving JSON at the moment.

## Testing

```bash
pytest                 # everything: unit + live smoke + stdio end-to-end (56 tests)
pytest -m "not live"   # offline unit tests only (mocked MAS responses)
pytest -m live         # live tests against the real MAS website
python scripts/verify_stdio.py   # prints list_tools and real call_tool results
```

- `tests/test_parser.py`: CSV and form parsing, currency and series resolution
- `tests/test_tools.py`: tool behaviour, validation, caching, and error handling (maintenance page,
  timeouts, HTTP 500, non-CSV responses)
- `tests/test_live.py`: live smoke tests for FX, SORA and SGS
- `tests/test_stdio_e2e.py`: starts `python -m mas_mcp` over stdio with `ClientSession` + `stdio_client`
- `tests/fixtures/`: MAS CSV downloads recorded on 21 Dec 2026

## Project layout

```
MAS-Singapore-MCP/
├── pyproject.toml
├── README.md
├── LICENSE
├── DEMO_SCRIPT.md             # 45-second demo video script
├── scripts/
│   └── verify_stdio.py        # end-to-end MCP stdio check
├── src/mas_mcp/
│   ├── __init__.py
│   ├── __main__.py            # python -m mas_mcp
│   ├── client.py              # MAS download client, CSV/form parsing, errors, cache
│   ├── datasets.py            # dataset catalogue, currencies, SGS series
│   └── server.py              # FastMCP server and the 6 tools
└── tests/
    ├── conftest.py            # fake MAS website (httpx.MockTransport)
    ├── fixtures/*.csv
    ├── test_parser.py
    ├── test_tools.py
    ├── test_live.py
    └── test_stdio_e2e.py
```

## Caveats

- **Unofficial interface.** The statistics CSV download is a public web form, not a documented API. If MAS
  changes the form, the client may need updating. It fails with a clear error rather than returning wrong data.
- **Maintenance windows.** MAS sometimes serves a maintenance page, including for the JSON datastore API
  (observed on 21 Dec 2026). The server detects this and says so.
- **Publication lag.** Daily exchange rates are noon Singapore rates on business days. SORA for a value
  date is published on the next business day, so the "latest" SORA is usually dated the previous business
  day. There are no rows for weekends or Singapore public holidays.
- **Units.** EUR, GBP and USD are quoted as S$ per unit. The other 18 currencies are quoted as S$ per
  100 units. `sgd_per_unit` is always per 1 unit.
- **Rate limits.** MAS publishes no rate limit for these pages. The server caches downloads for 10 minutes
  by default to keep request volume low.
- **Discontinued series.** MAS interbank rates, 3-month commercial bills and the SGS overnight repo rate
  were discontinued on 1 Jan 2014, and the 3-month T-bill in 2013. They are not exposed.

## Licence

MIT. See [LICENSE](LICENSE). MAS data remains subject to the Monetary Authority of Singapore's terms of use.

---

## Need a custom MCP server for your product or internal data?

I build production-ready MCP servers that connect Claude, Cursor and other AI assistants to your APIs,
databases, documents or internal tools, with typed tools, error handling, tests and setup docs included.

**Get in touch:** [your-email / LinkedIn / Contra link] *(placeholder: replace with your contact details before publishing)*
