"""Async client for the public MAS statistics CSV downloads.

How a download works (verified live on 21 Dec 2026):

1. GET the statistics page to receive the ASP.NET hidden form state
   (``__VIEWSTATE``, ``__EVENTVALIDATION`` ...) and a session cookie.
2. POST the same page with the period, frequency, every series checkbox ticked
   and the page's "Download" button. MAS replies with ``text/csv``.

The older JSON datastore API (``/api/action/datastore/search.json``) is kept as a
fallback: when it is up it returns JSON, and when MAS is running maintenance it
returns an HTML maintenance page, which this client detects and reports.
"""

from __future__ import annotations

import asyncio
import csv
import html
import io
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime
from html.parser import HTMLParser
from typing import Any

import httpx

from mas_mcp.datasets import DATASTORE_URL, Dataset

USER_AGENT = "mas-mcp-demo/0.1 (+https://github.com; independent open-source MCP server)"
DEFAULT_TIMEOUT = 20.0
DEFAULT_CACHE_TTL = 600.0  # seconds

_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}


class MASError(Exception):
    """Base class for errors raised while talking to MAS."""


class MASUnavailableError(MASError):
    """MAS is in maintenance, timed out, or returned an unexpected response."""


class MASNoDataError(MASError):
    """The request succeeded but MAS returned no rows for the period."""


@dataclass
class Record:
    date: date
    values: dict[str, float | str | None]


@dataclass
class Table:
    header: list[str]
    records: list[Record] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# HTML form parsing
# --------------------------------------------------------------------------- #
class _FormParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.fields: dict[str, str] = {}
        self.checkboxes: list[str] = []
        self._select: str | None = None
        self._select_first: str | None = None
        self._select_chosen: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        if tag == "input":
            name = a.get("name")
            if not name:
                return
            kind = a.get("type", "text").lower()
            if kind == "hidden":
                self.fields[name] = a.get("value", "")
            elif kind == "checkbox":
                self.checkboxes.append(name)
        elif tag == "select":
            name = a.get("name")
            # Skip navigation dropdowns that are not part of the form post.
            self._select = name if name and name.startswith("ctl00") else None
            self._select_first = None
            self._select_chosen = None
        elif tag == "option" and self._select:
            value = a.get("value", "")
            if self._select_first is None:
                self._select_first = value
            if "selected" in a:
                self._select_chosen = value

    def handle_endtag(self, tag: str) -> None:
        if tag == "select" and self._select:
            chosen = self._select_chosen if self._select_chosen is not None else self._select_first
            if chosen is not None:
                self.fields[self._select] = chosen
            self._select = None


def parse_form(page_html: str) -> tuple[dict[str, str], list[str]]:
    p = _FormParser()
    p.feed(page_html)
    return p.fields, p.checkboxes


# --------------------------------------------------------------------------- #
# CSV parsing
# --------------------------------------------------------------------------- #
def _to_number(raw: str) -> float | str | None:
    s = raw.strip()
    if s in ("", "-", "na", "n.a.", "NA"):
        return None
    try:
        return float(s.replace(",", ""))
    except ValueError:
        return s


def _parse_publication_date(raw: str) -> str | None:
    s = raw.strip()
    if not s or s == "-":
        return None
    for fmt in ("%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return s


def parse_mas_csv(text: str) -> list[Table]:
    """Parse a MAS statistics CSV into one or more tables.

    Data rows start with three date columns (year, month abbreviation, day) where
    the year and month are only written on change. Some downloads (domestic
    interest rates) contain two tables stacked vertically.
    """
    tables: list[Table] = []
    current: Table | None = None
    year: int | None = None
    month: int | None = None
    for row in csv.reader(io.StringIO(text.lstrip("\ufeff"))):
        if not row or all(not c.strip() for c in row):
            continue
        first = row[0].strip()
        if len(row) >= 4 and not first[:1].isdigit() and not first.startswith(('"', "*")):
            # Header row: the first three cells are the (possibly unlabelled) date
            # columns, e.g. "End of Period,,,S$ Per Unit of Euro" or ",,,Average ...".
            if _looks_like_header(row):
                current = Table(header=[c.strip() for c in row])
                tables.append(current)
                year = month = None
                continue
        if current is None:
            continue
        if re.fullmatch(r"\d{4}", first):
            year = int(first)
        if len(row) > 1 and row[1].strip():
            month = _MONTHS.get(row[1].strip()[:3].lower())
        if len(row) < 3 or not row[2].strip().isdigit() or year is None or month is None:
            # Footnotes or unexpected lines end the current table.
            if first.startswith(('"', "*")) or (first and not first[0].isdigit()):
                current = None
            continue
        try:
            d = date(year, month, int(row[2].strip()))
        except ValueError:
            continue
        values: dict[str, float | str | None] = {}
        for idx, col in enumerate(current.header[3:], start=3):
            if not col:
                continue
            raw = row[idx] if idx < len(row) else ""
            if "publication date" in col.lower():
                values[col] = _parse_publication_date(raw)
            else:
                values[col] = _to_number(raw)
        current.records.append(Record(d, values))
    return tables


def _looks_like_header(row: list[str]) -> bool:
    label = row[0].strip().lower()
    labelled = "period" in label or "date" in label
    unlabelled = not label and sum(1 for c in row[3:] if c.strip()) >= 2
    return (labelled or unlabelled) and all(not c.strip() for c in row[1:3])


def _is_maintenance(text: str) -> bool:
    low = text[:20000].lower()
    return "maintenance.mas.gov.sg" in low or "scheduled maintenance" in low or "<title>maintenance" in low


def _looks_like_html(resp: httpx.Response) -> bool:
    ctype = resp.headers.get("content-type", "").lower()
    return "html" in ctype or resp.text.lstrip("\ufeff\r\n ")[:15].lower().startswith(("<!doctype", "<html"))


def _visible_text(page_html: str) -> str:
    s = re.sub(r"<(script|style|svg).*?</\1>", " ", page_html, flags=re.S | re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " | ", s))
    return re.sub(r"(\s*\|\s*)+", " | ", s)


# --------------------------------------------------------------------------- #
# Client
# --------------------------------------------------------------------------- #
class MASClient:
    """Fetches and caches MAS statistics tables."""

    def __init__(
        self,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        cache_ttl: float = DEFAULT_CACHE_TTL,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.timeout = timeout
        self.cache_ttl = cache_ttl
        self._transport = transport
        self._cache: dict[tuple[Any, ...], tuple[float, list[Table]]] = {}
        self._locks: dict[tuple[Any, ...], asyncio.Lock] = {}

    def _new_http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
            transport=self._transport,
        )

    async def fetch_table(
        self,
        dataset: Dataset,
        start: date,
        end: date,
        *,
        table_index: int = 0,
    ) -> list[Record]:
        """Return records of ``dataset`` covering the months from ``start`` to ``end``."""
        tables = await self._fetch_tables(dataset, start, end)
        if table_index >= len(tables):
            raise MASUnavailableError(
                f"MAS returned an unexpected CSV layout for {dataset.name} "
                f"(expected table #{table_index + 1}, found {len(tables)})."
            )
        return tables[table_index].records

    async def _fetch_tables(self, dataset: Dataset, start: date, end: date) -> list[Table]:
        key = (dataset.key, start.year, start.month, end.year, end.month)
        now = time.monotonic()
        hit = self._cache.get(key)
        if hit and now - hit[0] < self.cache_ttl:
            return hit[1]
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            hit = self._cache.get(key)
            if hit and time.monotonic() - hit[0] < self.cache_ttl:
                return hit[1]
            tables = await self._download(dataset, start, end)
            self._cache[key] = (time.monotonic(), tables)
            return tables

    async def _download(self, dataset: Dataset, start: date, end: date) -> list[Table]:
        try:
            async with self._new_http() as http:
                page = await http.get(dataset.url)
                self._check_page(page, dataset)
                fields, checkboxes = parse_form(page.text)
                if "__VIEWSTATE" not in fields:
                    raise MASUnavailableError(
                        f"Could not read the MAS download form for {dataset.name}; "
                        "the page layout may have changed."
                    )
                form = dict(fields)
                prefix = "ctl00$ContentPlaceHolder1$"
                form[prefix + "StartYearDropDownList"] = str(start.year)
                form[prefix + "StartMonthDropDownList"] = str(start.month)
                form[prefix + "EndYearDropDownList"] = str(end.year)
                form[prefix + "EndMonthDropDownList"] = str(end.month)
                if dataset.frequency_value:
                    form[prefix + "FrequencyDropDownList"] = dataset.frequency_value
                for name in checkboxes:
                    form[name] = "on"
                form[dataset.download_button] = "Download"
                resp = await http.post(dataset.url, data=form)
        except httpx.TimeoutException as exc:
            raise MASUnavailableError(
                f"Timed out after {self.timeout:g}s while contacting MAS for {dataset.name}. "
                "Please try again shortly."
            ) from exc
        except httpx.HTTPError as exc:
            raise MASUnavailableError(
                f"Network error while contacting MAS for {dataset.name}: {exc.__class__.__name__}."
            ) from exc

        if resp.status_code >= 400:
            raise MASUnavailableError(
                f"MAS returned HTTP {resp.status_code} for {dataset.name}."
            )
        if _looks_like_html(resp):
            if _is_maintenance(resp.text):
                raise MASUnavailableError(
                    f"The MAS website is undergoing maintenance, so {dataset.name} is "
                    "temporarily unavailable. Please try again later."
                )
            text = _visible_text(resp.text)
            for msg in ("No Results Found", "invalid period", "Please select"):
                if msg.lower() in text.lower():
                    raise MASNoDataError(
                        f"MAS returned no data for {dataset.name} for "
                        f"{start:%b %Y} to {end:%b %Y} ({msg})."
                    )
            raise MASUnavailableError(
                f"MAS returned a web page instead of CSV for {dataset.name}; "
                "the download may be temporarily unavailable."
            )
        tables = parse_mas_csv(resp.text)
        if not tables:
            raise MASUnavailableError(
                f"Could not parse the CSV MAS returned for {dataset.name}."
            )
        return tables

    @staticmethod
    def _check_page(page: httpx.Response, dataset: Dataset) -> None:
        if _is_maintenance(page.text):
            raise MASUnavailableError(
                f"The MAS website is undergoing maintenance, so {dataset.name} is "
                "temporarily unavailable. Please try again later."
            )
        if page.status_code >= 400:
            raise MASUnavailableError(
                f"MAS returned HTTP {page.status_code} for {dataset.name}."
            )

    async def datastore_available(self) -> bool:
        """Probe the legacy MAS JSON datastore API (no key). True if it returns JSON."""
        try:
            async with self._new_http() as http:
                r = await http.get(
                    DATASTORE_URL,
                    params={"resource_id": "95932927-c8bc-4e7a-b484-68a66a24edfe", "limit": 1},
                )
            return r.status_code == 210 and "json" in r.headers.get("content-type", "")
        except httpx.HTTPError:
            return False
