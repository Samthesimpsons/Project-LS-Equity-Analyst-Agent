"""Data contract between the broker snapshot, the analyst agent, and the engine.

Each model has one owner: IBKR (HoldingsSnapshot), the data layer (Fundamentals), the analyst agent (AnalystInputs),
and lsea.analysis (StockAnalysis). All models reject unknown fields, so a typo in agent output fails validation.
Source of the method rules: docs/cheap-or-expensive/part-2-notes.md:88-108.
"""

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lsea.valuation import Growth, Method

POSITION_TOLERANCE = 0.01
TOTAL_TOLERANCE = 0.01


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Kind(StrEnum):
    """How the workflow treats a position. Only US_STOCK gets an analysis (plan Part 5, decision 14).

    The other kinds count in the snapshot totals only.
    """

    US_STOCK = "us_stock"
    INDEX_ETF = "index_etf"
    THEMATIC_ETF = "thematic_etf"
    SG_STOCK = "sg_stock"
    OTHER = "other"


class Position(Strict):
    """One IBKR position. Field names follow get_account_positions; `quantity` is its `position`."""

    contract_id: int
    symbol: str
    kind: Kind
    quantity: float
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    market_price: float = Field(gt=0)
    market_value: float
    average_price: float = Field(gt=0)
    unrealized_pnl: float

    @property
    def ticker(self) -> str:
        """The SEC and Yahoo form of the symbol: "BRK B" gives "BRK-B"."""
        return re.sub(r"[ .]", "-", self.symbol)

    @model_validator(mode="after")
    def _value_matches_quantity_times_price(self) -> Self:
        expected = self.quantity * self.market_price
        if abs(self.market_value - expected) > POSITION_TOLERANCE * abs(expected):
            raise ValueError(
                f"{self.symbol}: market_value {self.market_value} is not quantity x price ({expected:.2f})"
            )
        return self


class HoldingsSnapshot(Strict):
    """A copy of the IBKR positions and account summary at one time. Account amounts are in base_currency.

    fx_to_base: the base-currency value of 1 unit of each other currency.
    Validators find copy errors: market_value must match quantity x price, and the sum must match gross_position_value.
    """

    as_of: datetime
    base_currency: str = Field(pattern=r"^[A-Z]{3}$")
    net_liquidation: float
    total_cash: float
    gross_position_value: float = Field(gt=0)
    fx_to_base: dict[str, float]
    positions: list[Position] = Field(min_length=1)

    def rate(self, currency: str) -> float:
        return 1.0 if currency == self.base_currency else self.fx_to_base[currency]

    @model_validator(mode="after")
    def _totals_match_the_broker(self) -> Self:
        missing = {p.currency for p in self.positions} - set(self.fx_to_base) - {self.base_currency}
        if missing:
            raise ValueError(f"fx_to_base has no rate for {sorted(missing)}")
        total = sum(p.market_value * self.rate(p.currency) for p in self.positions)
        if abs(total - self.gross_position_value) > TOTAL_TOLERANCE * self.gross_position_value:
            raise ValueError(
                f"positions sum to {total:.2f} {self.base_currency}, "
                f"but gross_position_value is {self.gross_position_value:.2f}"
            )
        return self


class Source(Strict):
    """Where a fact comes from."""

    claim: str = Field(min_length=3)
    url: str = Field(min_length=8)
    accessed: date


class BusinessType(StrEnum):
    """Business types of the method selection rules. OUTSIDE_METHOD: no method fits.

    TEMPORARY_CAPEX: FCF uses the mean CapEx of 5 years. FINANCIAL: insurers, asset managers, and credit card companies.
    CONSISTENT_OCF: CapEx is not consistent, and OCF is close to net income.
    """

    CONSISTENT_FCF = "consistent_fcf"
    TEMPORARY_CAPEX = "temporary_capex"
    CONSISTENT_OCF = "consistent_ocf"
    CONSISTENT_EARNINGS = "consistent_earnings"
    CYCLICAL = "cyclical"
    FINANCIAL = "financial"
    BANK = "bank"
    UNPROFITABLE_GROWTH = "unprofitable_growth"
    OUTSIDE_METHOD = "outside_method"


PRIMARY_METHODS: dict[BusinessType, frozenset[Method]] = {
    BusinessType.CONSISTENT_FCF: frozenset({Method.DFCF_20}),
    BusinessType.TEMPORARY_CAPEX: frozenset({Method.DFCF_20}),
    BusinessType.CONSISTENT_OCF: frozenset({Method.DCF_20}),
    BusinessType.CONSISTENT_EARNINGS: frozenset({Method.MEAN_PE}),
    # Plan decision 17: a current multiple overstates value at the cycle peak.
    BusinessType.CYCLICAL: frozenset({Method.NORMALIZED_PE, Method.MEAN_PB}),
    BusinessType.FINANCIAL: frozenset({Method.DNI_20}),
    BusinessType.BANK: frozenset({Method.MEAN_PB}),
    BusinessType.UNPROFITABLE_GROWTH: frozenset({Method.MEAN_PS}),
    BusinessType.OUTSIDE_METHOD: frozenset(),
}
DISCOUNTED_METHODS = frozenset({Method.DCF_20, Method.DFCF_20, Method.DNI_20})


class Moat(StrEnum):
    NONE = "none"
    NARROW = "narrow"
    WIDE = "wide"


class Catalyst(Strict):
    event: str = Field(min_length=3)
    expected: str = Field(min_length=4, description="A date (YYYY-MM-DD) or a quarter (YYYY-Qn).")


class AnalystInputs(Strict):
    """The judgment of the analyst agent for one stock. It contains no computed value.

    primary_method must be in PRIMARY_METHODS. PEG is a quick check only, so it is never primary.
    A discounted method needs discount_rate and growth with bear <= base <= bull. Others need discount_rate null.
    """

    ticker: str
    as_of: date
    business_type: BusinessType
    primary_method: Method | None
    method_reason: str = Field(min_length=10)
    discount_rate: float | None = Field(default=None, gt=0, lt=0.2)
    bear: Growth | None = None
    base: Growth | None = None
    bull: Growth | None = None
    moat: Moat
    variant_view: str = Field(min_length=10)
    catalysts: list[Catalyst]
    kill_criteria: list[str] = Field(min_length=1)
    sources: list[Source] = Field(min_length=1)

    @model_validator(mode="after")
    def _method_fits_the_business(self) -> Self:
        allowed = PRIMARY_METHODS[self.business_type]
        if self.business_type is BusinessType.OUTSIDE_METHOD:
            if self.primary_method is not None:
                raise ValueError("outside_method needs primary_method null")
        elif self.primary_method not in allowed:
            names = sorted(m.value for m in allowed)
            raise ValueError(f"{self.business_type} allows {names}, not {self.primary_method}")
        if self.primary_method not in DISCOUNTED_METHODS:
            if self.discount_rate is not None:
                raise ValueError(f"{self.primary_method or 'outside_method'} uses no discount rate; set discount_rate null")
        else:
            if self.discount_rate is None:
                raise ValueError(f"{self.primary_method} needs a discount rate")
            if None in (self.bear, self.base, self.bull):
                raise ValueError(f"{self.primary_method} needs bear, base, and bull growth")
            for stage in ("stage1", "stage2"):
                b, m, u = (getattr(s, stage) for s in (self.bear, self.base, self.bull))
                if not b <= m <= u:
                    raise ValueError(f"{stage} growth must keep bear <= base <= bull, got {b}, {m}, {u}")
        return self


class Fundamentals(Strict):
    """Company data for one stock. Amounts are in millions of the currency. Shares are in millions.

    eps_growth: the yearly growth of diluted EPS over the last 5 fiscal years. It is history, not a forecast.
    margin_history: net income / revenue for each of the last 10 fiscal years. flags: data-quality notes.
    """

    ticker: str
    as_of: date
    price: float = Field(gt=0)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    shares: float = Field(gt=0)
    debt: float = Field(ge=0)
    cash: float = Field(ge=0)
    fcf: float | None = None
    ocf: float | None = None
    net_income: float | None = None
    capex_history: list[float] = []
    eps_without_nri: float | None = None
    eps_growth: float | None = None
    sales_per_share: float | None = None
    book_per_share: float | None = None
    pe_history: list[float] = []
    ps_history: list[float] = []
    pb_history: list[float] = []
    margin_history: list[float] = []
    sources: list[Source] = Field(min_length=1)
    flags: list[str] = []


class MethodValue(Strict):
    method: Method
    value: float | None
    note: str = ""


class StockAnalysis(Strict):
    """The engine result for one stock. Code computes every number.

    price_to_value = price / base value. implied_growth: the growth for years 1-10 that the price implies.
    """

    ticker: str
    as_of: date
    price: float
    inputs: AnalystInputs
    bear: float | None
    base: float | None
    bull: float | None
    price_to_value: float | None
    implied_growth: float | None
    sensitivity: dict[str, list[float] | list[list[float]]] | None
    secondary: list[MethodValue]
    notes: list[str] = []


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Verdict(StrEnum):
    HOLDS = "thesis_holds"
    AT_RISK = "thesis_at_risk"
    BROKEN = "thesis_broken"


class BearPoint(Strict):
    """One argument against the thesis. A fact from outside the engine files needs a source."""

    claim: str = Field(min_length=10)
    severity: Severity
    sources: list[Source] = []


class BearCase(Strict):
    """The red-team review of one stock by the bear analyst agent. It contains no computed value."""

    ticker: str
    as_of: date
    verdict: Verdict
    summary: str = Field(min_length=10)
    points: list[BearPoint] = Field(min_length=3)
