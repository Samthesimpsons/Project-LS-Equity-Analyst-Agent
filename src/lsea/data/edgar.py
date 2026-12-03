"""SEC EDGAR company facts as a FinancialHistory: annual values as filed, with no split or unit change."""

import gzip
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, timedelta
from enum import StrEnum
from pathlib import Path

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


class Concept(StrEnum):
    """A financial concept. TOTAL_DEBT: long-term debt with current maturities, plus short-term debt, no leases.

    LONG_TERM_INVESTMENTS: noncurrent marketable debt securities, not equity stakes. PREFERRED_STOCK: carrying value.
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


OPTIONAL = frozenset({Concept.FINANCE_LEASES, Concept.LONG_TERM_INVESTMENTS, Concept.PREFERRED_STOCK})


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


class FinancialHistory(Strict):
    """The annual facts of one company, oldest year first. A concept with no value has no series.

    Values are in filing units: currency, currency per share, or shares. url: the companyfacts download.
    """

    ticker: str
    cik: int
    name: str
    taxonomy: str
    currency: str
    url: str
    accessed: date
    series: dict[Concept, list[Fact]]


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


def load_history(ticker: str, refresh: bool = False) -> FinancialHistory:
    """Load the annual facts of a company from SEC EDGAR. Use the cache for 7 days."""
    cik = next((row["cik_str"] for row in ticker_rows(refresh) if row["ticker"] == ticker.upper()), None)
    if cik is None:
        raise DataError(f"{ticker} is not in the SEC ticker list ({TICKERS_URL})")
    url = FACTS_URL.format(cik=cik)
    data, fetched = cached(f"sec/CIK{cik:010d}.json.gz", FACTS_TTL, refresh, lambda: _get_json(url))
    history = parse_companyfacts(data, ticker.upper(), url, fetched.date())
    if not any(history.series.values()):
        raise DataError(
            f"{history.ticker}: no 10-K facts in SEC companyfacts for {history.name} (CIK {cik}). A new filer, "
            "for example after a spin-off or a holding-company change, has no annual history yet."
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
    facts = data.get("facts", {})
    taxonomy = max(TAGS, key=lambda t: len(facts.get(t, {})))
    tags = facts.get(taxonomy, {})
    if not tags:
        raise DataError(f"{ticker}: companyfacts has no us-gaap or ifrs-full facts")
    units = Counter(u for body in tags.values() for u in body["units"] if len(u) == 3 and u.isupper())
    if not units:
        raise DataError(f"{ticker}: companyfacts has no currency unit in its {taxonomy} facts")
    currency = units.most_common(1)[0][0]
    unit_of = {Concept.EPS_DILUTED: f"{currency}/shares", Concept.DILUTED_SHARES: "shares"}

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
                    first = by_tag[parts[0]][fy]
                    out.append(
                        Fact(
                            fy=fy,
                            end=first["end"],
                            value=sum(by_tag[t][fy]["val"] for t in parts),
                            tag="+".join(f"{taxonomy}:{t}" for t in parts),
                            form=first["form"],
                            filed=first["filed"],
                            url=FILING_URL.format(
                                cik=data["cik"], folder=first["accn"].replace("-", ""), accn=first["accn"]
                            ),
                        )
                    )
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
    )


def _annual(raw: list[dict]) -> dict[int, dict]:
    """The latest-filed annual value of one tag for each fiscal year.

    Only annual forms count. A flow value must cover 350 to 380 days. The fiscal year is the year of the period end.
    An end in the first 7 days of January counts for the year before.
    """
    best: dict[int, dict] = {}
    for x in raw:
        if x.get("form") not in ANNUAL_FORMS:
            continue
        end = date.fromisoformat(x["end"])
        if "start" in x and not YEAR_DAYS[0] <= (end - date.fromisoformat(x["start"])).days <= YEAR_DAYS[1]:
            continue
        fy = end.year - 1 if end.month == 1 and end.day <= 7 else end.year
        if fy not in best or (x["filed"], x["end"]) > (best[fy]["filed"], best[fy]["end"]):
            best[fy] = x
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
