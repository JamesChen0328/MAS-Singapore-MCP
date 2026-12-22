"""MCP server exposing public Monetary Authority of Singapore statistics (read-only).

Independent open-source project; not affiliated with or endorsed by MAS.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from mas_mcp import __version__
from mas_mcp.client import MASClient, MASError, MASNoDataError, Record
from mas_mcp.datasets import (
    ATTRIBUTION,
    CURRENCIES,
    DATASETS,
    DATASTORE_URL,
    DOMESTIC_INTEREST_RATES,
    EXCHANGE_RATES,
    SGS_BENCHMARK,
    SGS_SERIES,
    Currency,
    resolve_currency,
    resolve_sgs_series,
)

SGT = timezone(timedelta(hours=8))
MAX_RANGE_DAYS = 366
MAX_ROWS = 400
LOOKBACK_MONTHS = 2  # current month + previous month(s) when looking for "latest"

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)

mcp = FastMCP(
    "mas-singapore-data",
    instructions=(
        "Read-only access to public Monetary Authority of Singapore (MAS) statistics: daily "
        "SGD exchange rates, SORA and domestic interest rates, and SGS benchmark yields "
        "including T-bill yields. Every figure comes with its record date and MAS attribution. "
        "Independent project, not affiliated with MAS."
    ),
)
# Report this package's version (not the SDK's) during MCP initialization.
mcp._mcp_server.version = __version__

_client: MASClient | None = None


def get_client() -> MASClient:
    global _client
    if _client is None:
        timeout = float(os.environ.get("MAS_MCP_TIMEOUT", "20"))
        ttl = float(os.environ.get("MAS_MCP_CACHE_TTL", "600"))
        _client = MASClient(timeout=timeout, cache_ttl=ttl)
    return _client


def set_client(client: MASClient | None) -> None:
    """Override the client (used by tests)."""
    global _client
    _client = client


def today_sgt() -> date:
    return datetime.now(SGT).date()


# --------------------------------------------------------------------------- #
# Validation helpers
# --------------------------------------------------------------------------- #
def parse_iso_date(value: str, name: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except (ValueError, AttributeError) as exc:
        raise ToolError(f"Invalid {name} '{value}'. Use ISO format YYYY-MM-DD, e.g. 2026-12-01.") from exc


def validate_range(start_date: str, end_date: str, first_year: int) -> tuple[date, date]:
    start = parse_iso_date(start_date, "start_date")
    end = parse_iso_date(end_date, "end_date")
    if start > end:
        raise ToolError(f"start_date ({start}) is after end_date ({end}).")
    if (end - start).days > MAX_RANGE_DAYS:
        raise ToolError(
            f"Date range is {(end - start).days} days; the maximum is {MAX_RANGE_DAYS} days per call. "
            "Split the request into smaller ranges."
        )
    if start.year < first_year:
        raise ToolError(f"This MAS dataset starts in {first_year}; start_date {start} is earlier.")
    today = today_sgt()
    if start > today:
        raise ToolError(f"start_date {start} is in the future (today is {today} SGT).")
    return start, min(end, today)


def parse_currencies(currencies: list[str] | str | None) -> list[Currency]:
    if currencies is None:
        return list(CURRENCIES)
    if isinstance(currencies, str):
        currencies = [c for c in currencies.replace(";", ",").split(",")]
    out: list[Currency] = []
    for raw in currencies:
        if not raw or not raw.strip():
            continue
        cur = resolve_currency(raw)
        if cur is None:
            supported = ", ".join(c.code for c in CURRENCIES)
            raise ToolError(f"Unknown currency '{raw}'. Supported: {supported}.")
        if cur not in out:
            out.append(cur)
    if not out:
        raise ToolError("currencies was empty. Omit it for all currencies, or pass codes like ['USD', 'JPY'].")
    return out


def _month_start(d: date) -> date:
    return d.replace(day=1)


def _shift_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, 1)


async def _fetch(dataset, start: date, end: date, table_index: int = 0) -> list[Record]:
    try:
        return await get_client().fetch_table(dataset, start, end, table_index=table_index)
    except MASNoDataError:
        return []
    except MASError as exc:
        raise ToolError(str(exc)) from exc


async def _recent_records(dataset, as_of: date, table_index: int = 0) -> list[Record]:
    """Records from the months leading up to ``as_of`` (widens the window if empty)."""
    months = LOOKBACK_MONTHS
    while True:
        start = _shift_months(_month_start(as_of), -(months - 1))
        start = max(start, date(dataset.first_year, 1, 1))
        records = await _fetch(dataset, start, as_of, table_index)
        records = [r for r in records if r.date <= as_of]
        if records or months >= 6 or start <= date(dataset.first_year, 1, 1):
            return records
        months += 2


def _meta(dataset, **extra: Any) -> dict[str, Any]:
    return {
        "dataset": dataset.name,
        "dataset_key": dataset.key,
        "source_url": dataset.url,
        "attribution": ATTRIBUTION,
        "retrieved_at": datetime.now(SGT).isoformat(timespec="seconds"),
        **extra,
    }


def _fx_entry(rec: Record, cur: Currency) -> dict[str, Any] | None:
    value = rec.values.get(cur.column)
    if not isinstance(value, (int, float)):
        return None
    return {
        "currency": cur.code,
        "currency_name": cur.name,
        "rate": value,
        "quoted_as": cur.quote,
        "sgd_per_unit": round(value / cur.per_units, 8),
    }


def _fx_snapshot(rec: Record, currencies: list[Currency]) -> list[dict[str, Any]]:
    return [e for c in currencies if (e := _fx_entry(rec, c)) is not None]


def _latest_with(records: list[Record], predicate) -> Record | None:
    for rec in sorted(records, key=lambda r: r.date, reverse=True):
        if predicate(rec):
            return rec
    return None


def _has_number(rec: Record, column: str) -> bool:
    return isinstance(rec.values.get(column), (int, float))


# --------------------------------------------------------------------------- #
# Tools
# --------------------------------------------------------------------------- #
@mcp.tool(annotations=READ_ONLY)
async def list_supported_datasets() -> dict[str, Any]:
    """List the MAS datasets, currencies and SGS series this server can read, with source URLs.

    Also probes whether MAS's legacy JSON datastore API is currently serving JSON
    (it sometimes serves a maintenance page); this server reads the MAS statistics
    CSV downloads, which need no API key.
    """
    datastore_up = await get_client().datastore_available()
    return {
        "server": "mas-mcp-demo",
        "version": __version__,
        "datasets": [
            {
                "key": d.key,
                "name": d.name,
                "frequency": d.frequency,
                "description": d.description,
                "source_url": d.url,
                "available_from": d.first_year,
                "notes": list(d.notes),
            }
            for d in DATASETS.values()
        ],
        "currencies": [
            {"code": c.code, "name": c.name, "quoted_as": c.quote} for c in CURRENCIES
        ],
        "sgs_series": [
            {"key": k, "label": v[0], "unit": v[2]} for k, v in SGS_SERIES.items()
        ],
        "tools": [
            "list_supported_datasets",
            "get_latest_exchange_rates",
            "get_exchange_rate_history",
            "get_latest_sora",
            "get_sora_history",
            "get_sgs_benchmark_yields",
        ],
        "legacy_datastore_api": {
            "url": DATASTORE_URL,
            "serving_json_now": datastore_up,
        },
        "attribution": ATTRIBUTION,
    }


AsOf = Annotated[
    str | None,
    Field(description="Optional date YYYY-MM-DD. Returns the latest record on or before this date. Defaults to today (SGT)."),
]
CurrencyList = Annotated[
    list[str] | None,
    Field(description="Optional currency filter: ISO codes or names, e.g. ['USD', 'JPY'] or ['Euro']. Omit for all 21 currencies."),
]


@mcp.tool(annotations=READ_ONLY)
async def get_latest_exchange_rates(
    currencies: CurrencyList = None,
    as_of: AsOf = None,
) -> dict[str, Any]:
    """Get the latest daily MAS Singapore dollar exchange rates, optionally filtered by currency.

    EUR, GBP and USD are quoted as S$ per 1 unit of foreign currency; the other 17
    currencies as S$ per 100 units. Each entry also includes `sgd_per_unit`.
    Daily rates are noon Singapore interbank mid rates on business days.
    """
    selected = parse_currencies(currencies)
    target = parse_iso_date(as_of, "as_of") if as_of else today_sgt()
    if target > today_sgt():
        raise ToolError(f"as_of {target} is in the future (today is {today_sgt()} SGT).")
    records = await _recent_records(EXCHANGE_RATES, target)
    cols = [c.column for c in selected]
    latest = _latest_with(records, lambda r: any(_has_number(r, c) for c in cols))
    if latest is None:
        raise ToolError(
            f"No MAS exchange rates found on or before {target} for the requested currencies."
        )
    rates = _fx_snapshot(latest, selected)
    summary = "; ".join(f"{e['currency']} {e['rate']} ({e['quoted_as']})" for e in rates)
    return {
        "as_of": latest.date.isoformat(),
        "requested_as_of": target.isoformat(),
        "rates": rates,
        "summary": f"MAS exchange rates as of {latest.date.isoformat()}: {summary}",
        **_meta(EXCHANGE_RATES, units_note="Daily figures are values as of noon (Singapore time)."),
    }


@mcp.tool(annotations=READ_ONLY)
async def get_exchange_rate_history(
    start_date: Annotated[str, Field(description="Start date, YYYY-MM-DD (inclusive).")],
    end_date: Annotated[str, Field(description="End date, YYYY-MM-DD (inclusive).")],
    currencies: CurrencyList = None,
) -> dict[str, Any]:
    """Get daily MAS SGD exchange rates over a date range (maximum 366 days).

    Returns one row per business day with the requested currencies, plus the change
    between the first and last observation for each currency.
    """
    selected = parse_currencies(currencies)
    start, end = validate_range(start_date, end_date, EXCHANGE_RATES.first_year)
    records = await _fetch(EXCHANGE_RATES, start, end)
    rows = []
    for rec in sorted(records, key=lambda r: r.date):
        if start <= rec.date <= end:
            entries = _fx_snapshot(rec, selected)
            if entries:
                rows.append({
                    "date": rec.date.isoformat(),
                    "rates": {e["currency"]: e["rate"] for e in entries},
                    "sgd_per_unit": {e["currency"]: e["sgd_per_unit"] for e in entries},
                })
    if not rows:
        raise ToolError(
            f"No MAS exchange rates between {start} and {end} (weekends and Singapore public holidays have no rates)."
        )
    change = {}
    for c in selected:
        first = rows[0]["rates"].get(c.code)
        last = rows[-1]["rates"].get(c.code)
        if first is not None and last is not None:
            change[c.code] = {
                "first": first,
                "last": last,
                "change": round(last - first, 6),
                "pct_change": round((last - first) / first * 100, 4) if first else None,
            }
    truncated = len(rows) > MAX_ROWS
    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "as_of": rows[-1]["date"],
        "observations": len(rows),
        "currencies": [{"code": c.code, "quoted_as": c.quote} for c in selected],
        "rows": rows[:MAX_ROWS],
        "truncated": truncated,
        "change_over_period": change,
        **_meta(EXCHANGE_RATES),
    }


def _sora_entry(detail: Record | None, base: Record | None) -> dict[str, Any]:
    d = detail.values if detail else {}
    b = base.values if base else {}

    def pick(*vals):
        for v in vals:
            if v is not None:
                return v
        return None

    return {
        "sora_percent": pick(d.get("SORA"), b.get("Singapore Overnight Rate Average")),
        "publication_date": d.get("SORA Publication Date"),
        "compounded_sora_1m_percent": d.get("Compound SORA - 1 month"),
        "compounded_sora_3m_percent": d.get("Compound SORA - 3 month"),
        "compounded_sora_6m_percent": d.get("Compound SORA - 6 month"),
        "sora_index": d.get("SORA Index"),
        "aggregate_volume_sgd_millions": d.get("Aggregate Volume of SORA Transactions (S$ MILLIONS)"),
        "standing_facility_deposit_rate_percent": b.get("SF Deposit Rate"),
        "standing_facility_borrowing_rate_percent": b.get("SF Borrowing Rate"),
    }


async def _sora_records(start: date, end: date) -> tuple[dict[date, Record], dict[date, Record]]:
    base = {r.date: r for r in await _fetch(DOMESTIC_INTEREST_RATES, start, end, 0)}
    try:
        detail = {r.date: r for r in await get_client().fetch_table(DOMESTIC_INTEREST_RATES, start, end, table_index=1)}
    except MASNoDataError:
        detail = {}
    except MASError as exc:
        raise ToolError(str(exc)) from exc
    return base, detail


@mcp.tool(annotations=READ_ONLY)
async def get_latest_sora(as_of: AsOf = None) -> dict[str, Any]:
    """Get the latest Singapore Overnight Rate Average (SORA) published by MAS.

    Includes compounded SORA (1-month, 3-month, 6-month), the SORA Index, transaction
    volume, and MAS Standing Facility deposit and borrowing rates. SORA for a given
    value date is published on the next business day, so the latest SORA is usually
    dated the previous business day.
    """
    target = parse_iso_date(as_of, "as_of") if as_of else today_sgt()
    if target > today_sgt():
        raise ToolError(f"as_of {target} is in the future (today is {today_sgt()} SGT).")
    months = LOOKBACK_MONTHS
    while True:
        start = _shift_months(_month_start(target), -(months - 1))
        base, detail = await _sora_records(start, target)
        candidates = [
            d for d, rec in detail.items()
            if d <= target and _has_number(rec, "SORA")
        ] or [
            d for d, rec in base.items()
            if d <= target and _has_number(rec, "Singapore Overnight Rate Average")
        ]
        if candidates or months >= 6:
            break
        months += 2
    if not candidates:
        raise ToolError(f"No SORA values found on or before {target}.")
    latest = max(candidates)
    entry = _sora_entry(detail.get(latest), base.get(latest))
    sf = base.get(max((d for d in base if d <= target), default=latest))
    if entry["standing_facility_deposit_rate_percent"] is None and sf:
        entry["standing_facility_deposit_rate_percent"] = sf.values.get("SF Deposit Rate")
        entry["standing_facility_borrowing_rate_percent"] = sf.values.get("SF Borrowing Rate")
        entry["standing_facility_rates_as_of"] = sf.date.isoformat()
    return {
        "as_of": latest.isoformat(),
        "sora_value_date": latest.isoformat(),
        "requested_as_of": target.isoformat(),
        **entry,
        "unit": "percent per annum",
        "summary": (
            f"SORA for {latest.isoformat()} is {entry['sora_percent']}% p.a."
            + (f" (published {entry['publication_date']})" if entry["publication_date"] else "")
            + f"; 3M compounded SORA {entry['compounded_sora_3m_percent']}% p.a."
        ),
        **_meta(DOMESTIC_INTEREST_RATES),
    }


@mcp.tool(annotations=READ_ONLY)
async def get_sora_history(
    start_date: Annotated[str, Field(description="Start date, YYYY-MM-DD (inclusive).")],
    end_date: Annotated[str, Field(description="End date, YYYY-MM-DD (inclusive).")],
) -> dict[str, Any]:
    """Get daily SORA (and compounded SORA) published by MAS over a date range (maximum 366 days)."""
    start, end = validate_range(start_date, end_date, 2005)
    base, detail = await _sora_records(start, end)
    rows = []
    for d in sorted(set(base) | set(detail)):
        if not (start <= d <= end):
            continue
        entry = _sora_entry(detail.get(d), base.get(d))
        if entry["sora_percent"] is None:
            continue
        rows.append({"sora_value_date": d.isoformat(), **entry})
    if not rows:
        raise ToolError(f"No SORA values between {start} and {end}.")
    vals = [r["sora_percent"] for r in rows]
    return {
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "as_of": rows[-1]["sora_value_date"],
        "observations": len(rows),
        "unit": "percent per annum",
        "rows": rows[:MAX_ROWS],
        "truncated": len(rows) > MAX_ROWS,
        "stats": {
            "min": min(vals),
            "max": max(vals),
            "average": round(sum(vals) / len(vals), 4),
            "first": vals[0],
            "last": vals[-1],
        },
        **_meta(DOMESTIC_INTEREST_RATES),
    }


@mcp.tool(annotations=READ_ONLY)
async def get_sgs_benchmark_yields(
    series: Annotated[
        list[str] | None,
        Field(description="Optional series filter, e.g. ['tbill_6m', 'sgs_2y', '10y', 'sgs_10y_price']. Omit for all benchmark yields."),
    ] = None,
    as_of: AsOf = None,
    start_date: Annotated[
        str | None, Field(description="Optional start date YYYY-MM-DD to return a daily history instead of a single snapshot.")
    ] = None,
    end_date: Annotated[
        str | None, Field(description="Optional end date YYYY-MM-DD (required with start_date).")
    ] = None,
) -> dict[str, Any]:
    """Get MAS benchmark SGS yields: 6-month and 1-year T-bill yields and 2y-50y SGS bond yields.

    Without dates, returns the latest daily snapshot on or before `as_of` (default today).
    With `start_date` and `end_date`, returns the daily history for that range (max 366 days).
    Yields are percent per annum; bond prices are S$ per S$100 principal (clean).
    """
    if series is None:
        keys = [k for k in SGS_SERIES if not k.endswith("_price")]
    else:
        keys = []
        for raw in series:
            k = resolve_sgs_series(raw)
            if k is None:
                raise ToolError(
                    f"Unknown SGS series '{raw}'. Supported: {', '.join(SGS_SERIES)}."
                )
            if k not in keys:
                keys.append(k)
        if not keys:
            raise ToolError("series was empty. Omit it for all benchmark yields.")

    def values_for(rec: Record) -> dict[str, Any]:
        out = {}
        for k in keys:
            v = rec.values.get(SGS_SERIES[k][1])
            if isinstance(v, (int, float)):
                out[k] = v
        return out

    series_info = [{"key": k, "label": SGS_SERIES[k][0], "unit": SGS_SERIES[k][2]} for k in keys]

    if start_date or end_date:
        if not (start_date and end_date):
            raise ToolError("Provide both start_date and end_date for a history query.")
        if as_of:
            raise ToolError("Use either as_of (snapshot) or start_date/end_date (history), not both.")
        start, end = validate_range(start_date, end_date, SGS_BENCHMARK.first_year)
        records = await _fetch(SGS_BENCHMARK, start, end)
        rows = []
        for rec in sorted(records, key=lambda r: r.date):
            if start <= rec.date <= end and (vals := values_for(rec)):
                rows.append({"date": rec.date.isoformat(), "values": vals})
        if not rows:
            raise ToolError(f"No SGS benchmark yields between {start} and {end}.")
        return {
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
            "as_of": rows[-1]["date"],
            "observations": len(rows),
            "series": series_info,
            "rows": rows[:MAX_ROWS],
            "truncated": len(rows) > MAX_ROWS,
            **_meta(SGS_BENCHMARK),
        }

    target = parse_iso_date(as_of, "as_of") if as_of else today_sgt()
    if target > today_sgt():
        raise ToolError(f"as_of {target} is in the future (today is {today_sgt()} SGT).")
    records = await _recent_records(SGS_BENCHMARK, target)
    latest = _latest_with(records, lambda r: bool(values_for(r)))
    if latest is None:
        raise ToolError(f"No SGS benchmark yields found on or before {target}.")
    vals = values_for(latest)
    summary = "; ".join(
        f"{SGS_SERIES[k][0]} {v}{'%' if SGS_SERIES[k][2] == '% p.a.' else ''}" for k, v in vals.items()
    )
    return {
        "as_of": latest.date.isoformat(),
        "requested_as_of": target.isoformat(),
        "series": series_info,
        "values": vals,
        "summary": f"MAS SGS benchmark yields as of {latest.date.isoformat()}: {summary}",
        **_meta(SGS_BENCHMARK),
    }


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
