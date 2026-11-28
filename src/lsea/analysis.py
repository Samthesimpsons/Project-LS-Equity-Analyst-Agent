"""Join company data and analyst judgment into one StockAnalysis.

The analyst selects the method and the scenarios. This module computes every value.
"""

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
    dcf20,
    dfcf20,
    dni20,
    mean_pb,
    mean_pe,
    mean_ps,
    normalized_fcf,
    reverse_dcf,
    sensitivity_grid,
    value_range,
)

MODELS = {Method.DCF_20: dcf20, Method.DFCF_20: dfcf20, Method.DNI_20: dni20}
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
    """Bear, base, and bull of a mean-multiple method.

    Base: the mean multiple of the last 5 years x the current metric.
    [inferred]: bear and bull use the lowest and the highest multiple of the same 5 years.
    """
    fn, history_name, metric_name = RELATIVE[method]
    history: Sequence[float] = getattr(fund, history_name)
    metric = _require(getattr(fund, metric_name), metric_name)
    base = fn(history, metric).value  # validates the history and the metric
    window = history[-MEAN_YEARS:]
    return min(window) * metric, base, max(window) * metric


def _secondary(fund: Fundamentals, primary: Method | None) -> list[MethodValue]:
    """Mean-multiple values for comparison with the stock's own history."""
    out = []
    for method in RELATIVE:
        if method is primary:
            continue
        fn, history_name, metric_name = RELATIVE[method]
        try:
            value = fn(getattr(fund, history_name), _require(getattr(fund, metric_name), metric_name)).value
            out.append(MethodValue(method=method, value=value))
        except ValuationInputError as e:
            out.append(MethodValue(method=method, value=None, note=str(e)))
    return out


def analyze(fund: Fundamentals, inputs: AnalystInputs) -> StockAnalysis:
    if fund.ticker != inputs.ticker:
        raise ValueError(f"fundamentals are for {fund.ticker}, inputs are for {inputs.ticker}")
    method = inputs.primary_method
    bear = base = bull = implied = sensitivity = None

    if method in DISCOUNTED_METHODS:
        model, flow = MODELS[method], _flow(fund, method, inputs.business_type)
        balance = Balance(debt=fund.debt, cash=fund.cash, shares=fund.shares)
        r = inputs.discount_rate
        rng = value_range(model, flow, r, balance, bear=inputs.bear, base=inputs.base, bull=inputs.bull)
        bear, base, bull = rng.bear.value, rng.base.value, rng.bull.value
        sensitivity = sensitivity_grid(model, flow, inputs.base, r, balance)
        implied = reverse_dcf(fund.price, flow, r, inputs.base.stage3, balance)
    elif method in RELATIVE:
        bear, base, bull = _relative_range(fund, method)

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
    )
