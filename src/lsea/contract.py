"""Data contract between the broker snapshot, the analyst agent, and the engine."""

import re
from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, ValidationInfo, model_validator

from lsea.valuation import Growth, Method

POSITION_TOLERANCE = 0.01
TOTAL_TOLERANCE = 0.01


class Strict(BaseModel):
    """A model that rejects unknown fields, so a typo in agent output fails validation."""

    model_config = ConfigDict(extra="forbid", frozen=True)


SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'$])")


def sentences(text: str) -> list[str]:
    """The sentences of a text. A sentence ends at . ! or ?, then a space and a capital, a digit, or a bracket."""
    return [s for s in SENTENCE_END.split(text.strip()) if s]


def _as_bullets(value: Any) -> Any:
    """An agent file from before the bullet format has one text. Its sentences become the bullets."""
    return sentences(value) if isinstance(value, str) else value


type Bullets = Annotated[list[Annotated[str, Field(min_length=3)]], BeforeValidator(_as_bullets), Field(min_length=1)]


class Kind(StrEnum):
    """How the workflow treats a position. Only US_STOCK gets an analysis.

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
    # A current multiple overstates value at the cycle peak.
    BusinessType.CYCLICAL: frozenset({Method.NORMALIZED_PE, Method.MEAN_PB}),
    BusinessType.FINANCIAL: frozenset({Method.DNI_20}),
    BusinessType.BANK: frozenset({Method.MEAN_PB}),
    BusinessType.UNPROFITABLE_GROWTH: frozenset({Method.MEAN_PS}),
    BusinessType.OUTSIDE_METHOD: frozenset(),
}
DISCOUNTED_METHODS = frozenset({Method.DCF_20, Method.DFCF_20, Method.DNI_20})
INCOME_TYPES = frozenset({BusinessType.BANK, BusinessType.FINANCIAL})  # net income replaces OCF and FCF


class Moat(StrEnum):
    NONE = "none"
    NARROW = "narrow"
    WIDE = "wide"


class Catalyst(Strict):
    event: str = Field(min_length=3)
    expected: str = Field(min_length=4, description="A date (YYYY-MM-DD) or a quarter (YYYY-Qn).")


AGENT_FILE = "agent_file"  # the validation context of lsea validate: a new agent file, not a file of an older run


class AnalystInputs(Strict):
    """The judgment of the analyst agent for one stock. It contains no computed value.

    primary_method must be in PRIMARY_METHODS. PEG is a quick check only, so it is never primary.
    A discounted method needs discount_rate and growth with bear <= base <= bull. Others need discount_rate null.
    share_issues: the planned share issues (ATM program, forward sale, convertible), one bullet each, or [] when the
    search finds none. It is None in a file from before the field. A new agent file must have it (AGENT_FILE).
    """

    ticker: str
    as_of: date
    business_type: BusinessType
    primary_method: Method | None
    method_reason: Bullets
    discount_rate: float | None = Field(default=None, gt=0.01, lt=0.2)  # the sensitivity grid goes 1 point lower
    bear: Growth | None = None
    base: Growth | None = None
    bull: Growth | None = None
    moat: Moat
    variant_view: Bullets
    catalysts: list[Catalyst]
    kill_criteria: list[str] = Field(min_length=1)
    share_issues: list[Annotated[str, Field(min_length=3)]] | None = None
    sources: list[Source] = Field(min_length=1)

    @model_validator(mode="after")
    def _share_issues_in_a_new_file(self, info: ValidationInfo) -> Self:
        if self.share_issues is None and info.context and info.context.get(AGENT_FILE):
            raise ValueError(
                "share_issues is missing. Search the 10-Q, the 8-Ks, and the 424B and S-3 filings (rules §6). "
                "Write [] when you find none."
            )
        return self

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
                raise ValueError(
                    f"{self.primary_method or 'outside_method'} uses no discount rate; set discount_rate null"
                )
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

    shares, debt, cash: None when no filing gives them (a new listing without a 10-Q).
    eps_growth: the yearly growth of diluted EPS over the last 5 fiscal years. It is history, not a forecast.
    margin_history: net income / revenue for each of the last 10 fiscal years. flags: data-quality notes.
    sbc: the stock-based compensation of the same period as fcf. revenue, operating_income, d_and_a: the same period.
    preferred_stock: the latest carrying value. These are None in a file from before the field.
    """

    ticker: str
    as_of: date
    price: float = Field(gt=0)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    shares: float | None = Field(gt=0)
    debt: float | None = Field(ge=0)
    cash: float | None = Field(ge=0)
    fcf: float | None = None
    ocf: float | None = None
    net_income: float | None = None
    sbc: float | None = None
    revenue: float | None = None
    operating_income: float | None = None
    d_and_a: float | None = None
    preferred_stock: float | None = None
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


class Expectation(Strict):
    """The growth that the price implies, with one yardstick for every stock. Code computes it.

    flow: the FCF, or the net income of a bank or a financial firm. rate: the analyst rate, else 8%.
    growth: the yearly growth for years 1-10 at which the DFCF-20 value of the flow equals the price.
    Years 11-20 grow at stage3. growth_after_sbc: the same with SBC taken off the FCF.
    growth_mean_capex: the same with the FCF of OCF less the mean CapEx of 5 years, for a CapEx build-out.
    A growth is None when its flow is missing or not positive, or when no growth gives the price. notes say why.
    """

    flow_name: Literal["fcf", "net_income"]
    flow: float | None
    sbc: float | None
    rate: float
    stage3: float
    growth: float | None
    growth_after_sbc: float | None
    growth_mean_capex: float | None = None
    notes: list[str] = []


class StockAnalysis(Strict):
    """The engine result for one stock. Code computes every number.

    price_to_value = price / base value. implied_growth: the growth for years 1-10 that the price implies, for a
    discounted method. expectation: the implied growth on FCF for every stock. None in a file from before the field.
    base_after_sbc: the base value of DFCF-20 or DCF-20 with SBC taken off the flow.
    upside_downside = (bull - price) / (price - bear): the gain to the bull value per 1 of loss to the bear value.
    It is None when the bear or bull value is missing, or when the price is at or below the bear value.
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
    expectation: Expectation | None = None
    base_after_sbc: float | None = None
    upside_downside: float | None = None


class Severity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class Verdict(StrEnum):
    HOLDS = "thesis_holds"
    AT_RISK = "thesis_at_risk"
    BROKEN = "thesis_broken"


class BearPoint(Strict):
    """One argument against the thesis: a claim of one sentence and its evidence as bullets.

    A fact from outside the engine files needs a source.
    """

    claim: str = Field(min_length=10)
    evidence: list[Annotated[str, Field(min_length=3)]] = []
    severity: Severity
    sources: list[Source] = []

    @model_validator(mode="before")
    @classmethod
    def _split_an_old_claim(cls, data: Any) -> Any:
        """A point from before the evidence list has one long claim: its first sentence is the claim."""
        if isinstance(data, dict) and "evidence" not in data and isinstance(claim := data.get("claim"), str):
            first, *rest = sentences(claim) or [claim]
            data = data | {"claim": first, "evidence": rest}
        return data


class BearCase(Strict):
    """The red-team review of one stock by the bear analyst agent. It contains no computed value."""

    ticker: str
    as_of: date
    verdict: Verdict
    summary: Bullets
    points: list[BearPoint] = Field(min_length=3)


MAX_WORDS = 20  # ASD-STE100 sets 20 words for instructions and 25 for descriptions. The user uses 20 for all text.
MAX_SENTENCES = 2  # in one bullet
BULLETS = {"method_reason": 8, "variant_view": 6, "share_issues": 4, "summary": 4, "evidence": 5}
IDIOMS = {
    "headwind": "the cause and its effect, for example 'higher rates cut sales'",
    "tailwind": "the cause and its effect, for example 'lower rates increase sales'",
    "runway": "the time or the room to grow, with a number",
    "flywheel": "each step of the cycle",
    "priced in": "'the price includes'",
    "baked in": "'the price includes'",
    "secular": "'long-term'",
    "game changer": "the change and its size",
    "low-hanging fruit": "'easy gains'",
    "best-in-class": "the competitors that it is better than",
    "move the needle": "the size of the effect",
}


def _short(text: str) -> str:
    return text if len(text) <= 70 else text[:67] + "..."


def style_problems(model: AnalystInputs | BearCase) -> list[str]:
    """The ASD-STE100 rules that code can check, for lsea validate.

    A sentence has at most MAX_WORDS words, a bullet at most MAX_SENTENCES sentences, and a red-team claim one
    sentence. A list has at most its BULLETS count, and no text uses an idiom in IDIOMS. The agents read the other
    rules in rules.md. load_run does not call this, so the files of older runs still load.
    """
    if isinstance(model, AnalystInputs):
        lists = {"method_reason": model.method_reason, "variant_view": model.variant_view}
        lists["kill_criteria"] = model.kill_criteria
        lists["share_issues"] = model.share_issues or []
        texts = [(f"catalysts[{i}].event", c.event) for i, c in enumerate(model.catalysts)]
    else:
        lists = {"summary": model.summary} | {f"points[{i}].evidence": p.evidence for i, p in enumerate(model.points)}
        texts = [(f"points[{i}].claim", p.claim) for i, p in enumerate(model.points)]
    problems = []
    for path, items in lists.items():
        if len(items) > (limit := BULLETS.get(path.rsplit(".", 1)[-1], len(items))):
            problems.append(f"{path}: {len(items)} bullets (limit {limit}). Keep the most important ones.")
        texts += [(f"{path}[{i}]", text) for i, text in enumerate(items)]
    for path, text in texts:
        found = sentences(text)
        claim = path.endswith(".claim")
        if len(found) > (limit := 1 if claim else MAX_SENTENCES):
            where = "the evidence" if claim else "a new bullet"
            problems.append(f"{path}: {len(found)} sentences (limit {limit}). Move the others to {where}.")
        for s in found:
            if (n := len(s.split())) > MAX_WORDS:
                problems.append(f'{path}: {n} words (limit {MAX_WORDS}): "{_short(s)}" Split it.')
        for idiom, plain in IDIOMS.items():
            if re.search(rf"\b{re.escape(idiom)}s?\b", text, re.IGNORECASE):
                problems.append(f'{path}: the idiom "{idiom}". Write {plain}.')
    return problems
