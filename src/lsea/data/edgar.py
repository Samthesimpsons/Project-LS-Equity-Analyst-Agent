"""SEC EDGAR company facts as a FinancialHistory: the raw annual layer.

A FinancialHistory keeps the values as the filings report them: no split adjustment, no unit change.
Phase P4 (quality gates) reads it. lsea.data.fundamentals builds the valuation inputs from it.

Rules:
- Only annual filings count: forms 10-K, 10-K/A, 20-F, and 20-F/A.
- A flow value must cover 350 to 380 days. Annual filings also contain quarterly values.
- The fiscal year of a value is the year of its period end date.
  A period that ends in the first 7 days of January belongs to the year before (52/53-week years).
- Filings repeat old values and sometimes restate them. For each tag and fiscal year,
  the value from the latest filing wins. If one filing gives two values, the later period end wins.
- Each concept has an ordered list of candidates. A candidate is one tag, or tags joined with "+".
  For each fiscal year, the first candidate with a value for all its tags gives the value (the sum).
  Each value records its candidate, so the tag of a series can change from year to year.
"""

import gzip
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
# The SEC allows 10 requests per second. One request each 0.125 s stays below that.
SEC_INTERVAL = 0.125
ANNUAL_FORMS = frozenset({"10-K", "10-K/A", "20-F", "20-F/A"})
YEAR_DAYS = (350, 380)


class Concept(StrEnum):
    REVENUE = "revenue"
    OPERATING_INCOME = "operating_income"
    NET_INCOME = "net_income"
    EPS_DILUTED = "eps_diluted"
    OCF = "ocf"
    CAPEX = "capex"
    SBC = "sbc"
    D_AND_A = "d_and_a"
    INTEREST_EXPENSE = "interest_expense"
    TOTAL_DEBT = "total_debt"  # long-term (with current maturities) + short-term, without leases
    CASH = "cash_and_sti"  # cash, cash equivalents, and short-term investments
    CURRENT_ASSETS = "current_assets"
    CURRENT_LIABILITIES = "current_liabilities"
    TOTAL_ASSETS = "total_assets"
    EQUITY = "equity"
    DILUTED_SHARES = "diluted_shares"
    # Optional concepts: most companies have none, so a missing value counts as 0 and gets no flag.
    FINANCE_LEASES = "finance_leases"  # finance lease liabilities, current + noncurrent
    LONG_TERM_INVESTMENTS = "long_term_investments"  # marketable debt securities, noncurrent
    PREFERRED_STOCK = "preferred_stock"  # carrying value of preferred stock in equity


OPTIONAL = frozenset({Concept.FINANCE_LEASES, Concept.LONG_TERM_INVESTMENTS, Concept.PREFERRED_STOCK})


# Ordered candidates per concept and taxonomy. The order comes from the 10 test tickers (P3 live check).
TAGS: dict[str, dict[Concept, list[str]]] = {
    "us-gaap": {
        Concept.REVENUE: [
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "SalesRevenueNet",
            "RevenuesNetOfInterestExpense",
        ],
        Concept.OPERATING_INCOME: ["OperatingIncomeLoss"],
        Concept.NET_INCOME: ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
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
        # DebtCurrent is not a candidate: some filers put finance lease liabilities in it.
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
        # Not LongTermInvestments: it can hold equity stakes, which are not cash.
        Concept.LONG_TERM_INVESTMENTS: [
            "MarketableSecuritiesNoncurrent",
            "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent",
        ],
        # The carrying value with paid-in capital first: PreferredStockValue can be the par value only.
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
            "NoncurrentPortionOfNoncurrentBondsIssued+LongtermBorrowings+CurrentPortionOfLongtermBorrowings"
            "+ShorttermBorrowings",
            "NoncurrentPortionOfNoncurrentBondsIssued+LongtermBorrowings+CurrentPortionOfLongtermBorrowings",
            "NoncurrentPortionOfNoncurrentBondsIssued+CurrentPortionOfLongtermBorrowings+ShorttermBorrowings",
            "NoncurrentPortionOfNoncurrentBondsIssued+CurrentPortionOfLongtermBorrowings",
        ],
        Concept.CASH: [
            "CashAndCashEquivalents+CurrentFinancialAssetsAtAmortisedCost"
            "+CurrentFinancialAssetsAtFairValueThroughOtherComprehensiveIncome",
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
    """One annual value. tag: the candidate that gave it, for example "us-gaap:Revenues".

    url: the index page of the filing that reported the value last.
    A sum of tags takes the form, filing date, and url of its first tag.
    """

    fy: int
    end: date
    value: float
    tag: str
    form: str
    filed: date
    url: str


class FinancialHistory(Strict):
    """The annual facts of one company. Each series goes from the oldest year to the newest year.

    A concept with no value in any year has no series.
    Values are in the units of the filing: currency units, currency per share, or shares.
    url and accessed: the companyfacts download.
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


# A preferred stock series in the SEC list, for example ALL-PH. A name search leaves these out.
PREFERRED_TICKER = re.compile(r"-P[A-Z]?$")
# Words that do not name a company. resolve() leaves them out of a company name.
NAME_NOISE = frozenset({"inc", "corp", "corporation", "co", "company", "ltd", "plc", "the", "holdings", "group"})


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in NAME_NOISE]


def _starts_with(title: list[str], words: list[str]) -> bool:
    """True when the name starts with the words. The last word can be the start of a word: "apple hosp"."""
    n = len(words)
    return len(title) >= n and title[: n - 1] == words[:-1] and title[n - 1].startswith(words[-1])


def resolve(query: str, rows: list[dict]) -> dict:
    """Find the ticker for a ticker or a company name in the SEC ticker list.

    Order: an exact ticker ("brk.b" is BRK-B); an exact company name without words such as "Inc."; the start
    of a company name; all the words of the query in a company name. status: "ok" (1 match), "ambiguous"
    (more matches, for example 2 share classes), or "not_found". The matches keep the order of the SEC list.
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
        "query": query, "status": status,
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
    """The industry code of a company from SEC EDGAR submissions.

    sic: the Standard Industrial Classification code. It is None when EDGAR gives no code.
    url and accessed: the submissions download.
    """

    cik: int
    sic: int | None
    description: str
    url: str
    accessed: date


def load_industry(cik: int, refresh: bool = False) -> Industry:
    """Load the SIC code of a company from SEC EDGAR. Use the cache for 7 days.

    The cache entry keeps only the SIC code and its description, not the full submissions document.
    """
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
    """Build a FinancialHistory from a companyfacts JSON document."""
    facts = data.get("facts", {})
    taxonomy = max(TAGS, key=lambda t: len(facts.get(t, {})))
    tags = facts.get(taxonomy, {})
    if not tags:
        raise DataError(f"{ticker}: companyfacts has no us-gaap or ifrs-full facts")
    # The reporting currency is the currency unit that most tags use.
    units = Counter(u for body in tags.values() for u in body["units"] if len(u) == 3 and u.isupper())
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
    """The latest-filed annual value of one tag for each fiscal year."""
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
    """GET a JSON document from the SEC. Wait SEC_INTERVAL between requests."""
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
    finally:
        _last_request = time.monotonic()
    return json.loads(body)
