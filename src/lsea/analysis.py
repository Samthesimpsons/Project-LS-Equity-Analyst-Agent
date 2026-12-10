"""Join company data and analyst judgment into one StockAnalysis. This module computes every value."""

from collections.abc import Sequence

from lsea.contract import (
    DISCOUNTED_METHODS,
    AnalystInputs,
    BusinessType,
    Fundamentals,
    MethodValue,
    StockAnalysis,
)
from lsea.valuation import (
    MEAN_YEARS,
    Balance,
    Method,
    ValuationInputError,
    ValueRange,
    dcf20,
    dfcf20,
    dni20,
    mean_pb,
    mean_pe,
    mean_ps,
    normalized_fcf,
    normalized_pe,
    peg_value,
    reverse_dcf,
    sensitivity_grid,
    value_range,
)

MODELS = {Method.DCF_20: dcf20, Method.DFCF_20: dfcf20, Method.DNI_20: dni20}
MULTIPLE_NAMES = {"pe_history": "P/E", "ps_history": "P/S", "pb_history": "P/B"}
MULTIPLE_EXPANSION = 1.3
PEG_GROWTH_CAP = 0.25
RELATIVE = {
    Method.MEAN_PE: (mean_pe, "pe_history", "eps_without_nri"),
    Method.MEAN_PS: (mean_ps, "ps_history", "sales_per_share"),
    Method.MEAN_PB: (mean_pb, "pb_history", "book_per_share"),
}


def _require(value: float | None, name: str) -> float:
    if value is None:
        raise ValuationInputError(f"{name} is missing")
    return value


def _flow(fund: Fundamentals, method: Method, business: BusinessType) -> float:
    """The year-0 flow of a discounted method."""
    if method is Method.DFCF_20 and business is BusinessType.TEMPORARY_CAPEX:
        return normalized_fcf(_require(fund.ocf, "ocf"), fund.capex_history)
    name = {Method.DFCF_20: "fcf", Method.DCF_20: "ocf", Method.DNI_20: "net_income"}[method]
    return _require(getattr(fund, name), name)


def _relative_range(fund: Fundamentals, method: Method) -> tuple[float, float, float]:
    """Bear, base, and bull: the lowest, mean, and highest multiple of the last MEAN_YEARS years x the metric.

    The method function computes the base and also validates the history and the metric.
    """
    fn, history_name, metric_name = RELATIVE[method]
    history: Sequence[float] = getattr(fund, history_name)
    metric = _require(getattr(fund, metric_name), metric_name)
    base = fn(history, metric).value
    window = history[-MEAN_YEARS:]
    return min(window) * metric, base, max(window) * metric


def _expansion(fund: Fundamentals, method: Method) -> str:
    """A note when the last 5-year mean multiple is at least MULTIPLE_EXPANSION x the mean of the 5 years before."""
    history_name = RELATIVE[method][1]
    history: Sequence[float] = getattr(fund, history_name)
    if len(history) < 2 * MEAN_YEARS:
        return ""
    recent = sum(history[-MEAN_YEARS:]) / MEAN_YEARS
    before = sum(history[-2 * MEAN_YEARS : -MEAN_YEARS]) / MEAN_YEARS
    if before <= 0 or recent < MULTIPLE_EXPANSION * before:
        return ""
    name = MULTIPLE_NAMES[history_name]
    return (
        f"The mean {name} of the last 5 years ({recent:.1f}) is {recent / before:.2f} times the mean of the "
        f"5 years before ({before:.1f}). The value assumes that the higher multiple lasts."
    )


def _normalized(fund: Fundamentals) -> tuple[ValueRange, str]:
    """The normalized P/E range and a note that names its inputs."""
    rng = normalized_pe(fund.margin_history, fund.pe_history, _require(fund.sales_per_share, "sales_per_share"))
    x = rng.base.inputs
    return rng, (
        f"Normalized P/E: sales per share x median net margin {x['margin']:.1%} x median P/E {x['pe']:.1f}. "
        f"The margin uses {x['years']:.0f} years, and the P/E uses {x['pe_years']:.0f} years with a profit. "
        "Bear and bull use the lower and upper quartile of the margins. "
        f"The latest net margin is {fund.margin_history[-1]:.1%}. If it is far above the median, either the "
        "margin rose permanently, or the price assumes that peak earnings last."
    )


def _secondary(fund: Fundamentals, primary: Method | None) -> list[MethodValue]:
    """Mean-multiple values, the normalized P/E value, and the PEG value, for comparison with the primary value."""
    out = []
    for method, (fn, history_name, metric_name) in RELATIVE.items():
        if method is primary:
            continue
        try:
            value = fn(getattr(fund, history_name), _require(getattr(fund, metric_name), metric_name)).value
            out.append(MethodValue(method=method, value=value, note=_expansion(fund, method)))
        except ValuationInputError as e:
            out.append(MethodValue(method=method, value=None, note=str(e)))
    if primary is not Method.NORMALIZED_PE:
        try:
            rng, note = _normalized(fund)
            out.append(MethodValue(method=Method.NORMALIZED_PE, value=rng.base.value, note=note))
        except ValuationInputError as e:
            out.append(MethodValue(method=Method.NORMALIZED_PE, value=None, note=str(e)))
    try:
        growth = _require(fund.eps_growth, "eps_growth")
        value = peg_value(_require(fund.eps_without_nri, "eps_without_nri"), min(growth, PEG_GROWTH_CAP)).value
        note = f"EPS growth of the last 5 fiscal years: {growth:.1%} a year. It is history, not a forecast."
        if growth > PEG_GROWTH_CAP:
            note += f" The value uses the growth capped at {PEG_GROWTH_CAP:.0%}."
        out.append(MethodValue(method=Method.PEG, value=value, note=note))
    except ValuationInputError as e:
        out.append(MethodValue(method=Method.PEG, value=None, note=str(e)))
    return out


def analyze(fund: Fundamentals, inputs: AnalystInputs) -> StockAnalysis:
    if fund.ticker != inputs.ticker:
        raise ValueError(f"fundamentals are for {fund.ticker}, inputs are for {inputs.ticker}")
    method = inputs.primary_method
    bear = base = bull = implied = sensitivity = None
    notes: list[str] = []

    if method in DISCOUNTED_METHODS:
        model, flow = MODELS[method], _flow(fund, method, inputs.business_type)
        balance = Balance(
            debt=_require(fund.debt, "debt"), cash=_require(fund.cash, "cash"), shares=_require(fund.shares, "shares")
        )
        r, low, mid, high = inputs.discount_rate, inputs.bear, inputs.base, inputs.bull
        assert r is not None and low is not None and mid is not None and high is not None
        rng = value_range(model, flow, r, balance, bear=low, base=mid, bull=high)
        bear, base, bull = rng.bear.value, rng.base.value, rng.bull.value
        sensitivity = sensitivity_grid(model, flow, mid, r, balance)
        implied = reverse_dcf(fund.price, flow, r, mid.stage3, balance)
    elif method in RELATIVE:
        bear, base, bull = _relative_range(fund, method)
        if note := _expansion(fund, method):
            notes.append(note)
    elif method is Method.NORMALIZED_PE:
        rng, note = _normalized(fund)
        bear, base, bull = rng.bear.value, rng.base.value, rng.bull.value
        notes.append(note)

    return StockAnalysis(
        ticker=fund.ticker,
        as_of=fund.as_of,
        price=fund.price,
        inputs=inputs,
        bear=bear,
        base=base,
        bull=bull,
        price_to_value=fund.price / base if base and base > 0 else None,
        implied_growth=implied,
        sensitivity=sensitivity,
        secondary=_secondary(fund, method),
        notes=notes,
    )
