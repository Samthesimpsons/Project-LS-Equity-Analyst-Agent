"""Data contract between the broker snapshot, the analyst agent, and the engine.

Each field has one owner:
- HoldingsSnapshot: a copy of the IBKR connector output.
- Fundamentals: company data from the data layer (P3).
- AnalystInputs: the judgment of the analyst agent. It contains no computed value.
- StockAnalysis: the output of lsea.analysis. Code computes every number in it.

All models reject unknown fields, so a typo in agent output fails validation.
"""

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lsea.valuation import Growth, Method

# The holdings snapshot is a copy of broker numbers. These checks find copy errors.
# A position value must equal quantity x price within this fraction.
POSITION_TOLERANCE = 0.01
# The sum of the position values must equal the broker gross position value within this fraction.
TOTAL_TOLERANCE = 0.01


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Kind(StrEnum):
    """How the workflow treats a position. Source: plan Part 5, decision 14 (stock analysis only)."""

    US_STOCK = "us_stock"  # full analysis
    INDEX_ETF = "index_etf"  # not analyzed; counts in the snapshot totals only
    THEMATIC_ETF = "thematic_etf"  # not analyzed; counts in the snapshot totals only
    SG_STOCK = "sg_stock"  # not analyzed; counts in the snapshot totals only
    OTHER = "other"  # not analyzed; counts in the snapshot totals only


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
    """A copy of the IBKR positions and account summary at one time.

    Amounts in the account fields are in the base currency.
    fx_to_base gives the value of 1 unit of each other currency in the base currency.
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
    """Business types of the method selection rules. Source: docs/cheap-or-expensive/part-2-notes.md:88-108."""

    CONSISTENT_FCF = "consistent_fcf"
    TEMPORARY_CAPEX = "temporary_capex"  # FCF uses the mean CapEx of the last 5 years
    CONSISTENT_OCF = "consistent_ocf"  # OCF is consistent, CapEx is not, OCF is close to net income
    CONSISTENT_EARNINGS = "consistent_earnings"
    CYCLICAL = "cyclical"
    FINANCIAL = "financial"  # insurers, asset managers, credit card companies
    BANK = "bank"
    UNPROFITABLE_GROWTH = "unprofitable_growth"
    OUTSIDE_METHOD = "outside_method"  # no method fits; the report says so


# Primary methods that each business type allows. Source: docs/cheap-or-expensive/part-2-notes.md:88-108.
# DFCF-Terminal and PSG are not validated, and PEG is a quick check only, so none of them is primary.
PRIMARY_METHODS: dict[BusinessType, frozenset[Method]] = {
    BusinessType.CONSISTENT_FCF: frozenset({Method.DFCF_20}),
    BusinessType.TEMPORARY_CAPEX: frozenset({Method.DFCF_20}),
    BusinessType.CONSISTENT_OCF: frozenset({Method.DCF_20}),
    BusinessType.CONSISTENT_EARNINGS: frozenset({Method.MEAN_PE}),
    # Plan decision 17: mid-cycle earnings, or book value when the cycle has losses. A multiple of current
    # earnings or sales overstates the value at the peak of the cycle.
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

    A discounted method needs a discount rate and growth scenarios in the order bear <= base <= bull.
    Other methods use neither, so discount_rate must be null for them.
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
    """Company data for one stock. Amounts in millions of the currency; shares in millions.

    flags: data-quality notes from the data layer, for example "FY values, not TTM".
    eps_growth: the yearly growth rate of diluted EPS over the last 5 fiscal years. It is history, not a
    forecast. The PEG cross-check uses it.
    margin_history: net income / revenue for each of the last 10 fiscal years. Normalized P/E uses it.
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

    price_to_value = price / base value. StockOracle shows (price_to_value - 1) as discount or premium.
    implied_growth: the growth for years 1-10 that the price implies (reverse DCF).
    notes: engine notes on the value, for example a mean multiple that expanded.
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
