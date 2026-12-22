"""Shared fixtures: a fake MAS website backed by recorded CSV downloads."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest

from mas_mcp import server
from mas_mcp.client import MASClient

FIXTURES = Path(__file__).parent / "fixtures"

FORM_HTML = """<!DOCTYPE html><html><body><form method="post">
<input type="hidden" name="__EVENTTARGET" id="__EVENTTARGET" value="" />
<input type="hidden" name="__VIEWSTATE" id="__VIEWSTATE" value="abc123" />
<input type="hidden" name="__EVENTVALIDATION" id="__EVENTVALIDATION" value="xyz" />
<select name="ctl00$ContentPlaceHolder1$StartYearDropDownList"><option value="2025">2025</option><option selected="selected" value="2026">2026</option></select>
<select name="ctl00$ContentPlaceHolder1$EndYearDropDownList"><option selected="selected" value="2026">2026</option></select>
<select name="ctl00$ContentPlaceHolder1$StartMonthDropDownList"><option selected="selected" value="1">Jan</option></select>
<select name="ctl00$ContentPlaceHolder1$EndMonthDropDownList"><option selected="selected" value="12">Dec</option></select>
<select name="ctl00$ContentPlaceHolder1$FrequencyDropDownList"><option selected="selected" value="M">Monthly</option><option value="D">Daily</option></select>
<input type="submit" name="ctl00$ContentPlaceHolder1$DownloadButton" value="Download" />
<input class="mas-input" id="c0" type="checkbox" name="ctl00$ContentPlaceHolder1$ColumnsCheckBoxList$0" >
<input class="mas-input" type="checkbox" id="c1" name="ctl00$ContentPlaceHolder1$TwoYearBondYieldCheckBox" >
</form></body></html>"""

MAINTENANCE_HTML = (
    '<!DOCTYPE HTML><html><head><!-- saved from url=(0039)http://maintenance.mas.gov.sg/eservice/ -->'
    "<title>MAS</title></head><body>The site is undergoing scheduled maintenance. "
    "Please come back and try again later.</body></html>"
)

DATASET_FILES = {
    "ExchangeRates.aspx": "exchange_rates_daily.csv",
    "DomesticInterestRates.aspx": "domestic_interest_rates_daily.csv",
    "BenchmarkPricesAndYields.aspx": "sgs_benchmark_daily.csv",
}


class FakeMAS:
    """httpx transport that mimics the MAS statistics pages."""

    def __init__(self, mode: str = "ok") -> None:
        self.mode = mode
        self.posts: list[dict[str, list[str]]] = []
        self.gets = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.mode == "timeout":
            raise httpx.ReadTimeout("timed out", request=request)
        if self.mode == "connect_error":
            raise httpx.ConnectError("connection refused", request=request)
        if "datastore/search" in request.url.path:
            return httpx.Response(200, html=MAINTENANCE_HTML)
        if self.mode == "maintenance":
            return httpx.Response(200, html=MAINTENANCE_HTML)
        if self.mode == "http_500":
            return httpx.Response(500, text="oops")
        if request.method == "GET":
            self.gets += 1
            return httpx.Response(200, html=FORM_HTML)
        form = parse_qs(request.content.decode())
        self.posts.append(form)
        if self.mode == "no_results":
            return httpx.Response(200, html="<html><body>No Results Found</body></html>")
        if self.mode == "html_instead_of_csv":
            return httpx.Response(200, html="<html><body>Something else</body></html>")
        name = request.url.path.rsplit("/", 1)[-1]
        body = (FIXTURES / DATASET_FILES[name]).read_text(encoding="utf-8")
        return httpx.Response(
            200, text=body, headers={"content-type": "text/csv; charset=utf-8"}
        )


def make_client(fake: FakeMAS, **kw) -> MASClient:
    return MASClient(transport=httpx.MockTransport(fake), **kw)


@pytest.fixture
def fake_mas():
    fake = FakeMAS()
    server.set_client(make_client(fake))
    yield fake
    server.set_client(None)


def use_mode(mode: str) -> FakeMAS:
    fake = FakeMAS(mode)
    server.set_client(make_client(fake))
    return fake
