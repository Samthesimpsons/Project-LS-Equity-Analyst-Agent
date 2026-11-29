"""Quality checks for one company: debt gates, quality ranks, earnings-quality flags, and a business type.

Code computes. Agents judge (plan §2). The business type is a suggestion for the analyst agent.
The agent makes the final choice in AnalystInputs.

Rules:
- Gates and flags use the latest fiscal year (FY) of the history. These are FY values, not TTM values.
- Ranks and the business-type rules use the last WINDOW fiscal years.
- A missing value never passes. A gate or a flag without all its inputs is "unknown".
- Amounts and share counts in the output are in millions of the filing units.
- Each threshold cites its source line in docs/, or says [inferred].
- No function in this module fetches data.
"""

import math
import statistics
from collections.abc import Sequence
from datetime import date
from enum import StrEnum

from lsea.contract import BusinessType, Source, Strict
from lsea.data.edgar import Concept, FinancialHistory, Industry

MILLION = 1e6
# Fiscal years for the ranks and the business-type rules.
# Source: the 10Y averages on the Company Metrics tab, docs/stockoracle/stockoracle-notes.md:149.
WINDOW = 10
# [inferred] A rank measure or a business-type rule needs at least 5 years of values.
MIN_YEARS = 5

# Debt gates. Source: docs/stockoracle/stockoracle-notes.md:336-341.
CURRENT_RATIO_MIN = 1.0  # pass above 1 (line 338)
DEBT_SERVICING_MAX = 0.30  # pass below 30% (line 339)
# Pass at 3 or more (line 340). The notes give no formula: operating income / interest expense is [inferred].
INTEREST_COVERAGE_MIN = 3.0
DEBT_TO_EBITDA_MAX = 3.0  # pass at 3 or less (line 341)

# Financial strength: a passed gate is High when it also meets this level, else Medium. A failed gate is Low.
STRONG_CURRENT_RATIO = 1.5  # [inferred]
STRONG_DEBT_SERVICING = 0.10  # [inferred]
STRONG_INTEREST_COVERAGE = 5.0  # "better 5 or more", docs/stockoracle/stockoracle-notes.md:340
STRONG_DEBT_TO_EBITDA = 1.0  # [inferred]

# Share of the years in which a series rises (see _ups).
# [inferred] Consistent growth (High predictability, consistent FCF or OCF): at most 1 fall in 9 years.
CONSISTENT_UP_SHARE = 0.85
# [inferred] Medium predictability: at most 2 falls in 9 years.
STEADY_UP_SHARE = 0.70

# (High, Medium) levels. A value at or above the first number is High, at or above the second is Medium.
# High ROE: the "Return on Equity >= 12%" filter of the High Quality Compounders preset,
# docs/stockoracle/stockoracle-notes.md:270. The Medium level is [inferred].
ROE_LEVELS = (0.12, 0.08)
OPERATING_MARGIN_LEVELS = (0.20, 0.10)  # [inferred]
FCF_MARGIN_LEVELS = (0.15, 0.05)  # [inferred]
GROWTH_LEVELS = (0.10, 0.05)  # [inferred] yearly growth rate

# Earnings-quality flags (plan LS-5). All levels are [inferred]: the notes give none.
SBC_SHARE_MAX = 0.20  # raise when SBC is more than 20% of FCF
ACCRUALS_MAX = 0.10  # raise when (net income - OCF) / mean total assets is more than 10%
DILUTION_YEARS = 5  # [inferred] the period of the share-count change
DILUTION_MAX = 0.10  # raise when diluted shares rise more than 10% in DILUTION_YEARS
FCF_CONVERSION_MIN = 0.80  # raise when FCF / net income is less than 80%

# Business-type rules. Source: docs/cheap-or-expensive/part-2-notes.md:99-105.
# [inferred] A CapEx jump: the latest CapEx is at least 1.5 x the mean CapEx of the CAPEX_YEARS before it.
CAPEX_JUMP = 1.5
CAPEX_YEARS = 5  # the 5-year span of the normalized CapEx, part-2-notes.md:101
# [inferred] A large swing: OCF (or net income) falls by more than 50% in one year.
SWING_FALL = 0.50
# [inferred] Plan decision 17: a cyclical with at most 2 loss years in 10 has a mid-cycle margin for normalized P/E.
# With more loss years, book value is the steadier base: mean P/B.
MAX_LOSS_YEARS = 2
# Plan decision 17: when CapEx does not level off, skip temporary_capex. Skip consistent_ocf too: DCF-20 ignores CapEx.
CAPEX_PHASE_SKIP = frozenset({BusinessType.TEMPORARY_CAPEX, BusinessType.CONSISTENT_OCF})
# [inferred] "OCF close to net income" for discounted OCF (part-2-notes.md:96): the sum of OCF over the last
# MIN_YEARS years is 0.8 to 1.5 times the sum of net income. Above 1.5, large non-cash items (often the
# depreciation of a capital-heavy business) make OCF overstate the cash that owners get.
OCF_TO_NET_INCOME = (0.8, 1.5)
# [inferred] SIC codes. The notes give no codes. Banks: commercial banks and savings institutions.
BANK_SIC = frozenset({6021, 6022, 6029, 6035, 6036})
# [inferred] Finance and insurance: SIC major groups 60-64 (credit, brokers, asset managers, insurers).
FINANCIAL_SIC = range(6000, 6500)
# [inferred] Industries whose profits follow commodity prices or capital spending. A 10-year window can hold
# only the up-cycle, so the data rules alone miss these cyclicals (CAT, DE, STLD on 2026-11-29 data).
CYCLICAL_SIC = (
    range(1000, 1500),  # mining, oil and gas extraction (major groups 10-14)
    range(1520, 1532),  # residential builders
    range(2600, 2632),  # pulp, paper, and paperboard mills
    range(2800, 2830),  # industrial chemicals, plastics, and resins
    range(2860, 2880),  # industrial organic and agricultural chemicals
    range(2900, 3000),  # petroleum refining
    range(3300, 3400),  # primary metals: steel, aluminum, copper
    range(3523, 3524),  # farm machinery
    range(3530, 3534),  # construction, mining, and oil-field machinery
    range(3559, 3560),  # special industry machinery (semiconductor equipment)
    range(3674, 3675),  # semiconductors
    range(3711, 3717),  # motor vehicles and parts
    range(4400, 4500),  # water transportation (shipping, cruise lines)
    range(4512, 4523),  # air transportation
)


class Status(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class Level(StrEnum):
    """The scale of the OracleIQ ranks: High, Medium, or Low. Source: stockoracle-notes.md:304."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"


class GateName(StrEnum):
    CURRENT_RATIO = "current_ratio"
    DEBT_SERVICING = "debt_servicing"
    INTEREST_COVERAGE = "interest_coverage"
    DEBT_TO_EBITDA = "debt_to_ebitda"


class RankName(StrEnum):
    PREDICTABILITY = "predictability"
    PROFITABILITY = "profitability"
    GROWTH = "growth"
    FINANCIAL_STRENGTH = "financial_strength"


class FlagName(StrEnum):
    SBC_SHARE_OF_FCF = "sbc_share_of_fcf"
    ACCRUALS_RATIO = "accruals_ratio"
    SHARE_DILUTION = "share_dilution"
    FCF_CONVERSION = "fcf_conversion"


GATE_RULES = {
    GateName.CURRENT_RATIO: f"current_assets / current_liabilities > {CURRENT_RATIO_MIN}",
    GateName.DEBT_SERVICING: f"interest_expense / ocf < {DEBT_SERVICING_MAX}",
    GateName.INTEREST_COVERAGE: f"operating_income / interest_expense >= {INTEREST_COVERAGE_MIN}",
    GateName.DEBT_TO_EBITDA: f"total_debt / (operating_income + d_and_a) <= {DEBT_TO_EBITDA_MAX}",
}
FLAG_RULES = {
    FlagName.SBC_SHARE_OF_FCF: f"raise when sbc / (ocf - capex) > {SBC_SHARE_MAX}, or when FCF <= 0",
    FlagName.ACCRUALS_RATIO: f"raise when (net_income - ocf) / mean total_assets of 2 years > {ACCRUALS_MAX}",
    FlagName.SHARE_DILUTION: (
        f"raise when diluted shares grow by more than {DILUTION_MAX} in {DILUTION_YEARS} years"
    ),
    FlagName.FCF_CONVERSION: f"raise when (ocf - capex) / net_income < {FCF_CONVERSION_MIN}",
}


class Gate(Strict):
    """One debt gate for the latest fiscal year.

    value: the measured ratio. It is None when the ratio has no meaning, for example when EBITDA <= 0.
    rule: the formula and the pass condition. inputs: the values that gave the ratio, in millions.
    """

    status: Status
    value: float | None
    rule: str
    inputs: dict[str, float]
    note: str = ""


class Measure(Strict):
    """One input of a rank. value: the measured number. note: the period and how the code got the value."""

    value: float | None
    level: Level
    note: str


class Rank(Strict):
    """One rank on the High / Medium / Low scale. [inferred]: the notes give no formula for any rank.

    level: the median level of the known measures. For an even count, the lower of the two middle levels.
    The level is unknown when no measure is known.
    """

    level: Level
    measures: dict[str, Measure]


class Flag(Strict):
    """One earnings-quality flag for the latest fiscal year.

    raised: True when the value breaks the rule, False when it does not, None when the value is unknown.
    inputs: the values that gave the flag, in millions.
    """

    raised: bool | None
    value: float | None
    rule: str
    inputs: dict[str, float]
    note: str = ""


class Suggestion(Strict):
    """The business type that the data suggests, and the checks that led to it, in order.

    fallback: for temporary_capex only, the type that the rules give when CapEx does not level off
    (plan decision 17). The data cannot see CapEx guidance, so the analyst decides between the two.
    """

    business_type: BusinessType
    reasons: list[str]
    fallback: BusinessType | None = None


class QualityReport(Strict):
    """The quality result for one company. Code computes every number. fy: the latest fiscal year."""

    ticker: str
    name: str
    fy: int
    gates: dict[GateName, Gate]
    ranks: dict[RankName, Rank]
    flags: dict[FlagName, Flag]
    suggestion: Suggestion
    notes: list[str]
    sources: list[Source]


Table = dict[Concept, dict[int, float]]


def assess(
    history: FinancialHistory,
    industry: Industry | None = None,
    splits: Sequence[tuple[date, float]] | None = None,
) -> QualityReport:
    """Compute the gates, the ranks, the flags, and the business-type suggestion of one company.

    industry: the SIC code for the bank and financial rules. splits: (date, ratio) pairs for the dilution flag.
    """
    table = _table(history)
    fy = _latest(table)
    business_type, reasons = suggest_business_type(history, industry)
    fallback = None
    if business_type is BusinessType.TEMPORARY_CAPEX:
        fallback, why = suggest_business_type(history, industry, skip=CAPEX_PHASE_SKIP)
        reasons.append(
            f"If CapEx does not level off, use {fallback.value}: the next type in the order. consistent_ocf is "
            f"skipped, because DCF-20 ignores CapEx (plan decision 17). {why[-1]}"
        )
    end = max(f.end for facts in history.series.values() for f in facts if f.fy == fy)
    notes = [f"FY values, not TTM: FY{fy} ends {end}"]
    if business_type in (BusinessType.BANK, BusinessType.FINANCIAL):
        notes.append(
            "The debt gates are for industrial companies (stockoracle-notes.md:336-341). "
            "For banks and insurers, interest expense and OCF have another meaning, and companyfacts often "
            "has no operating income and no current assets. Judge the gates with care."
        )
    sources = [
        Source(
            claim=f"SEC EDGAR companyfacts for {history.name} (CIK {history.cik}), {history.taxonomy} facts",
            url=history.url,
            accessed=history.accessed,
        )
    ]
    if industry is not None:
        sources.append(
            Source(
                claim=f"SEC EDGAR submissions: SIC {industry.sic} ({industry.description})",
                url=industry.url,
                accessed=industry.accessed,
            )
        )
    return QualityReport(
        ticker=history.ticker,
        name=history.name,
        fy=fy,
        gates=debt_gates(history),
        ranks=quality_ranks(history),
        flags=earnings_flags(history, splits),
        suggestion=Suggestion(business_type=business_type, reasons=reasons, fallback=fallback),
        notes=notes,
        sources=sources,
    )


# --- debt gates ---------------------------------------------------------------------------


def debt_gates(history: FinancialHistory) -> dict[GateName, Gate]:
    """The four debt gates of stockoracle-notes.md:336-341 for the latest fiscal year.

    [inferred] edge cases: no interest expense passes debt servicing and interest coverage. No debt passes
    Debt/EBITDA. OCF <= 0 with interest fails debt servicing. EBITDA <= 0 with debt fails Debt/EBITDA.
    Current liabilities <= 0 give "unknown".
    Debt/EBITDA adds finance lease liabilities to the debt, as the valuation does (data/fundamentals.py).
    """
    table = _table(history)
    fy = _latest(table)
    leases = table.get(Concept.FINANCE_LEASES, {}).get(fy)
    specs = {
        GateName.CURRENT_RATIO: ((Concept.CURRENT_ASSETS, Concept.CURRENT_LIABILITIES), _current_ratio),
        GateName.DEBT_SERVICING: ((Concept.INTEREST_EXPENSE, Concept.OCF), _debt_servicing),
        GateName.INTEREST_COVERAGE: ((Concept.OPERATING_INCOME, Concept.INTEREST_EXPENSE), _interest_coverage),
        GateName.DEBT_TO_EBITDA: (
            (Concept.TOTAL_DEBT, Concept.OPERATING_INCOME, Concept.D_AND_A), _debt_to_ebitda
        ),
    }
    gates = {}
    for name, (concepts, measure) in specs.items():
        values = {c.value: table.get(c, {}).get(fy) for c in concepts}
        inputs = {k: v for k, v in values.items() if v is not None}
        if gone := [k for k in values if k not in inputs]:
            status, value, note = Status.UNKNOWN, None, f"no FY{fy} value for {', '.join(gone)}"
        else:
            args = list(inputs.values())
            if name is GateName.DEBT_TO_EBITDA and leases:
                args[0] += leases
            status, value, note = measure(*args)
            if name is GateName.DEBT_TO_EBITDA and leases:
                inputs["finance_leases"] = leases
                note += f"; debt includes finance lease liabilities of {leases:,.0f}"
        gates[name] = Gate(status=status, value=value, rule=GATE_RULES[name], inputs=inputs, note=note)
    return gates


def _passes(ok: bool) -> Status:
    return Status.PASS if ok else Status.FAIL


def _current_ratio(assets: float, liabilities: float) -> tuple[Status, float | None, str]:
    if liabilities <= 0:
        return Status.UNKNOWN, None, "current_liabilities <= 0"
    ratio = assets / liabilities
    return _passes(ratio > CURRENT_RATIO_MIN), ratio, ""


def _debt_servicing(interest: float, ocf: float) -> tuple[Status, float | None, str]:
    if interest == 0:
        return Status.PASS, 0.0, "no interest expense"
    if ocf <= 0:
        return Status.FAIL, None, "OCF <= 0: operations do not pay the interest"
    ratio = interest / ocf
    return _passes(ratio < DEBT_SERVICING_MAX), ratio, ""


def _interest_coverage(operating_income: float, interest: float) -> tuple[Status, float | None, str]:
    if interest == 0:
        return Status.PASS, None, "no interest expense"
    ratio = operating_income / interest
    return _passes(ratio >= INTEREST_COVERAGE_MIN), ratio, ""


def _debt_to_ebitda(debt: float, operating_income: float, d_and_a: float) -> tuple[Status, float | None, str]:
    ebitda = operating_income + d_and_a
    if debt == 0:
        return Status.PASS, 0.0, "no debt"
    if ebitda <= 0:
        return Status.FAIL, None, f"EBITDA = {ebitda:.1f} <= 0"
    ratio = debt / ebitda
    return _passes(ratio <= DEBT_TO_EBITDA_MAX), ratio, f"EBITDA = operating_income + d_and_a = {ebitda:.1f}"


# --- ranks --------------------------------------------------------------------------------


def quality_ranks(history: FinancialHistory) -> dict[RankName, Rank]:
    """Predictability, profitability, growth, and financial strength, in the spirit of OracleIQ.

    The measures follow the rank descriptions in stockoracle-notes.md:310-314. Their formulas are [inferred].
    - Predictability: how often revenue, operating income, and OCF rise (sub-ranks of line 310).
      A value <= 0 in the window gives Low.
    - Profitability: median ROE, operating margin, and FCF margin over the window.
    - Growth: the yearly growth rate of revenue, net income, and OCF over the window (strength only;
      predictability covers consistency).
    - Financial strength: the four debt gates.
    """
    table = _table(history)
    fy = _latest(table)
    col = {c: _window(table.get(c, {}), fy) for c in Concept}
    fcf = _window(_fcf(table), fy)
    gates = debt_gates(history)
    return {
        RankName.PREDICTABILITY: _rank({
            "revenue": _consistency(col[Concept.REVENUE]),
            "operating_income": _consistency(col[Concept.OPERATING_INCOME]),
            "ocf": _consistency(col[Concept.OCF]),
        }),
        RankName.PROFITABILITY: _rank({
            "roe": _median_ratio(col[Concept.NET_INCOME], col[Concept.EQUITY], ROE_LEVELS),
            "operating_margin": _median_ratio(
                col[Concept.OPERATING_INCOME], col[Concept.REVENUE], OPERATING_MARGIN_LEVELS
            ),
            "fcf_margin": _median_ratio(fcf, col[Concept.REVENUE], FCF_MARGIN_LEVELS),
        }),
        RankName.GROWTH: _rank({
            "revenue": _growth(col[Concept.REVENUE]),
            "net_income": _growth(col[Concept.NET_INCOME]),
            "ocf": _growth(col[Concept.OCF]),
        }),
        RankName.FINANCIAL_STRENGTH: _rank({name.value: _strength(name, gate) for name, gate in gates.items()}),
    }


_ORDER = (Level.LOW, Level.MEDIUM, Level.HIGH)
_STRONG = {
    GateName.CURRENT_RATIO: lambda v: v >= STRONG_CURRENT_RATIO,
    GateName.DEBT_SERVICING: lambda v: v < STRONG_DEBT_SERVICING,
    GateName.INTEREST_COVERAGE: lambda v: v >= STRONG_INTEREST_COVERAGE,
    GateName.DEBT_TO_EBITDA: lambda v: v <= STRONG_DEBT_TO_EBITDA,
}


def _rank(measures: dict[str, Measure]) -> Rank:
    known = sorted((m.level for m in measures.values() if m.level is not Level.UNKNOWN), key=_ORDER.index)
    return Rank(level=known[(len(known) - 1) // 2] if known else Level.UNKNOWN, measures=measures)


def _level(value: float, levels: tuple[float, float]) -> Level:
    high, medium = levels
    return Level.HIGH if value >= high else Level.MEDIUM if value >= medium else Level.LOW


def _consistency(series: dict[int, float]) -> Measure:
    up, pairs = _ups(series)
    if pairs < MIN_YEARS - 1:
        return Measure(value=None, level=Level.UNKNOWN, note=f"{pairs} year pairs; a rank needs {MIN_YEARS - 1}")
    share = up / pairs
    note = f"rose in {up} of {pairs} years, {_span(series)}"
    if bad := [fy for fy, v in series.items() if v <= 0]:
        return Measure(value=share, level=Level.LOW, note=f"{note}; not positive in {_fys(bad)}")
    return Measure(value=share, level=_level(share, (CONSISTENT_UP_SHARE, STEADY_UP_SHARE)), note=note)


def _median_ratio(top: dict[int, float], bottom: dict[int, float], levels: tuple[float, float]) -> Measure:
    ratios = {fy: top[fy] / bottom[fy] for fy in top if bottom.get(fy, 0) > 0}
    left_out = [fy for fy in top if fy in bottom and bottom[fy] <= 0]
    if len(ratios) < MIN_YEARS:
        note = f"{len(ratios)} years with both values and a positive base; a rank needs {MIN_YEARS}"
        return Measure(value=None, level=Level.UNKNOWN, note=note)
    value = statistics.median(ratios.values())
    note = f"median of {len(ratios)} years, {_span(ratios)}"
    if left_out:
        note += f"; base <= 0 in {_fys(left_out)}, left out"
    return Measure(value=value, level=_level(value, levels), note=note)


def _growth(series: dict[int, float]) -> Measure:
    if len(series) < MIN_YEARS:
        return Measure(value=None, level=Level.UNKNOWN, note=f"{len(series)} years; a rank needs {MIN_YEARS}")
    first, last = min(series), max(series)
    if series[first] <= 0:
        return Measure(value=None, level=Level.UNKNOWN, note=f"FY{first} value <= 0: no growth rate")
    if series[last] <= 0:
        return Measure(value=None, level=Level.LOW, note=f"FY{last} value <= 0")
    rate = (series[last] / series[first]) ** (1 / (last - first)) - 1
    return Measure(value=rate, level=_level(rate, GROWTH_LEVELS), note=f"yearly growth rate, FY{first}-FY{last}")


def _strength(name: GateName, gate: Gate) -> Measure:
    if gate.status is Status.UNKNOWN:
        level = Level.UNKNOWN
    elif gate.status is Status.FAIL:
        level = Level.LOW
    else:  # A passed gate without a value has no interest expense: that is strong.
        level = Level.HIGH if gate.value is None or _STRONG[name](gate.value) else Level.MEDIUM
    note = f"gate {gate.status}" + (f": {gate.note}" if gate.note else "")
    return Measure(value=gate.value, level=level, note=note)


# --- earnings-quality flags ---------------------------------------------------------------


def earnings_flags(
    history: FinancialHistory, splits: Sequence[tuple[date, float]] | None = None
) -> dict[FlagName, Flag]:
    """Earnings-quality flags of plan LS-5 for the latest fiscal year.

    splits: (date, ratio) pairs, as in PriceHistory.splits. The dilution flag needs them, because the
    filings give share counts on the basis of their filing date. Without splits, that flag is unknown.
    [inferred] edge cases: FCF <= 0 raises the SBC flag. Net income <= 0 makes the FCF conversion unknown.
    """
    table = _table(history)
    fy = _latest(table)

    def get(concept: Concept, year: int = fy) -> float | None:
        return table.get(concept, {}).get(year)

    flags = {}

    sbc = {"ocf": get(Concept.OCF), "capex": get(Concept.CAPEX), "sbc": get(Concept.SBC)}
    if note := _missing(fy, sbc):
        flags[FlagName.SBC_SHARE_OF_FCF] = _flag(FlagName.SBC_SHARE_OF_FCF, None, None, sbc, note)
    else:
        fcf = sbc["ocf"] - sbc["capex"]
        sbc |= {"fcf": fcf, "sbc_adjusted_fcf": fcf - sbc["sbc"]}
        if fcf <= 0:
            flags[FlagName.SBC_SHARE_OF_FCF] = _flag(FlagName.SBC_SHARE_OF_FCF, True, None, sbc, "FCF <= 0")
        else:
            share = sbc["sbc"] / fcf
            raised = share > SBC_SHARE_MAX
            flags[FlagName.SBC_SHARE_OF_FCF] = _flag(FlagName.SBC_SHARE_OF_FCF, raised, share, sbc)

    acc = {
        "net_income": get(Concept.NET_INCOME),
        "ocf": get(Concept.OCF),
        "total_assets": get(Concept.TOTAL_ASSETS),
        "total_assets_prior_year": get(Concept.TOTAL_ASSETS, fy - 1),
    }
    if note := _missing(fy, acc):
        flags[FlagName.ACCRUALS_RATIO] = _flag(FlagName.ACCRUALS_RATIO, None, None, acc, note)
    else:
        ratio = (acc["net_income"] - acc["ocf"]) / ((acc["total_assets"] + acc["total_assets_prior_year"]) / 2)
        flags[FlagName.ACCRUALS_RATIO] = _flag(FlagName.ACCRUALS_RATIO, ratio > ACCRUALS_MAX, ratio, acc)

    # A count of 0 is no count: some filers report 0 for the years before a spin-off (CEG FY2020-FY2021).
    shares = {f.fy: f for f in history.series.get(Concept.DILUTED_SHARES, []) if f.value > 0}
    new, old = shares.get(fy), shares.get(fy - DILUTION_YEARS)
    dil = {
        "diluted_shares": new.value / MILLION if new else None,
        "diluted_shares_before": old.value / MILLION if old else None,
    }
    span = f"FY{fy - DILUTION_YEARS} to FY{fy}"
    if note := _missing(fy, dil):
        flags[FlagName.SHARE_DILUTION] = _flag(FlagName.SHARE_DILUTION, None, None, dil, f"{note} ({span})")
    elif splits is None:
        note = f"{span}: no split data, and filings before a split give share counts on another basis"
        flags[FlagName.SHARE_DILUTION] = _flag(FlagName.SHARE_DILUTION, None, None, dil, note)
    else:
        # A split after the filing date of a count changes the count to the current basis (as in fundamentals).
        dil = {k: f.value * math.prod(r for day, r in splits if day > f.filed) / MILLION
               for k, f in (("diluted_shares", new), ("diluted_shares_before", old))}
        change = dil["diluted_shares"] / dil["diluted_shares_before"] - 1
        note = f"{span}, on the current share basis"
        flags[FlagName.SHARE_DILUTION] = _flag(FlagName.SHARE_DILUTION, change > DILUTION_MAX, change, dil, note)

    conv = {"ocf": get(Concept.OCF), "capex": get(Concept.CAPEX), "net_income": get(Concept.NET_INCOME)}
    if note := _missing(fy, conv):
        flags[FlagName.FCF_CONVERSION] = _flag(FlagName.FCF_CONVERSION, None, None, conv, note)
    else:
        conv["fcf"] = conv["ocf"] - conv["capex"]
        if conv["net_income"] <= 0:
            note = "net income <= 0: no conversion ratio"
            flags[FlagName.FCF_CONVERSION] = _flag(FlagName.FCF_CONVERSION, None, None, conv, note)
        else:
            ratio = conv["fcf"] / conv["net_income"]
            raised = ratio < FCF_CONVERSION_MIN
            flags[FlagName.FCF_CONVERSION] = _flag(FlagName.FCF_CONVERSION, raised, ratio, conv)
    return flags


def _flag(name: FlagName, raised: bool | None, value: float | None, inputs: dict, note: str = "") -> Flag:
    known = {k: v for k, v in inputs.items() if v is not None}
    return Flag(raised=raised, value=value, rule=FLAG_RULES[name], inputs=known, note=note)


def _missing(fy: int, inputs: dict[str, float | None]) -> str:
    """A note that names the inputs with no value, or "" when all inputs have a value."""
    gone = [k for k, v in inputs.items() if v is None]
    return f"no value for {', '.join(gone)} (latest year FY{fy})" if gone else ""


# --- business type ------------------------------------------------------------------------


def suggest_business_type(
    history: FinancialHistory, industry: Industry | None = None, skip: frozenset[BusinessType] = frozenset()
) -> tuple[BusinessType, list[str]]:
    """Suggest a business type from the method selection rules of part-2-notes.md:99-105.

    This is a suggestion for the analyst agent, not a final answer. The rules run in this order:
    1. bank: a bank SIC code. 2. financial: another finance or insurance SIC code.
    3. consistent_fcf: FCF > 0 in each year, no one-year fall of more than SWING_FALL, and FCF rises
       in at least CONSISTENT_UP_SHARE of the years.
    4. temporary_capex: OCF grows consistently (as in 3), and the latest CapEx is a jump.
    5. cyclical: OCF has a year below 0 or a one-year fall of more than SWING_FALL, or the SIC code is in
       CYCLICAL_SIC.
    6. consistent_ocf: OCF grows consistently, and OCF is close to net income (OCF_TO_NET_INCOME).
    7. consistent_earnings: net income is above 0 in each of the last MIN_YEARS years, with no one-year fall
       of more than SWING_FALL in them. The mean P/E method uses the mean P/E of the last 5 years.
    8. outside_method: no rule fits.
    [inferred]: the order, and the swing test on OCF only. Net income holds one-off items (tax-law charges,
    impairments, gains on a sale), so a net income swing alone does not make a company cyclical. The
    reasons still show it, and the analyst decides.
    skip: types that the rules pass over. assess() uses CAPEX_PHASE_SKIP for the fallback of temporary_capex.
    """
    reasons = []
    cyclical_industry = False
    if industry is None or industry.sic is None:
        reasons.append("SIC code unknown: the bank, financial, and cyclical-industry rules did not run")
    else:
        sic = f"SIC {industry.sic} ({industry.description})"
        if industry.sic in BANK_SIC:
            return BusinessType.BANK, [f"{sic} is a bank code. Banks use mean P/B (part-2-notes.md:105)."]
        if industry.sic in FINANCIAL_SIC:
            return BusinessType.FINANCIAL, [
                f"{sic} is a finance or insurance code. Insurers, asset managers, and credit card companies "
                "use discounted net income (part-2-notes.md:104)."
            ]
        reasons.append(f"{sic} is not a bank, finance, or insurance code")
        if cyclical_industry := any(industry.sic in codes for codes in CYCLICAL_SIC):
            reasons.append(
                f"{sic} is a cyclical industry: commodity prices or capital spending drive its profits, "
                "and a 10-year window can hold only the up-cycle"
            )

    table = _table(history)
    fy = _latest(table)
    ocf = _window(table.get(Concept.OCF, {}), fy)

    fcf_ok, why = _grows("FCF", _window(_fcf(table), fy))
    reasons.append(why)
    if fcf_ok:
        return BusinessType.CONSISTENT_FCF, [
            *reasons, "Consistently growing FCF allows DFCF (part-2-notes.md:95,100)."
        ]

    ocf_ok, why = _grows("OCF", ocf)
    reasons.append(why)
    jump, why = _capex_jump(table.get(Concept.CAPEX, {}), fy)
    reasons.append(why)
    if ocf_ok and jump and BusinessType.TEMPORARY_CAPEX not in skip:
        return BusinessType.TEMPORARY_CAPEX, [
            *reasons,
            "A temporary CapEx jump with consistent OCF allows DFCF on the mean CapEx of the last 5 years "
            "(part-2-notes.md:101-102).",
        ]

    ocf_swing, why = _swings("OCF", ocf)
    reasons.append(why)
    income = _window(table.get(Concept.NET_INCOME, {}), fy)
    income_swing, why = _swings("net income", income)
    if income_swing:
        why += " (a net income swing alone does not make a company cyclical: one-off items can cause it)"
    reasons.append(why)
    if ocf_swing or cyclical_industry:
        losses = sum(v <= 0 for v in income.values())
        method = "normalized P/E" if losses <= MAX_LOSS_YEARS else "mean P/B"
        return BusinessType.CYCLICAL, [
            *reasons,
            f"Net income is below 0 in {losses} of {len(income)} years: use {method}. A cyclical uses mid-cycle "
            f"earnings, or book value with more than {MAX_LOSS_YEARS} loss years (plan decision 17).",
        ]

    close, why = _close_to_net_income(ocf, income, fy)
    reasons.append(why)
    if ocf_ok and close and BusinessType.CONSISTENT_OCF not in skip:
        return BusinessType.CONSISTENT_OCF, [
            *reasons,
            "Consistent OCF with inconsistent CapEx, and OCF close to net income, allows discounted OCF "
            "(part-2-notes.md:96).",
        ]

    steady, why = _steady_earnings(income, fy)
    reasons.append(why)
    if steady:
        return BusinessType.CONSISTENT_EARNINGS, [
            *reasons,
            "Positive, steady net income allows mean P/E. The method also needs a stable P/E history: "
            "check pe_history in fundamentals.json (part-2-notes.md:90).",
        ]
    return BusinessType.OUTSIDE_METHOD, [
        *reasons, "No rule fits. The agent decides, or marks the stock outside the method (plan LS-8)."
    ]


def _grows(name: str, series: dict[int, float]) -> tuple[bool, str]:
    """True when the series is above 0 in each year, has no large fall, and rises in most years."""
    up, pairs = _ups(series)
    if pairs < MIN_YEARS - 1:
        return False, f"{name}: {pairs} year pairs in the window; the rule needs {MIN_YEARS - 1}"
    if bad := [fy for fy, v in series.items() if v <= 0]:
        return False, f"{name} is not positive in {_fys(bad)}: no consistent growth"
    if falls := _falls(series):
        return False, f"{name} fell more than {SWING_FALL:.0%} in {_fys(falls)}: no consistent growth"
    ok = up / pairs >= CONSISTENT_UP_SHARE
    verdict = "consistent growth" if ok else "no consistent growth"
    return ok, f"{name} rose in {up} of {pairs} years, {_span(series)}: {verdict} (rule: {CONSISTENT_UP_SHARE})"


def _capex_jump(capex: dict[int, float], fy: int) -> tuple[bool, str]:
    before = [capex.get(year) for year in range(fy - CAPEX_YEARS, fy)]
    if capex.get(fy) is None or None in before:
        return False, f"CapEx jump unknown: the rule needs CapEx for FY{fy - CAPEX_YEARS}-FY{fy}"
    mean = sum(before) / CAPEX_YEARS
    jump = capex[fy] >= CAPEX_JUMP * mean
    verdict = "a CapEx jump" if jump else "no CapEx jump"
    return jump, (
        f"FY{fy} CapEx {capex[fy]:,.0f} against the mean {mean:,.0f} of FY{fy - CAPEX_YEARS}-FY{fy - 1}: "
        f"{verdict} (rule: {CAPEX_JUMP}x)"
    )


def _close_to_net_income(ocf: dict[int, float], income: dict[int, float], fy: int) -> tuple[bool, str]:
    years = range(fy - MIN_YEARS + 1, fy + 1)
    span = f"FY{years[0]}-FY{fy}"
    if any(year not in ocf or year not in income for year in years):
        return False, f"OCF / net income of {span} unknown: the rule needs both values in each year"
    total = sum(income[year] for year in years)
    if total <= 0:
        return False, f"OCF / net income of {span} unknown: the sum of net income is not positive"
    ratio = sum(ocf[year] for year in years) / total
    low, high = OCF_TO_NET_INCOME
    close = low <= ratio <= high
    verdict = "close to net income" if close else "not close to net income"
    return close, f"OCF / net income of {span} is {ratio:.2f}: {verdict} (rule: {low}-{high})"


def _steady_earnings(income: dict[int, float], fy: int) -> tuple[bool, str]:
    years = range(fy - MIN_YEARS + 1, fy + 1)
    span = f"FY{years[0]}-FY{fy}"
    if missing := [year for year in years if year not in income]:
        return False, f"net income of {span}: no value for {_fys(missing)}"
    if bad := [year for year in years if income[year] <= 0]:
        return False, f"net income of {span} is not positive in {_fys(bad)}: no steady earnings"
    if falls := [year for year in _falls(income) if year in years]:
        return False, f"net income of {span} fell more than {SWING_FALL:.0%} in {_fys(falls)}: no steady earnings"
    return True, f"net income of {span} is positive, with no one-year fall of more than {SWING_FALL:.0%}"


def _swings(name: str, series: dict[int, float]) -> tuple[bool, str]:
    if len(series) < MIN_YEARS:
        return False, f"{name}: {len(series)} years in the window; the swing rule needs {MIN_YEARS}"
    below = [fy for fy, v in series.items() if v < 0]
    falls = _falls(series)
    if not below and not falls:
        return False, f"{name}: no year below 0, no one-year fall of more than {SWING_FALL:.0%}, {_span(series)}"
    parts = ([f"below 0 in {_fys(below)}"] if below else []) + (
        [f"fell more than {SWING_FALL:.0%} in {_fys(falls)}"] if falls else []
    )
    return True, f"{name}: {'; '.join(parts)}"


# --- shared helpers -----------------------------------------------------------------------


def _table(history: FinancialHistory) -> Table:
    """The values of each concept by fiscal year, in millions. CapEx is positive spend (as in fundamentals)."""
    return {
        concept: {f.fy: (abs(f.value) if concept is Concept.CAPEX else f.value) / MILLION for f in facts}
        for concept, facts in history.series.items()
    }


def _latest(table: Table) -> int:
    return max(fy for years in table.values() for fy in years)


def _window(series: dict[int, float], fy: int) -> dict[int, float]:
    """The values of the last WINDOW fiscal years up to fy."""
    return {year: v for year, v in series.items() if fy - WINDOW < year <= fy}


def _fcf(table: Table) -> dict[int, float]:
    ocf, capex = table.get(Concept.OCF, {}), table.get(Concept.CAPEX, {})
    return {fy: ocf[fy] - capex[fy] for fy in ocf if fy in capex}


def _ups(series: dict[int, float]) -> tuple[int, int]:
    """The count of years that rise above the year before, and the count of year pairs with both values."""
    pairs = [(series[fy - 1], v) for fy, v in series.items() if fy - 1 in series]
    return sum(v > prev for prev, v in pairs), len(pairs)


def _falls(series: dict[int, float]) -> list[int]:
    """The years in which the value falls by more than SWING_FALL from a positive value the year before."""
    return [fy for fy, v in series.items() if (old := series.get(fy - 1, 0)) > 0 and v < old * (1 - SWING_FALL)]


def _span(series: dict[int, float]) -> str:
    return f"FY{min(series)}-FY{max(series)}"


def _fys(years: list[int]) -> str:
    return ", ".join(f"FY{fy}" for fy in sorted(years))
