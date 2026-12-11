"""SEC EDGAR company facts: a FinancialHistory of values as filed (no split or unit change), or a NewFiler."""

import gzip
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from datetime import date, timedelta
from enum import StrEnum
from pathlib import Path

from pydantic import Field

from lsea.contract import Strict
from lsea.data.cache import DataError, cached

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FILING_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{folder}/{accn}-index.htm"
FACTS_TTL = timedelta(days=7)
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"
SEC_INTERVAL = 0.125
ANNUAL_FORMS = frozenset({"10-K", "10-K/A", "20-F", "20-F/A"})
YEAR_DAYS = (350, 380)
QUARTER_FORMS = frozenset({"10-Q", "10-Q/A"})
QUARTER_DAYS = (80, 100)
INTERIM_DAYS_MAX = 300  # the end of a third quarter is about 273 days after the fiscal year end
SPAN_DAYS = 7  # the tolerance for a 52/53-week year


class Concept(StrEnum):
    """A financial concept. TOTAL_DEBT: long-term debt with current maturities, plus short-term debt, no leases.

    LONG_TERM_INVESTMENTS: noncurrent marketable debt securities, not equity stakes. PREFERRED_STOCK: carrying value.
    SHARES_OUTSTANDING: common shares at the period end, for book value per share. GENERIC_INVESTMENTS: the generic
    Investments tag, short-term or long-term, for a flag only. INVESTMENT_GAINS: realized and unrealized gains on
    investments before tax, which EPS without NRI leaves out. TOTAL_EQUITY: the equity with the noncontrolling interests.
    Most companies have no OPTIONAL concepts: a missing value counts as 0, with no flag.
    """

    REVENUE = "revenue"
    OPERATING_INCOME = "operating_income"
    NET_INCOME = "net_income"
    EPS_DILUTED = "eps_diluted"
    OCF = "ocf"
    CAPEX = "capex"
    SBC = "sbc"
    D_AND_A = "d_and_a"
    INTEREST_EXPENSE = "interest_expense"
    TOTAL_DEBT = "total_debt"
    CASH = "cash_and_sti"
    CURRENT_ASSETS = "current_assets"
    CURRENT_LIABILITIES = "current_liabilities"
    TOTAL_ASSETS = "total_assets"
    EQUITY = "equity"
    DILUTED_SHARES = "diluted_shares"
    FINANCE_LEASES = "finance_leases"
    LONG_TERM_INVESTMENTS = "long_term_investments"
    PREFERRED_STOCK = "preferred_stock"
    SHARES_OUTSTANDING = "shares_outstanding"
    GENERIC_INVESTMENTS = "investments"
    INVESTMENT_GAINS = "investment_gains"
    TOTAL_EQUITY = "total_equity"


OPTIONAL = frozenset(
    {
        Concept.FINANCE_LEASES,
        Concept.LONG_TERM_INVESTMENTS,
        Concept.PREFERRED_STOCK,
        Concept.SHARES_OUTSTANDING,
        Concept.GENERIC_INVESTMENTS,
        Concept.INVESTMENT_GAINS,
        Concept.TOTAL_EQUITY,
    }
)


TAGS: dict[str, dict[Concept, list[str]]] = {
    "us-gaap": {
        # Net of interest expense first: it is the top line of a bank or broker. Revenues can be gross of it.
        Concept.REVENUE: [
            "RevenuesNetOfInterestExpense",
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "SalesRevenueNet",
        ],
        Concept.OPERATING_INCOME: ["OperatingIncomeLoss"],
        # ProfitLoss last: it includes the share of the minority holders.
        Concept.NET_INCOME: ["NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic", "ProfitLoss"],
        Concept.EPS_DILUTED: ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"],
        Concept.OCF: [
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        ],
        Concept.CAPEX: ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
        Concept.SBC: ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
        Concept.D_AND_A: [
            "DepreciationDepletionAndAmortization",
            "DepreciationAndAmortization",
            "DepreciationAmortizationAndAccretionNet",
            "Depreciation",
        ],
        Concept.INTEREST_EXPENSE: [
            "InterestExpense",
            "InterestExpenseNonoperating",
            "InterestExpenseOperating",
            "InterestAndDebtExpense",
            "InterestExpenseDebt",
        ],
        # Not DebtCurrent: some filers put finance lease liabilities in it.
        Concept.TOTAL_DEBT: [
            "DebtLongtermAndShorttermCombinedAmount",
            "LongTermDebt+ShortTermBorrowings",
            "LongTermDebt+CommercialPaper",
            "LongTermDebt",
            "LongTermDebtNoncurrent+LongTermDebtCurrent+ShortTermBorrowings",
            "LongTermDebtNoncurrent+LongTermDebtCurrent+CommercialPaper",
            "LongTermDebtNoncurrent+LongTermDebtCurrent",
            "LongTermDebtNoncurrent",
        ],
        Concept.CASH: [
            "CashCashEquivalentsAndShortTermInvestments",
            "CashAndCashEquivalentsAtCarryingValue+ShortTermInvestments",
            "CashAndCashEquivalentsAtCarryingValue+MarketableSecuritiesCurrent",
            "CashAndCashEquivalentsAtCarryingValue+AvailableForSaleSecuritiesDebtSecuritiesCurrent",
            "CashAndCashEquivalentsAtCarryingValue+AvailableForSaleSecuritiesCurrent",
            "Cash+ShortTermInvestments",
            "CashAndCashEquivalentsAtCarryingValue",
            "Cash",
        ],
        Concept.CURRENT_ASSETS: ["AssetsCurrent"],
        Concept.CURRENT_LIABILITIES: ["LiabilitiesCurrent"],
        Concept.TOTAL_ASSETS: ["Assets"],
        Concept.EQUITY: [
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ],
        Concept.DILUTED_SHARES: [
            "WeightedAverageNumberOfDilutedSharesOutstanding",
            "WeightedAverageNumberOfShareOutstandingBasicAndDiluted",
        ],
        Concept.FINANCE_LEASES: [
            "FinanceLeaseLiability",
            "FinanceLeaseLiabilityCurrent+FinanceLeaseLiabilityNoncurrent",
            "FinanceLeaseLiabilityNoncurrent",
        ],
        Concept.LONG_TERM_INVESTMENTS: [
            "MarketableSecuritiesNoncurrent",
            "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent",
        ],
        # Paid-in capital first: PreferredStockValue can be the par value only.
        Concept.PREFERRED_STOCK: [
            "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount",
            "PreferredStockValue",
        ],
        Concept.SHARES_OUTSTANDING: ["CommonStockSharesOutstanding"],
        Concept.GENERIC_INVESTMENTS: ["Investments"],
        # Totals first. EquitySecuritiesFvNiGainLoss leaves out debt securities and equity-method results.
        Concept.INVESTMENT_GAINS: [
            "GainLossOnInvestments",
            "DebtAndEquitySecuritiesGainLoss",
            "EquitySecuritiesFvNiGainLoss",
        ],
        Concept.TOTAL_EQUITY: ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    },
    "ifrs-full": {
        Concept.REVENUE: ["Revenue", "RevenueFromContractsWithCustomers"],
        Concept.OPERATING_INCOME: ["ProfitLossFromOperatingActivities"],
        Concept.NET_INCOME: ["ProfitLossAttributableToOwnersOfParent", "ProfitLoss"],
        Concept.EPS_DILUTED: ["DilutedEarningsLossPerShare"],
        Concept.OCF: ["CashFlowsFromUsedInOperatingActivities"],
        Concept.CAPEX: [
            "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
            "PurchaseOfPropertyPlantAndEquipment",
        ],
        Concept.SBC: [
            "AdjustmentsForSharebasedPayments",
            "ExpenseFromSharebasedPaymentTransactionsWithEmployees",
        ],
        Concept.D_AND_A: [
            "AdjustmentsForDepreciationAndAmortisationExpense",
            "DepreciationAndAmortisationExpense",
            "DepreciationExpense+AmortisationExpense",
            "DepreciationExpense",
        ],
        Concept.INTEREST_EXPENSE: ["InterestExpense", "FinanceCosts"],
        Concept.TOTAL_DEBT: [
            "Borrowings",
            (
                "NoncurrentPortionOfNoncurrentBondsIssued+LongtermBorrowings+CurrentPortionOfLongtermBorrowings"
                "+ShorttermBorrowings"
            ),
            "NoncurrentPortionOfNoncurrentBondsIssued+LongtermBorrowings+CurrentPortionOfLongtermBorrowings",
            "NoncurrentPortionOfNoncurrentBondsIssued+CurrentPortionOfLongtermBorrowings+ShorttermBorrowings",
            "NoncurrentPortionOfNoncurrentBondsIssued+CurrentPortionOfLongtermBorrowings",
        ],
        Concept.CASH: [
            (
                "CashAndCashEquivalents+CurrentFinancialAssetsAtAmortisedCost"
                "+CurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome"
            ),
            "CashAndCashEquivalents+CurrentFinancialAssetsAvailableforsale",
            "CashAndCashEquivalents",
        ],
        Concept.CURRENT_ASSETS: ["CurrentAssets"],
        Concept.CURRENT_LIABILITIES: ["CurrentLiabilities"],
        Concept.TOTAL_ASSETS: ["Assets"],
        Concept.EQUITY: ["EquityAttributableToOwnersOfParent", "Equity"],
        Concept.DILUTED_SHARES: ["AdjustedWeightedAverageShares"],
    },
}


class Fact(Strict):
    """One annual value, as filed. tag: the candidate that gave it, for example "us-gaap:Revenues".

    url: the filing index page. A sum of tags takes the form, filing date, and url of its first tag.
    """

    fy: int
    end: date
    value: float
    tag: str
    form: str
    filed: date
    url: str


class Interim(Strict):
    """A value of the latest 10-Q after the latest fiscal year, for TTM values.

    For a flow, value is the year to date, and prior is the same span one year before: TTM = year + value - prior.
    A balance sheet value and the diluted share count of the last 3 months have no prior.
    """

    value: Fact
    prior: Fact | None = None


class FinancialHistory(Strict):
    """The annual facts of one company, oldest year first. A concept with no value has no series.

    Values are in filing units: currency, currency per share, or shares. url: the companyfacts download.
    interim: the values of the latest 10-Q after the latest fiscal year. It is empty when no 10-Q follows that year.
    """

    ticker: str
    cik: int
    name: str
    taxonomy: str
    currency: str
    url: str
    accessed: date
    series: dict[Concept, list[Fact]]
    interim: dict[Concept, Interim] = Field(default_factory=dict)


class NewFiler(Strict):
    """A company without 10-K or 20-F facts in SEC companyfacts: a new listing, a spin-off, or a holding-company change.

    quarter: cash, total debt, diluted shares, and finance leases of the latest 10-Q, for one period end.
    A share count covers a quarter.
    A quarter Fact has the fy of its period end. Without 10-Q facts, quarter is empty and currency is None.
    """

    ticker: str
    cik: int
    name: str
    currency: str | None
    url: str
    accessed: date
    quarter: dict[Concept, Fact]


QUARTER_CONCEPTS = (Concept.CASH, Concept.TOTAL_DEBT, Concept.DILUTED_SHARES, Concept.FINANCE_LEASES)


def ticker_rows(refresh: bool = False) -> list[dict]:
    """The SEC ticker list: {"cik_str", "ticker", "title"} rows. Use the cache for 7 days."""
    tickers, _ = cached("sec/company_tickers.json", FACTS_TTL, refresh, lambda: _get_json(TICKERS_URL))
    return list(tickers.values())


PREFERRED_TICKER = re.compile(r"-P[A-Z]?$")
NAME_NOISE = frozenset({"inc", "corp", "corporation", "co", "company", "ltd", "plc", "the", "holdings", "group"})


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in NAME_NOISE]


def _starts_with(title: list[str], words: list[str]) -> bool:
    """True when the name starts with the words. The last word can be a prefix: "apple hosp"."""
    n = len(words)
    return len(title) >= n and title[: n - 1] == words[:-1] and title[n - 1].startswith(words[-1])


def resolve(query: str, rows: list[dict]) -> dict:
    """Find a ticker or a company name in the SEC ticker list. status: "ok", "ambiguous", or "not_found".

    Tests in order: exact ticker ("brk.b" is BRK-B), exact name, name start, all query words in the name.
    The name tests ignore words such as "Inc." and skip preferred series such as ALL-PH.
    """
    ticker = query.strip().upper().replace(".", "-")
    words = _words(query)
    tests = [
        lambda r: r["ticker"] == ticker,
        lambda r: _words(r["title"]) == words,
        lambda r: _starts_with(_words(r["title"]), words),
        lambda r: set(words) <= set(_words(r["title"])),
    ]
    matches = []
    for i, test in enumerate(tests if words else tests[:1]):
        matches = [r for r in rows if test(r) and (i == 0 or not PREFERRED_TICKER.search(r["ticker"]))]
        if matches:
            break
    status = "not_found" if not matches else "ok" if len(matches) == 1 else "ambiguous"
    return {
        "query": query,
        "status": status,
        "matches": [{"ticker": r["ticker"], "name": r["title"], "cik": r["cik_str"]} for r in matches[:8]],
    }


def load_history(ticker: str, refresh: bool = False) -> FinancialHistory | NewFiler:
    """Load the annual facts of a company from SEC EDGAR, or a NewFiler without them. Use the cache for 7 days."""
    cik = next((row["cik_str"] for row in ticker_rows(refresh) if row["ticker"] == ticker.upper()), None)
    if cik is None:
        raise DataError(f"{ticker} is not in the SEC ticker list ({TICKERS_URL})")
    url = FACTS_URL.format(cik=cik)
    data, fetched = cached(f"sec/CIK{cik:010d}.json.gz", FACTS_TTL, refresh, lambda: _get_json(url))
    if filer := new_filer(data, ticker.upper(), url, fetched.date()):
        return filer
    history = parse_companyfacts(data, ticker.upper(), url, fetched.date())
    if not any(history.series.values()):
        raise DataError(
            f"{history.ticker}: SEC companyfacts for {history.name} (CIK {cik}) has 10-K facts, but none for the "
            "concepts that the engine reads."
        )
    return history


class Industry(Strict):
    """The SIC industry code of a company from SEC EDGAR submissions. sic is None when EDGAR gives no code."""

    cik: int
    sic: int | None
    description: str
    url: str
    accessed: date


def load_industry(cik: int, refresh: bool = False) -> Industry:
    """Load the SIC code of a company from SEC EDGAR. Use the cache for 7 days."""
    url = SUBMISSIONS_URL.format(cik=cik)

    def fetch() -> dict:
        data = _get_json(url)
        return {"sic": data.get("sic") or "", "description": data.get("sicDescription") or ""}

    data, fetched = cached(f"sec/submissions/CIK{cik:010d}.json", FACTS_TTL, refresh, fetch)
    sic = data["sic"]
    return Industry(
        cik=cik, sic=int(sic) if sic else None, description=data["description"], url=url, accessed=fetched.date()
    )


def parse_companyfacts(data: dict, ticker: str, url: str, accessed: date) -> FinancialHistory:
    """Build a FinancialHistory from a companyfacts JSON document. The currency is the unit that most tags use.

    Per year, the first candidate in TAGS with values for all its tags gives the value. "A+B" is a sum of two tags.
    """
    taxonomy, tags = _financial(data)
    if not tags:
        raise DataError(f"{ticker}: companyfacts has no us-gaap or ifrs-full facts")
    currency = _currency(tags)
    if currency is None:
        raise DataError(f"{ticker}: companyfacts has no currency unit in its {taxonomy} facts")
    unit_of = {
        Concept.EPS_DILUTED: f"{currency}/shares",
        Concept.DILUTED_SHARES: "shares",
        Concept.SHARES_OUTSTANDING: "shares",
    }

    series = {}
    for concept, candidates in TAGS[taxonomy].items():
        unit = unit_of.get(concept, currency)
        by_tag = {
            tag: _annual(tags.get(tag, {}).get("units", {}).get(unit, []))
            for candidate in candidates
            for tag in candidate.split("+")
        }
        out = []
        for fy in sorted({fy for years in by_tag.values() for fy in years}):
            for candidate in candidates:
                parts = candidate.split("+")
                if all(fy in by_tag[t] for t in parts):
                    out.append(_fact(data, taxonomy, parts, [by_tag[t][fy] for t in parts], fy))
                    break
        if out:
            series[concept] = out
    return FinancialHistory(
        ticker=ticker,
        cik=data["cik"],
        name=data.get("entityName", ticker),
        taxonomy=taxonomy,
        currency=currency,
        url=url,
        accessed=accessed,
        series=series,
        interim=_interim(data, taxonomy, tags, {c: unit_of.get(c, currency) for c in TAGS[taxonomy]}, series),
    )


INTERIM_END = (Concept.REVENUE, Concept.NET_INCOME, Concept.OCF)  # their latest 10-Q end is the end of the interim


def _interim(
    data: dict, taxonomy: str, tags: dict, units: dict[Concept, str], series: dict[Concept, list[Fact]]
) -> dict[Concept, Interim]:
    """The values of the latest 10-Q after the latest fiscal year (see Interim), all at one period end.

    The period end is the latest 10-Q end of revenue, net income, or OCF, at most INTERIM_DAYS_MAX days after the
    year end. A flow (a value with a prior) uses the candidate of its latest annual value, so that the TTM sum has one
    definition. A balance tries that candidate first, then the others. A year to date starts the day after the year
    end, and its prior span ends 1 year earlier, each within SPAN_DAYS days.
    """
    if not series:
        return {}
    year_end = max(f.end for facts in series.values() for f in facts)
    latest = {c: facts[-1] for c, facts in series.items() if facts[-1].end == year_end}

    def quarterly(concept: Concept, tag: str) -> list[dict]:
        xs = tags.get(tag, {}).get("units", {}).get(units[concept], [])
        return [x for x in xs if x.get("form") in QUARTER_FORMS]

    ends = {
        date.fromisoformat(x["end"])
        for c in INTERIM_END
        for candidate in TAGS[taxonomy][c]
        for t in candidate.split("+")
        for x in quarterly(c, t)
    }
    end = max((e for e in ends if 0 < (e - year_end).days <= INTERIM_DAYS_MAX), default=None)
    if end is None:
        return {}
    out = {}
    for concept, candidates in TAGS[taxonomy].items():
        fy = latest.get(concept)
        own = next((c for c in candidates if fy and fy.tag == "+".join(f"{taxonomy}:{t}" for t in c.split("+"))), None)
        for candidate in ([own] if own else []) + [c for c in candidates if c != own]:
            parts = candidate.split("+")
            found = [
                _interim_values(quarterly(concept, t), end, year_end, concept is Concept.DILUTED_SHARES) for t in parts
            ]
            pairs = [f for f in found if f is not None]
            priors = [prior for _, prior in pairs if prior is not None]
            if len(pairs) < len(parts) or 0 < len(priors) < len(pairs):  # a part is missing, or flows mix with instants
                continue
            if priors and own and candidate != own:
                continue
            value = _fact(data, taxonomy, parts, [v for v, _ in pairs], end.year)
            prior = _fact(data, taxonomy, parts, priors, end.year - 1) if priors else None
            out[concept] = Interim(value=value, prior=prior)
            break
    return out


def _interim_values(xs: list[dict], end: date, year_end: date, three_months: bool) -> tuple[dict, dict | None] | None:
    """(value, prior) of one tag at the 10-Q period end, or None. An instant has no prior. See _interim."""

    def days(x: dict) -> int:
        return (date.fromisoformat(x["end"]) - date.fromisoformat(x["start"])).days

    def last(ys: list[dict]) -> dict | None:
        return max(ys, key=lambda x: (x["filed"], x["end"])) if ys else None

    at_end = [x for x in xs if x["end"] == end.isoformat()]
    if instant := last([x for x in at_end if "start" not in x]):
        return instant, None
    flows = [x for x in at_end if "start" in x]
    if three_months:
        value = last([x for x in flows if QUARTER_DAYS[0] <= days(x) <= QUARTER_DAYS[1]])
        return (value, None) if value else None
    start = year_end + timedelta(days=1)
    value = last([x for x in flows if abs((date.fromisoformat(x["start"]) - start).days) <= SPAN_DAYS])
    if value is None:
        return None
    prior = last(
        [
            x
            for x in xs
            if "start" in x
            and abs((end - date.fromisoformat(x["end"])).days - 365) <= SPAN_DAYS
            and abs(days(x) - days(value)) <= SPAN_DAYS
        ]
    )
    return (value, prior) if prior else None


def new_filer(data: dict, ticker: str, url: str, accessed: date) -> NewFiler | None:
    """A NewFiler when no us-gaap or ifrs-full fact comes from an annual form, else None."""
    taxonomy, tags = _financial(data)
    if any(x.get("form") in ANNUAL_FORMS for body in tags.values() for xs in body["units"].values() for x in xs):
        return None
    currency = _currency(tags)
    return NewFiler(
        ticker=ticker,
        cik=data["cik"],
        name=data.get("entityName", ticker),
        currency=currency,
        url=url,
        accessed=accessed,
        quarter=_latest_quarter(data, taxonomy, tags, currency) if currency else {},
    )


def _latest_quarter(data: dict, taxonomy: str, tags: dict, currency: str) -> dict[Concept, Fact]:
    """The QUARTER_CONCEPTS at the latest period end of their 10-Q values. A concept without a value there is left out.

    For each concept, the first candidate in TAGS with values for all its tags gives the value.
    An OPTIONAL concept (finance leases) does not set the period end. IFRS has no finance lease tag.
    """
    units = {Concept.DILUTED_SHARES: "shares"}
    ends = {
        c: {
            t: _quarter(tags.get(t, {}).get("units", {}).get(units.get(c, currency), []))
            for candidate in TAGS[taxonomy].get(c, [])
            for t in candidate.split("+")
        }
        for c in QUARTER_CONCEPTS
    }
    required = [by_tag for c, by_tag in ends.items() if c not in OPTIONAL]
    latest = max((end for by_tag in required for values in by_tag.values() for end in values), default=None)
    if latest is None:
        return {}
    out = {}
    for concept, by_tag in ends.items():
        for candidate in TAGS[taxonomy].get(concept, []):
            parts = candidate.split("+")
            if all(latest in by_tag[t] for t in parts):
                out[concept] = _fact(data, taxonomy, parts, [by_tag[t][latest] for t in parts], latest.year)
                break
    return out


def _financial(data: dict) -> tuple[str, dict]:
    """The financial taxonomy with the most tags, and its tags."""
    facts = data.get("facts", {})
    taxonomy = max(TAGS, key=lambda t: len(facts.get(t, {})))
    return taxonomy, facts.get(taxonomy, {})


def _currency(tags: dict) -> str | None:
    """The currency unit that most tags use, or None."""
    units = Counter(u for body in tags.values() for u in body["units"] if len(u) == 3 and u.isupper())
    return units.most_common(1)[0][0] if units else None


def _fact(data: dict, taxonomy: str, parts: list[str], xs: list[dict], fy: int) -> Fact:
    """One Fact from the raw values of the tags of one candidate. It takes the form, filing date, and url of the first."""
    first = xs[0]
    return Fact(
        fy=fy,
        end=first["end"],
        value=sum(x["val"] for x in xs),
        tag="+".join(f"{taxonomy}:{t}" for t in parts),
        form=first["form"],
        filed=first["filed"],
        url=FILING_URL.format(cik=data["cik"], folder=first["accn"].replace("-", ""), accn=first["accn"]),
    )


def _annual(raw: list[dict]) -> dict[int, dict]:
    """The latest-filed annual value of one tag for each fiscal year.

    Only annual forms count. A flow value must cover 350 to 380 days. The fiscal year is the year of the period end.
    An end in the first 7 days of January counts for the year before.
    """
    return _latest_filed(
        raw, ANNUAL_FORMS, YEAR_DAYS, lambda end: end.year - 1 if end.month == 1 and end.day <= 7 else end.year
    )


def _quarter(raw: list[dict]) -> dict[date, dict]:
    """The latest-filed 10-Q value of one tag for each period end. A flow value must cover 80 to 100 days."""
    return _latest_filed(raw, QUARTER_FORMS, QUARTER_DAYS, lambda end: end)


def _latest_filed[K](
    raw: list[dict], forms: frozenset[str], days: tuple[int, int], key: Callable[[date], K]
) -> dict[K, dict]:
    """The latest-filed value of one tag for each key of its period end. Only forms count.

    A flow value (a value with a start) must cover days[0] to days[1] days.
    """
    best: dict[K, dict] = {}
    for x in raw:
        if x.get("form") not in forms:
            continue
        end = date.fromisoformat(x["end"])
        if "start" in x and not days[0] <= (end - date.fromisoformat(x["start"])).days <= days[1]:
            continue
        k = key(end)
        if k not in best or (x["filed"], x["end"]) > (best[k]["filed"], best[k]["end"]):
            best[k] = x
    return best


def _user_agent() -> str:
    """The SEC User-Agent: the environment variable SEC_USER_AGENT, else its line in the project .env file."""
    agent = os.environ.get("SEC_USER_AGENT", "")
    if not agent and ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == "SEC_USER_AGENT":
                agent = value.strip().strip("\"'")
    if not agent:
        raise DataError("SEC_USER_AGENT is not set. Set it in the environment or in the project .env file.")
    return agent


_last_request = 0.0


def _get_json(url: str) -> dict:
    """GET a JSON document from the SEC. Wait SEC_INTERVAL between requests (the SEC allows 10 per second)."""
    global _last_request
    time.sleep(max(0.0, _last_request + SEC_INTERVAL - time.monotonic()))
    request = urllib.request.Request(url, headers={"User-Agent": _user_agent(), "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            body = response.read()
            if response.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
    except urllib.error.HTTPError as e:
        raise DataError(f"{url}: HTTP {e.code}") from None
    except urllib.error.URLError as e:
        raise DataError(f"{url}: {e.reason}") from None
    except (OSError, http.client.HTTPException) as e:  # for example a timeout or a cut connection during the read
        raise DataError(f"{url}: {type(e).__name__}: {e}") from None
    finally:
        _last_request = time.monotonic()
    return json.loads(body)
