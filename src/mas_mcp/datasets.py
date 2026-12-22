"""Catalogue of the MAS statistics tables this server can read.

MAS publishes these tables on its statistics pages at
eservices.mas.gov.sg/statistics. Each page is an ASP.NET form; pressing its
"Download" button returns the selected period as CSV. No API key is needed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

STATISTICS_BASE = "https://eservices.mas.gov.sg/statistics"
DATASTORE_URL = "https://eservices.mas.gov.sg/api/action/datastore/search.json"

ATTRIBUTION = (
    "Source: Monetary Authority of Singapore (MAS), "
    "https://eservices.mas.gov.sg/statistics. Independent open-source MCP server; "
    "not affiliated with or endorsed by MAS."
)


@dataclass(frozen=True)
class Dataset:
    key: str
    name: str
    path: str
    frequency: str
    description: str
    download_button: str
    frequency_value: str | None = "D"
    first_year: int = 1987
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def url(self) -> str:
        return f"{STATISTICS_BASE}/{self.path}"


EXCHANGE_RATES = Dataset(
    key="exchange_rates_daily",
    name="MAS Exchange Rates (Daily)",
    path="msb/ExchangeRates.aspx",
    frequency="Daily (noon, Singapore time; business days)",
    description=(
        "Singapore dollar exchange rates against 21 currencies. EUR, GBP and USD are "
        "quoted as S$ per unit; the other 18 currencies as S$ per 100 units."
    ),
    download_button="ctl00$ContentPlaceHolder1$DownloadButton",
    first_year=1988,
    notes=(
        "Average of buying and selling interbank rates quoted around midday in Singapore, "
        "obtained from Refinitiv and disseminated by MAS.",
    ),
)

DOMESTIC_INTEREST_RATES = Dataset(
    key="domestic_interest_rates_daily",
    name="MAS Domestic Interest Rates (Daily), incl. SORA",
    path="dir/DomesticInterestRates.aspx",
    frequency="Daily (business days)",
    description=(
        "Singapore Overnight Rate Average (SORA) and compounded SORA (1M/3M/6M), SORA index, "
        "SORA transaction volume, and MAS Standing Facility deposit/borrowing rates."
    ),
    download_button="ctl00$ContentPlaceHolder1$Button2",
    frequency_value=None,
    first_year=1987,
    notes=(
        "SORA for a value date is published on the next business day.",
        "Interbank rates, 3-month commercial bills and SGS overnight repo were discontinued on 1 Jan 2014.",
    ),
)

SGS_BENCHMARK = Dataset(
    key="sgs_benchmark_yields_daily",
    name="SGS Prices and Yields - Benchmark Issues (Daily)",
    path="fdanet/BenchmarkPricesAndYields.aspx",
    frequency="Daily (business days)",
    description=(
        "Benchmark Singapore Government Securities yields and prices: 6-month and 1-year "
        "T-bill yields, and 2-, 5-, 10-, 15-, 20-, 30- and 50-year bond yields and prices."
    ),
    download_button="ctl00$ContentPlaceHolder1$DownloadButton",
    first_year=1998,
    notes=(
        "Yields are % p.a.; bond prices are S$ per S$100 principal (clean price).",
        "Average of closing bid rates quoted by SGS primary dealers.",
    ),
)

DATASETS: dict[str, Dataset] = {
    d.key: d for d in (EXCHANGE_RATES, DOMESTIC_INTEREST_RATES, SGS_BENCHMARK)
}


@dataclass(frozen=True)
class Currency:
    code: str
    name: str
    per_units: int  # 1 => S$ per unit, 100 => S$ per 100 units
    aliases: tuple[str, ...] = ()

    @property
    def column(self) -> str:
        unit = "Unit" if self.per_units == 1 else "100 Units"
        return f"S$ Per {unit} of {self.name}"

    @property
    def quote(self) -> str:
        return "SGD per 1 unit" if self.per_units == 1 else "SGD per 100 units"


CURRENCIES: tuple[Currency, ...] = (
    Currency("EUR", "Euro", 1),
    Currency("GBP", "Pound Sterling", 1, ("sterling", "pound")),
    Currency("USD", "US Dollar", 1, ("us$",)),
    Currency("AUD", "Australian Dollar", 100),
    Currency("CAD", "Canadian Dollar", 100),
    Currency("CNY", "Chinese Renminbi", 100, ("rmb", "renminbi", "yuan", "cnh")),
    Currency("HKD", "Hong Kong Dollar", 100),
    Currency("INR", "Indian Rupee", 100),
    Currency("IDR", "Indonesian Rupiah", 100),
    Currency("JPY", "Japanese Yen", 100, ("yen",)),
    Currency("KRW", "Korean Won", 100, ("won",)),
    Currency("MYR", "Malaysian Ringgit", 100, ("ringgit",)),
    Currency("TWD", "New Taiwan Dollar", 100),
    Currency("NZD", "New Zealand Dollar", 100),
    Currency("PHP", "Philippine Peso", 100, ("peso",)),
    Currency("QAR", "Qatar Riyal", 100),
    Currency("SAR", "Saudi Arabia Riyal", 100, ("saudi riyal",)),
    Currency("CHF", "Swiss Franc", 100, ("franc",)),
    Currency("THB", "Thai Baht", 100, ("baht",)),
    Currency("AED", "UAE Dirham", 100, ("dirham",)),
    Currency("VND", "Vietnamese Dong", 100, ("dong",)),
)


def _norm(text: str) -> str:
    return " ".join(text.strip().lower().replace("_", " ").split())


_CURRENCY_LOOKUP: dict[str, Currency] = {}
for _c in CURRENCIES:
    for _alias in (_c.code, _c.name, _c.column, *_c.aliases):
        _CURRENCY_LOOKUP[_norm(_alias)] = _c


def resolve_currency(value: str) -> Currency | None:
    """Resolve 'usd', 'US Dollar', 'S$ Per Unit of US Dollar', 'yen' ... to a Currency."""
    return _CURRENCY_LOOKUP.get(_norm(value))


# SGS benchmark series. Key -> (label, CSV column header, unit)
_BID = "Average Buying Rates of Govt Securities Dealers "
SGS_SERIES: dict[str, tuple[str, str, str]] = {
    "tbill_6m": ("6-Month T-Bill Yield", _BID + "6-Month T-Bill Yield", "% p.a."),
    "tbill_1y": ("1-Year T-Bill Yield", _BID + "1-Year T-Bill Yield", "% p.a."),
    "sgs_2y": ("2-Year Bond Yield", _BID + "2-Year Bond Yield", "% p.a."),
    "sgs_5y": ("5-Year Bond Yield", _BID + "5-Year Bond Yield", "% p.a."),
    "sgs_10y": ("10-Year Bond Yield", _BID + "10-Year Bond Yield", "% p.a."),
    "sgs_15y": ("15-Year Bond Yield", _BID + "15-Year Bond Yield", "% p.a."),
    "sgs_20y": ("20-Year Bond Yield", _BID + "20-Year Bond Yield", "% p.a."),
    "sgs_30y": ("30-Year Bond Yield", _BID + "30-Year Bond Yield", "% p.a."),
    "sgs_50y": ("50-Year Bond Yield", _BID + "50-Year Bond Yield", "% p.a."),
    "sgs_2y_price": ("2-Year Bond Price", _BID + "2-Year Bond Price", "S$ per S$100"),
    "sgs_5y_price": ("5-Year Bond Price", _BID + "5-Year Bond Price", "S$ per S$100"),
    "sgs_10y_price": ("10-Year Bond Price", _BID + "10-Year Bond Price", "S$ per S$100"),
    "sgs_15y_price": ("15-Year Bond Price", _BID + "15-Year Bond Price", "S$ per S$100"),
    "sgs_20y_price": ("20-Year Bond Price", _BID + "20-Year Bond Price", "S$ per S$100"),
    "sgs_30y_price": ("30-Year Bond Price", _BID + "30-Year Bond Price", "S$ per S$100"),
    "sgs_50y_price": ("50-Year Bond Price", _BID + "50-Year Bond Price", "S$ per S$100"),
}

_SGS_ALIASES = {
    "6m": "tbill_6m", "6-month t-bill": "tbill_6m", "6 month tbill": "tbill_6m",
    "6m tbill": "tbill_6m", "6m t-bill": "tbill_6m",
    "1y": "tbill_1y", "1-year t-bill": "tbill_1y", "1 year tbill": "tbill_1y",
    "1y tbill": "tbill_1y", "1y t-bill": "tbill_1y",
    "2y": "sgs_2y", "2-year": "sgs_2y", "2 year": "sgs_2y",
    "5y": "sgs_5y", "5-year": "sgs_5y", "5 year": "sgs_5y",
    "10y": "sgs_10y", "10-year": "sgs_10y", "10 year": "sgs_10y",
    "15y": "sgs_15y", "15-year": "sgs_15y", "15 year": "sgs_15y",
    "20y": "sgs_20y", "20-year": "sgs_20y", "20 year": "sgs_20y",
    "30y": "sgs_30y", "30-year": "sgs_30y", "30 year": "sgs_30y",
    "50y": "sgs_50y", "50-year": "sgs_50y", "50 year": "sgs_50y",
}


def resolve_sgs_series(value: str) -> str | None:
    key = value.strip().lower()
    if key in SGS_SERIES:
        return key
    spaced = key.replace("_", " ")
    if spaced in _SGS_ALIASES:
        return _SGS_ALIASES[spaced]
    for k, (label, _col, _unit) in SGS_SERIES.items():
        if spaced == label.lower():
            return k
    return None
