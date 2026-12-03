"""HTML report and journal for one run folder (plan P8)."""

import csv
import html
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from lsea.contract import AnalystInputs, BearCase, Fundamentals, HoldingsSnapshot, Kind, Source, StockAnalysis, Verdict
from lsea.levels import (
    BREAK_ATR,
    BREAK_CLOSES,
    CYCLICAL_MOS,
    HEURISTIC,
    MAX_RISK_ATR,
    VOLATILITY_STOP_ATR,
    AddZone,
    LevelPlan,
    Mode,
    TriggerStatus,
)
from lsea.provenance import Finding, check
from lsea.quality import QualityReport, Status

TITLE = "Stock review"
REFUSED = "refused.txt"
DATA = "data"
REFRESH = "refresh"
FILES = {
    "fundamentals": Fundamentals,
    "quality": QualityReport,
    "inputs": AnalystInputs,
    "analysis": StockAnalysis,
    "levels": LevelPlan,
    "bear": BearCase,
}
JOURNAL_FIELDS = [
    "run",
    "ticker",
    "role",
    "as_of",
    "price",
    "bear",
    "base",
    "bull",
    "price_to_iv",
    "value_exit",
    "mos_price",
    "add_zones",
    "mode",
    "trade_stop",
    "action",
    "verdict",
    "unmatched",
]


@dataclass
class Card:
    """Everything the report knows about one stock.

    role: "holding", "added", or "stock" (a run without holdings.json).
    problem: why the stock has no full analysis. previous: the same stock in the last run (plan P11).
    """

    ticker: str
    role: str
    cost: float | None = None
    fundamentals: Fundamentals | None = None
    quality: QualityReport | None = None
    inputs: AnalystInputs | None = None
    analysis: StockAnalysis | None = None
    levels: LevelPlan | None = None
    bear: BearCase | None = None
    findings: list[Finding] = field(default_factory=list)
    problem: str = ""
    previous: "Card | None" = None

    @property
    def unmatched(self) -> list[Finding]:
        return [f for f in self.findings if f.status == "unmatched"]


def is_refresh(run: Path) -> bool:
    """A run folder is runs/data/<date> (a full run or a deep dive) or runs/data/refresh/<date> (a daily refresh)."""
    return run.parent.name == REFRESH


def run_label(run: Path) -> str:
    """The name of a run in the report and the journal: <date>, or <date>-refresh."""
    return f"{run.name}-{REFRESH}" if is_refresh(run) else run.name


def runs_root(run: Path) -> Path:
    """The runs/ folder of a run folder."""
    data = run.parent.parent if is_refresh(run) else run.parent
    if data.name != DATA:
        raise ValueError(f"{run} is not a run folder: use runs/{DATA}/<date> or runs/{DATA}/{REFRESH}/<date>")
    return data.parent


def artifact(run: Path, kind: str, suffix: str) -> Path:
    """The file of one kind for a run: runs/<kind>/<date><suffix>, or runs/<kind>/refresh/<date><suffix>."""
    folder = runs_root(run) / kind
    return (folder / REFRESH if is_refresh(run) else folder) / f"{run.name}{suffix}"


def report_path(run: Path) -> Path:
    return artifact(run, "report", ".html")


def journal_path(run: Path) -> Path:
    return artifact(run, "journal", ".csv")


def load_run(run: Path, previous: list[Card] | None = None) -> tuple[HoldingsSnapshot | None, list[Card]]:
    """The holdings snapshot (if any), one card per US stock holding, and one card per added stock.

    A run folder holds holdings.json (the IBKR snapshot) and one stock folder per ticker.
    A stock folder that is not a US stock holding is an added stock (plan decision 16).
    A stock folder has fundamentals.json, or refused.txt with the error of `lsea fundamentals`.
    previous: the cards of the last run. They set Card.previous (plan P11).
    """
    snap = None
    entries: list[tuple[str, str, float | None]] = []
    if (run / "holdings.json").exists():
        snap = HoldingsSnapshot.model_validate_json((run / "holdings.json").read_text())
        entries += [(p.ticker, "holding", p.average_price) for p in snap.positions if p.kind is Kind.US_STOCK]
    held = {t for t, _, _ in entries}
    folders = [d.name for d in sorted(run.iterdir()) if (d / "fundamentals.json").exists() or (d / REFUSED).exists()]
    role = "added" if snap else "stock"
    entries += [(t, role, None) for t in folders if t not in held]
    cards = [_load(run / t, t, role, cost) for t, role, cost in entries]
    by_ticker = {c.ticker: c for c in previous or []}
    for c in cards:
        c.previous = by_ticker.get(c.ticker)
    return snap, cards


def _load(folder: Path, ticker: str, role: str, cost: float | None) -> Card:
    card = Card(ticker=ticker, role=role, cost=cost)
    if (folder / REFUSED).exists():
        card.problem = "Not analyzed: " + (folder / REFUSED).read_text().strip()
        return card
    if not folder.is_dir():
        card.problem = "Not analyzed: no stock folder in this run."
        return card
    missing = []
    for name, model in FILES.items():
        path = folder / f"{name}.json"
        if not path.exists():
            missing.append(path.name)
            continue
        try:
            setattr(card, name, model.model_validate_json(path.read_text()))
        except ValidationError as err:
            card.problem = f"Rerun needed: {path.name} does not meet the current rules: {err.errors()[0]['msg'].removeprefix('Value error, ')}."
            return card
    if missing:
        card.problem = "Incomplete: missing " + ", ".join(missing) + "."
    card.findings = check(folder)
    return card


MOAT_RANK = {"none": 0, "narrow": 1, "wide": 2}


def _moat_downgrade(card: Card) -> str:
    """The moat_downgrade thesis-exit trigger (plan line 128): the moat is lower than in the last run."""
    p = card.previous
    if p and p.inputs and card.inputs and MOAT_RANK[card.inputs.moat.value] < MOAT_RANK[p.inputs.moat.value]:
        return f"moat {p.inputs.moat.value} → {card.inputs.moat.value} since the last run"
    return ""


def _stop_break(card: Card) -> str:
    """Plan decision 12: for a held stock, a close below the trade stop of the last run forces a review."""
    p = card.previous
    if (
        card.role == "holding"
        and p
        and p.levels
        and p.levels.trade
        and card.levels
        and (card.levels.close < p.levels.trade.stop)
    ):
        return f"the close {money(card.levels.close)} is below the last stop {money(p.levels.trade.stop)}"
    return ""


def action(card: Card) -> tuple[str, str]:
    """The action label and its reason. Order: thesis exit, value exit, stop-managed, add, hold.

    A thesis-exit trigger or a broken thesis is an exit at any price (plan decision 13).
    A stock that is not held gets WAIT in place of EXIT or HOLD.
    A fired review trigger adds a note, not an action. A review is not a sell signal (plan decision 12).
    """
    label, reason = _action(card)
    review = []
    if card.levels and not card.problem:
        review = [t.name for t in card.levels.review if t.status is TriggerStatus.TRIGGERED]
        if stop := _stop_break(card):
            review.append(stop)
    if review and label != "EXIT":
        reason += (
            f" Review trigger: {', '.join(review)}. It is not a sell signal. The deep dive in this run is the review."
        )
    return label, reason


def _action(card: Card) -> tuple[str, str]:
    if card.problem or card.levels is None:
        return "NOT ANALYZED", card.problem or "No levels file."
    lv, holding = card.levels, card.role == "holding"
    fired = [t.name for t in lv.thesis_exit if t.status is TriggerStatus.TRIGGERED]
    if moat := _moat_downgrade(card):
        fired.append(f"moat_downgrade ({moat})")
    if fired:
        return ("EXIT" if holding else "WAIT"), "Thesis-exit trigger: " + ", ".join(fired) + "."
    if card.bear and card.bear.verdict is Verdict.BROKEN:
        return ("EXIT" if holding else "WAIT"), "The red team finds the thesis broken."
    if lv.value_exit and lv.value_exit.reached:
        return ("EXIT" if holding else "WAIT"), f"The price is at or above the value exit {money(lv.value_exit.price)}."
    if lv.mode is Mode.TRADE:
        return "STOP-MANAGED", _trade_text(lv)
    if any(z.zone.bottom <= lv.close <= z.zone.top for z in lv.add_zones):
        return "ADD", "The price is in an add zone."
    if lv.add_zones:
        below = [z for z in lv.add_zones if z.zone.top < lv.close]
        above = [z for z in lv.add_zones if z.zone.bottom > lv.close]
        parts = [f"Add zones wait below the price: {_spans(below)}."] if below else []
        if above:  # one close below a zone, by less than BREAK_ATR x ATR, does not break it
            # No add below the zone: buyers must defend it first (support-levels notes, volume_vwap...md:308, 331).
            parts.append(
                f"The price is below the add zone {_spans(above)}, which is not broken yet. "
                "Do not add yet: add on a close back in the zone (a reclaim). "
                f"A break needs {BREAK_CLOSES} closes in a row below the zone, or one close {BREAK_ATR:g} × ATR below it."
            )
        return ("HOLD" if holding else "WAIT"), " ".join(parts)
    return ("HOLD" if holding else "WAIT"), f"No add zone: {lv.no_add_reason}."


def money(v: float | None) -> str:
    return "—" if v is None else f"{v:,.2f}"


def pct(v: float | None, sign: bool = False) -> str:
    return "—" if v is None else (f"{v:+.1%}" if sign else f"{v:.1%}")


def zones_text(lv: LevelPlan) -> str:
    return _spans(lv.add_zones)


def _spans(zones: list[AddZone]) -> str:
    return "; ".join(f"{money(z.zone.bottom)}–{money(z.zone.top)}" for z in zones)


def e(text: object) -> str:
    return html.escape(str(text))


def link(source: Source) -> str:
    url = str(source.url)
    target = f'<a href="{e(url)}">{e(url)}</a>' if url.startswith(("https://", "http://")) else e(url)
    return f"<li>{e(source.claim)} — {target} (accessed {e(source.accessed)})</li>"


def table(head: list[str], rows: list[list[str]], cls: str = "") -> str:
    """A table. Cells are HTML already: the caller escapes text."""
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


ACTION_ORDER = ["EXIT", "ADD", "STOP-MANAGED", "HOLD", "WAIT", "NOT ANALYZED"]
ICONS = {"EXIT": "▼", "ADD": "▲", "STOP-MANAGED": "◆", "HOLD": "●", "WAIT": "○", "NOT ANALYZED": "✕"}
MODE_NAMES = {Mode.INVESTMENT: "investment", Mode.TRADE: "stop-managed", Mode.PRICE_ONLY: "price only"}
TABS = {"value": "Value", "exit": "Exit", "add": "Add", "thesis": "Thesis", "red": "Red team", "data": "Data"}


def slug(label: str) -> str:
    return label.lower().replace(" ", "-")


def icon(label: str) -> str:
    return f'<i class="ic-{slug(label)}" aria-hidden="true">{ICONS.get(label, "•")}</i>'


def badge(label: str) -> str:
    return f'<span class="badge {slug(label)}">{icon(label)}{e(label)}</span>'


@dataclass(frozen=True)
class Mark:
    """One mark on the value ruler. kind: band (bear to bull), zone, base, stop, target, or price."""

    kind: str
    low: float
    high: float
    tip: str


DRAW_ORDER = {"band": 0, "zone": 1, "base": 2, "stop": 2, "target": 2, "price": 3}


def ruler_marks(card: Card) -> list[Mark]:
    """The marks of the value ruler. They show the IV range, the base value, the add zones, the trade levels, and the price."""
    lv, a = card.levels, card.analysis
    if lv is None:
        return []
    marks = []
    if a and a.bear is not None and a.base is not None and a.bull is not None:
        marks.append(Mark("band", a.bear, a.bull, f"IV range {money(a.bear)}–{money(a.bull)}"))
        marks.append(Mark("base", a.base, a.base, f"IV (base) {money(a.base)}"))
    marks += [
        Mark("zone", z.zone.bottom, z.zone.top, f"Add zone {money(z.zone.bottom)}–{money(z.zone.top)}")
        for z in lv.add_zones
    ]
    if lv.trade:
        marks.append(Mark("stop", lv.trade.stop, lv.trade.stop, f"Stop {money(lv.trade.stop)}"))
        marks.append(Mark("target", lv.trade.target, lv.trade.target, f"Target {money(lv.trade.target)}"))
    marks.append(Mark("price", lv.close, lv.close, f"Price {money(lv.close)}"))
    return marks


def _ruler(card: Card) -> str:
    """The value ruler: one horizontal scale from the lowest to the highest mark, with a 5% pad."""
    marks = ruler_marks(card)
    if not marks:
        return ""
    lo, hi = min(m.low for m in marks), max(m.high for m in marks)
    pad = (hi - lo) * 0.05 or abs(hi) * 0.05 or 1.0
    lo, hi = lo - pad, hi + pad

    def x(v: float) -> float:
        return (v - lo) / (hi - lo) * 100

    def label(v: float, text: str, where: str) -> str:
        side = " l" if x(v) < 12 else " r" if x(v) > 88 else ""
        return f'<span class="lab {where}{side}" style="left:{x(v):.2f}%">{e(text)}</span>'

    out = []
    for m in sorted(marks, key=lambda m: DRAW_ORDER[m.kind]):
        width = f";width:{x(m.high) - x(m.low):.2f}%" if m.high > m.low else ""
        out.append(f'<span class="m {m.kind}" style="left:{x(m.low):.2f}%{width}" data-tip="{e(m.tip)}"></span>')
    price = next(m for m in marks if m.kind == "price")
    out.append(label(price.low, money(price.low), "top"))
    if base := next((m for m in marks if m.kind == "base"), None):
        out.append(label(base.low, f"IV {money(base.low)}", "bottom"))
    aria = ". ".join(m.tip for m in marks)
    return f'<div class="ruler" role="img" aria-label="{e(aria)}">{"".join(out)}</div>'


LEGEND = (
    '<p class="legend" aria-hidden="true"><span><i class="k price"></i>Price</span>'
    '<span><i class="k base"></i>IV (base)</span><span><i class="k band"></i>IV range: bear to bull (value exit)</span>'
    '<span><i class="k zone"></i>Add zone</span><span><i class="k stop"></i>Stop</span>'
    '<span><i class="k target"></i>Target</span></p>'
)


def render(run: Path, snap: HoldingsSnapshot | None, cards: list[Card], changes: list[str] | None = None) -> str:
    """The report as one offline HTML file: a stock grid with filters, and one detail card per stock.

    The code computes each number and each action. Agent text and source text go in as written, HTML-escaped.
    """
    rows = [(c, *action(c)) for c in cards]
    holdings = [r for r in rows if r[0].role != "added"]
    added = [r for r in rows if r[0].role == "added"]
    parts = [
        _top(run, snap, len(holdings), len(added), min((c.inputs.as_of for c in cards if c.inputs), default=None)),
        _toolbar(rows, bool(added)),
        '<main class="wrap">',
        LEGEND,
        _grid("Holdings" if snap else "Stocks", holdings),
    ]
    if added:
        parts.append(_grid("Added stocks", added))
    if changes is not None:
        items = "".join(f"<li>{e(c)}</li>" for c in changes) or "<li>No change.</li>"
        parts.append(
            f'<section class="panel"><h2>What changed since the last run '
            f'<span class="count">{len(changes)}</span></h2><ul class="changes">{items}</ul></section>'
        )
    parts += [
        _method(),
        "</main>",
        '<div id="scrim"></div><section id="details" aria-label="Stock details">',
        *(_card(c, label, reason) for c, label, reason in rows),
        '</section><div id="tip" role="tooltip" hidden></div>',
    ]
    body = "\n".join(parts)
    return (
        f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{TITLE} · {e(run_label(run))}</title>\n<script>{HEAD_JS}</script>\n<style>{CSS}</style>\n</head>\n"
        f"<body>\n{body}\n<script>{JS}</script>\n</body>\n</html>\n"
    )


def _top(run: Path, snap: HoldingsSnapshot | None, holdings: int, added: int, analyst: date | None) -> str:
    facts = {"Run": e(run_label(run))}
    if analyst:
        facts["Analyst view"] = e(analyst)
    if snap:
        facts["IBKR snapshot"] = e(snap.as_of.date())
        facts["US stock holdings"] = str(holdings)
    else:
        facts["Stocks"] = str(holdings)
    if added:
        facts["Added stocks"] = str(added)
    return (
        '<header class="top"><div class="wrap top-in"><div>'
        f'<p class="crumb">runs/{e(report_path(run).relative_to(runs_root(run)).as_posix())}</p><h1>{TITLE}</h1>'
        + table(list(facts), [list(facts.values())], "facts")
        + '<p class="meta">ETFs and non-US stocks are not analyzed. Decision support only: the workflow never trades.</p>'
        '</div><button id="theme" class="icon-btn" type="button" aria-label="Switch between light and dark">◐</button>'
        "</div></header>"
    )


def _toolbar(rows: list[tuple[Card, str, str]], has_added: bool) -> str:
    counts = Counter(label for _, label, _ in rows)
    chips = [
        (
            f'<button type="button" class="chip" data-filter-action="" aria-pressed="true">All <b>{len(rows)}</b>'
            "</button>"
        )
    ]
    chips += [
        f'<button type="button" class="chip" data-filter-action="{e(a)}" aria-pressed="false">{icon(a)}{e(a)} '
        f"<b>{counts[a]}</b></button>"
        for a in ACTION_ORDER
        if counts[a]
    ]
    roles = ""
    if has_added:
        roles = (
            '<span class="seg" role="group" aria-label="Role">'
            '<button type="button" data-filter-role="" aria-pressed="true">All</button>'
            '<button type="button" data-filter-role="holding" aria-pressed="false">Holdings</button>'
            '<button type="button" data-filter-role="added" aria-pressed="false">Added</button></span>'
        )
    return (
        '<div class="toolbar"><div class="wrap bar">'
        '<input id="q" class="search" type="search" placeholder="Filter: ticker, name, or method   ( / )" '
        'aria-label="Filter stocks" autocomplete="off">'
        '<select id="sort" aria-label="Sort"><option value="action">Sort: action</option>'
        '<option value="ticker">Sort: ticker</option><option value="ptv-asc">Sort: price ÷ IV, low first</option>'
        '<option value="ptv-desc">Sort: price ÷ IV, high first</option></select>'
        f'{roles}<span class="chips" role="group" aria-label="Action">{"".join(chips)}</span>'
        '<span id="shown" class="shown"></span></div></div>'
    )


def _grid(title: str, rows: list[tuple[Card, str, str]]) -> str:
    tiles = "".join(_tile(c, label, reason) for c, label, reason in rows)
    return (
        f'<section class="group"><h2>{e(title)} <span class="count">{len(rows)}</span></h2>'
        f'<div class="grid">{tiles}</div><p class="empty" hidden>No stock matches the filters.</p></section>'
    )


def _exit_stat(lv: LevelPlan | None) -> tuple[str, str]:
    if lv and lv.value_exit:
        return "Value exit", money(lv.value_exit.price)
    if lv and lv.trade:
        return "Stop", money(lv.trade.stop)
    return "Value exit", "—"


def _tile(c: Card, label: str, reason: str) -> str:
    a, lv, q, inp = c.analysis, c.levels, c.quality, c.inputs
    ptv = a.price_to_value if a else None
    method = inp.primary_method.value if inp and inp.primary_method else ""
    search = " ".join([c.ticker, q.name if q else "", inp.business_type.value if inp else "", method]).lower()
    price = f'<span class="px">{money(lv.close) if lv else "—"}</span>'
    if lv and c.cost:
        gain = lv.close / c.cost - 1
        price += f'<span class="pl {"up" if gain >= 0 else "down"}">{pct(gain, sign=True)} vs cost</span>'
    stats = [
        ("Price ÷ IV", money(ptv)),
        _exit_stat(lv),
        ("Red team", c.bear.verdict.value.replace("thesis_", "").replace("_", " ") if c.bear else "—"),
    ]
    dl = "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in stats)
    n = len(c.unmatched)
    flag = f'<p class="flag">{n} {"number" if n == 1 else "numbers"} without a source</p>' if n else ""
    return (
        f'<a href="#{e(c.ticker)}" class="tile" data-ticker="{e(c.ticker)}" data-role="{e(c.role)}" '
        f'data-action="{e(label)}" data-order="{ACTION_ORDER.index(label)}" '
        f'data-ptv="{"" if ptv is None else f"{ptv:.4f}"}" data-search="{e(search)}">'
        f'<span class="tile-head"><span class="tk">{e(c.ticker)}</span><span class="role">{e(c.role)}</span>'
        f'{badge(label)}</span><span class="name">{e(q.name) if q else "&nbsp;"}</span>'
        f'<span class="price">{price}</span>{_ruler(c)}<dl class="stats">{dl}</dl>'
        f'<span class="reason">{e(reason)}</span>{flag}</a>'
    )


def _card(c: Card, label: str, reason: str) -> str:
    name = f'<span class="name">{e(c.quality.name)}</span>' if c.quality else ""
    head = (
        f'<header class="card-head"><div class="title"><span class="tk">{e(c.ticker)}</span>{name}'
        f'<span class="role">{e(c.role)}</span></div><div class="head-r">{badge(label)}<span class="nav">'
        '<button type="button" data-step="-1" aria-label="Previous stock" title="Previous (←)">←</button>'
        '<button type="button" data-step="1" aria-label="Next stock" title="Next (→)">→</button>'
        '<button type="button" data-close aria-label="Close" title="Close (Esc)">✕</button></span></div></header>'
        f'<p class="reason">{e(reason)}</p>'
    )
    if c.problem and c.levels is None:
        return f'<section class="card" id="{e(c.ticker)}">{head}</section>'
    out = [head]
    if c.problem:
        out.append(f'<p class="warn">{e(c.problem)}</p>')
    lv, a, inp = c.levels, c.analysis, c.inputs
    if lv:
        held = f" · Cost {money(c.cost)} ({pct(lv.close / c.cost - 1, sign=True)})" if c.cost else ""
        out.append(f'<p class="meta">Close {money(lv.close)} on {e(lv.as_of)}{held} · Mode {MODE_NAMES[lv.mode]}</p>')
        out += [_ruler(c), LEGEND]
    panes = []
    if a and inp:
        panes.append(("value", _value(a, inp)))
    if lv:
        panes += [("exit", _exit(lv, inp)), ("add", _add(lv))]
    if inp:
        cats = "".join(f'<li>{e(x.event)} <span class="muted">({e(x.expected)})</span></li>' for x in inp.catalysts)
        panes.append(("thesis", f"<h3>Thesis</h3><p>{e(inp.variant_view)}</p><h4>Catalysts</h4><ul>{cats}</ul>"))
    if c.bear:
        pts = "".join(
            f'<li><span class="sev {p.severity.value}">{e(p.severity.value)}</span> {e(p.claim)}</li>'
            for p in c.bear.points
        )
        verdict = c.bear.verdict.value.replace("_", " ")
        panes.append(("red", f'<h3>Red team: {e(verdict)}</h3><p>{e(c.bear.summary)}</p><ul class="points">{pts}</ul>'))
    panes.append(("data", _quality(c) + _sources(c)))
    tabs = "".join(f'<button type="button" role="tab" data-tab="{k}">{TABS[k]}</button>' for k, _ in panes)
    body = "".join(f'<div class="pane" role="tabpanel" data-pane="{k}">{v}</div>' for k, v in panes)
    return f'<section class="card" id="{e(c.ticker)}">{"".join(out)}<nav class="tabs" role="tablist">{tabs}</nav>{body}</section>'


def _trade_text(lv: LevelPlan) -> str:
    t = lv.trade
    if t is None:  # a levels.json file from before the volatility stop
        return "No intact zone below the price, so no stop."
    if t.zone is None:
        text = (
            f"No support zone below the price. Volatility stop {money(t.stop)} ({VOLATILITY_STOP_ATR:g} × ATR), "
            f"target {money(t.target)}."
        )
    else:
        text = f"Stop {money(t.stop)}, target {money(t.target)}."
    if not t.new_entry:
        text += " No new entry: " + (
            "no support below the price."
            if t.zone is None
            else f"the risk is {t.risk_atr:.2f} × ATR, above {MAX_RISK_ATR:g} × ATR."
        )
    return text


def _value(a: StockAnalysis, inp: AnalystInputs) -> str:
    method = inp.primary_method.value if inp.primary_method else "none (outside the method)"
    rate = pct(inp.discount_rate) if inp.discount_rate is not None else "not used"
    rows = [
        ["Business type", f"<code>{e(inp.business_type.value)}</code>"],
        ["Method", e(method)],
        ["Discount rate", rate],
        ["Moat", e(inp.moat.value)],
        ["IV range (bear / base / bull)", f"{money(a.bear)} / <b>{money(a.base)}</b> / {money(a.bull)}"],
        ["Price ÷ IV", money(a.price_to_value)],
        ["Implied growth, years 1–10", pct(a.implied_growth)],
    ]
    rows += [
        [
            e(f"Cross-check: {s.method.value}"),
            money(s.value) + (f'<div class="small">{e(s.note)}</div>' if s.note else ""),
        ]
        for s in a.secondary
    ]
    notes = "".join(f"<p><b>Engine note:</b> {e(n)}</p>" for n in a.notes)
    return (
        f"<h3>Intrinsic value</h3>{table(['Item', 'Value'], rows, 'kv')}{notes}"
        f"<h4>Method reason</h4><p>{e(inp.method_reason)}</p>"
    )


def _exit(lv: LevelPlan, inp: AnalystInputs | None) -> str:
    out = ["<h3>When to exit</h3>"]
    if lv.value_exit:
        x = lv.value_exit
        state = "reached" if x.reached else f"{pct(x.from_close, sign=True)} from the close"
        out.append(f"<p><b>Value exit: {money(x.price)}</b> ({e(state)}). {e(x.note)}</p>")
    if lv.trade:
        t = lv.trade
        out.append(
            f"<p><b>Stop-managed:</b> {e(_trade_text(lv))} Risk {t.risk_atr:.2f} × ATR.</p>"
            f'<p class="small">{e(t.note)}</p>'
        )
    rows = [[f"<code>{e(t.name)}</code>", _status(t.status.value), e(t.rule)] for t in lv.thesis_exit]
    if rows:
        out.append(table(["Thesis-exit trigger", "Status", "Rule"], rows))
    if lv.review:
        out.append(
            table(
                ["Review trigger", "Status", "Rule"],
                [[f"<code>{e(t.name)}</code>", _status(t.status.value), e(t.rule)] for t in lv.review],
            )
        )
    if inp:
        out.append("<h4>Kill criteria</h4><ul>" + "".join(f"<li>{e(k)}</li>" for k in inp.kill_criteria) + "</ul>")
    return "".join(out)


def _status(status: str) -> str:
    return f'<span class="st {e(status)}">{e(status.replace("_", " "))}</span>'


def _add(lv: LevelPlan) -> str:
    out = ["<h3>Where to add</h3>"]
    if lv.value:
        v = lv.value
        out.append(
            f"<p>Margin-of-safety price {money(v.mos_price)}: IV {money(v.base)} × (1 − {pct(v.margin_of_safety)}), "
            f"moat {e(v.moat.value)}{', cyclical' if CYCLICAL_MOS in lv.notes else ''}.</p>"
        )
    if lv.add_zones:
        rows = [
            [
                f"{money(z.zone.bottom)}–{money(z.zone.top)}",
                pct(z.from_close, sign=True),
                pct(z.tranche),
                e(z.zone.strength.value),
                "yes" if z.needs_demand_sign else "no",
            ]
            for z in lv.add_zones
        ]
        out.append(table(["Add zone", "From close", "Tranche", "Strength", "Wait for a demand sign"], rows))
    else:
        out.append(f"<p>No add zone: {e(lv.no_add_reason)}</p>")
    t = lv.trend
    downtrend = {True: "yes", False: "no", None: "unknown"}[t.clear_downtrend]
    rows = [
        ["52-week high", f"{money(t.high_52w)} ({pct(t.from_52w_high, sign=True)})"],
        ["Clear downtrend", downtrend],
        *([f"SMA{k}", money(v)] for k, v in sorted(t.sma.items())),
    ]
    out.append(f'<h4>Trend</h4>{table(["Item", "Value"], rows, "kv")}<p class="small">{e(HEURISTIC)}</p>')
    return "".join(out)


def _quality(c: Card) -> str:
    out = []
    if c.quality:
        q = c.quality
        gates = [
            [f"<code>{e(n.value)}</code>", _status(g.status.value), money(g.value), e(g.rule)]
            for n, g in q.gates.items()
        ]
        out.append(f"<h3>Quality</h3>{table(['Gate', 'Status', 'Value', 'Rule'], gates)}")
        ranks = ", ".join(f"{n.value} {r.level.value}" for n, r in q.ranks.items())
        raised = [n.value for n, f in q.flags.items() if f.raised]
        out.append(f"<p>Ranks: {e(ranks)}. Earnings-quality flags raised: {e(', '.join(raised) or 'none')}.</p>")
        failed = [n.value for n, g in q.gates.items() if g.status is Status.FAIL]
        if failed:
            out.append(f'<p class="warn">Failed gates: {e(", ".join(failed))}.</p>')
    if c.fundamentals:
        out.append("<h4>Data flags</h4><ul>" + "".join(f"<li>{e(f)}</li>" for f in c.fundamentals.flags) + "</ul>")
    return "".join(out)


def _sources(c: Card) -> str:
    seen, items = set(), []
    groups = [
        c.inputs.sources if c.inputs else [],
        *(p.sources for p in (c.bear.points if c.bear else [])),
        c.fundamentals.sources if c.fundamentals else [],
    ]
    for s in (s for g in groups for s in g):
        if (key := (s.claim, str(s.url))) not in seen:
            seen.add(key)
            items.append(link(s))
    checked = len(c.findings)
    prov = (
        f"Provenance: {checked} numbers in the agent text, all matched or cited."
        if not c.unmatched
        else f"Provenance: {len(c.unmatched)} of {checked} numbers have no source: "
        + ", ".join(f"{f.file} {f.field} {f.text}" for f in c.unmatched)
        + "."
    )
    cls = "small" if not c.unmatched else "warn"
    return (
        f'<h3>Sources <span class="count">{len(items)}</span></h3><p class="{cls}">{e(prov)}</p>'
        f'<ul class="sources">{"".join(items)}</ul>'
    )


def _method() -> str:
    return """<section class="panel method"><h2>Method and assumptions</h2><ul>
<li>Data: SEC EDGAR company facts (latest fiscal year, not trailing twelve months) and Yahoo Finance daily prices.</li>
<li>The analyst agent picks the business type, the method, the growth scenarios, the discount rate, and the moat.
The engine computes every value. The final intrinsic value (IV) is the base value.</li>
<li>Discount rate defaults: 8%; 7% for a wide moat with high quality; 9–10% for weak or cyclical companies.
The user can set another rate.</li>
<li>Value exit: sell the position at or above the bull value. A price at the IV alone is not a sell signal.
A thesis-exit trigger is an exit at any price.</li>
<li>Add zones: support zones below IV × (1 − margin of safety): 15% for a wide moat, 30% otherwise.
At most 3 tranches of 1/3 each.</li>
<li>Cyclical companies use normalized P/E (the median net margin of 10 years) or, with losses in the cycle,
mean P/B. Their margin of safety is 30% for any moat.</li>
<li>Companies outside the method are stop-managed: a stop and a target, no add zones.
For a held stock, a close below the stop forces a new deep dive.</li>
<li>Review triggers (−20% from cost, −15% against SPY) force a new deep dive. They are not sell signals.</li>
</ul><p class="small">This report is decision support, not financial advice. The workflow never places orders.</p></section>"""


HEAD_JS = (
    "document.documentElement.classList.add('js');"
    "try{var t=localStorage.getItem('lsea-theme');if(t)document.documentElement.dataset.theme=t}catch(_){}"
)

CSS = """
:root{--page:#f6f8fa;--surface:#fff;--ink:#1f2328;--ink2:#59636e;--line:#d1d9e0;--hair:#e8ecf0;--accent:#0969da;
--band:#c8ddf8;--good:#0aac23;--critical:#dc3c3d;--serious:#f18a59;--neutral:#6e7781;--up:#1a7f37;--down:#cf222e;
--note:#fff8c5;--mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
--sans:system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--page:#0d1117;--surface:#151b23;--ink:#f0f6fc;
--ink2:#9198a1;--line:#3d444d;--hair:#262c36;--accent:#4493f8;--band:#1e3a5f;--up:#3fb950;--down:#f85149;
--note:#2d2610;color-scheme:dark}}
:root[data-theme="dark"]{--page:#0d1117;--surface:#151b23;--ink:#f0f6fc;--ink2:#9198a1;--line:#3d444d;--hair:#262c36;
--accent:#4493f8;--band:#1e3a5f;--up:#3fb950;--down:#f85149;--note:#2d2610;color-scheme:dark}
*{box-sizing:border-box}[hidden]{display:none!important}
body{margin:0;background:var(--page);color:var(--ink);font:14px/1.55 var(--sans);-webkit-text-size-adjust:100%}
.wrap{max-width:1240px;margin:0 auto;padding:0 16px}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
code{font:12.5px var(--mono);background:var(--hair);border-radius:4px;padding:1px 5px}
h1{margin:0;font-size:22px;font-weight:600;letter-spacing:-.01em}
h2{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.07em;color:var(--ink2);margin:0 0 10px}
h3{font-size:15px;font-weight:600;margin:18px 0 6px}h4{font-size:13px;font-weight:600;color:var(--ink2);margin:16px 0 4px}
p{margin:6px 0}ul{padding-left:20px;margin:6px 0}li{margin:3px 0}
.muted,.small{color:var(--ink2)}.small{font-size:12px}.warn{color:var(--down)}
.top{background:var(--surface);border-bottom:1px solid var(--line)}
.top-in{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;padding-top:18px;padding-bottom:14px}
.crumb{margin:0 0 4px;font:12px var(--mono);color:var(--ink2)}.meta{margin:4px 0 0;color:var(--ink2);font-size:13px}
.top-in>div{min-width:0}.top .scroll{display:inline-block;max-width:100%;margin:10px 0 0}
.scroll table.facts{min-width:0}table.facts th,table.facts td{white-space:nowrap}table.facts td{font:13px var(--mono)}
.icon-btn{flex:none;width:32px;height:32px;border:1px solid var(--line);border-radius:6px;background:var(--surface);
color:var(--ink);font-size:15px;cursor:pointer}
.toolbar{position:sticky;top:0;z-index:10;background:var(--page);border-bottom:1px solid var(--line)}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding-top:10px;padding-bottom:10px}
.search,select{font:13px var(--sans);color:var(--ink);background:var(--surface);border:1px solid var(--line);
border-radius:6px;padding:6px 10px;min-width:0}.search{flex:1 1 240px}
.search:focus,select:focus{outline:2px solid var(--accent);outline-offset:-1px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{display:inline-flex;align-items:center;gap:6px;font:12px var(--sans);color:var(--ink);background:var(--surface);
border:1px solid var(--line);border-radius:999px;padding:3px 10px;cursor:pointer}
.chip b{font:600 11px var(--mono);color:var(--ink2)}
.chip[aria-pressed="true"]{border-color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
.seg{display:inline-flex;border:1px solid var(--line);border-radius:6px;overflow:hidden}
.seg button{border:0;background:var(--surface);color:var(--ink);font:12px var(--sans);padding:5px 10px;cursor:pointer}
.seg button+button{border-left:1px solid var(--line)}.seg button[aria-pressed="true"]{background:var(--ink);color:var(--surface)}
.shown{margin-left:auto;font:12px var(--mono);color:var(--ink2)}
.ic-exit{color:var(--critical)}.ic-add{color:var(--good)}.ic-stop-managed{color:var(--serious)}
.ic-hold,.ic-wait,.ic-not-analyzed{color:var(--neutral)}i[class^="ic-"]{font-style:normal;font-size:10px}
.badge{display:inline-flex;align-items:center;gap:5px;font:600 11px var(--mono);letter-spacing:.02em;color:var(--ink);
background:var(--surface);border:1px solid var(--line);border-radius:4px;padding:1px 6px;white-space:nowrap}
.badge.exit{border-color:var(--critical)}.badge.add{border-color:var(--good)}.badge.stop-managed{border-color:var(--serious)}
main.wrap{padding-top:16px;padding-bottom:48px}
.legend{display:flex;flex-wrap:wrap;gap:4px 16px;font-size:12px;color:var(--ink2);margin:0 0 14px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.k{display:inline-block;width:16px;height:6px;border-radius:3px}.k.band{background:var(--band)}.k.zone{background:var(--good)}
.k.base,.k.stop{width:2px;height:12px;border-radius:1px;background:var(--accent)}.k.stop{background:var(--critical)}
.k.target{width:0;height:12px;border-radius:0;border-left:2px dashed var(--ink2)}
.k.price{width:10px;height:10px;border-radius:50%;background:var(--ink)}
.group{margin:0 0 28px}.count{font:500 11px var(--mono);color:var(--ink2);background:var(--hair);border-radius:999px;
padding:1px 7px;margin-left:4px;letter-spacing:0;text-transform:none}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(272px,1fr));gap:12px}
.empty{color:var(--ink2);font-size:13px}
.tile{display:flex;flex-direction:column;gap:6px;min-width:0;background:var(--surface);border:1px solid var(--line);
border-radius:8px;padding:14px;color:inherit;text-decoration:none;transition:border-color .12s,box-shadow .12s}
.tile:hover{border-color:var(--accent);box-shadow:0 1px 0 var(--accent);text-decoration:none}
.tile:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.tile-head{display:flex;align-items:center;gap:8px}.tile-head .badge{margin-left:auto}
.tk{font:600 15px var(--mono);letter-spacing:.01em}
.role{font:11px var(--mono);color:var(--ink2);border:1px solid var(--line);border-radius:4px;padding:0 5px}
.name{display:block;font-size:12px;color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.price{display:flex;align-items:baseline;gap:8px}.px{font:600 20px var(--mono);font-variant-numeric:tabular-nums}
.pl{font:12px var(--mono)}.pl.up{color:var(--up)}.pl.down{color:var(--down)}
.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin:2px 0 0;padding-top:8px;
border-top:1px solid var(--hair)}.stats dt{font-size:11px;color:var(--ink2)}
.stats dd{margin:0;font:13px var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap;overflow:hidden;
text-overflow:ellipsis}
.tile .reason{font-size:12.5px;color:var(--ink2);display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;
overflow:hidden}.flag{margin:0;font-size:12px;color:var(--down)}
.ruler{position:relative;height:46px;margin:2px 0}
.ruler::before{content:"";position:absolute;left:0;right:0;top:21px;height:2px;border-radius:1px;background:var(--hair)}
.m{position:absolute;top:19px;height:6px}.m::after{content:"";position:absolute;inset:-8px -5px}
.m.band{border-radius:3px;background:var(--band)}
.m.zone{min-width:3px;border-radius:3px;background:var(--good);box-shadow:0 0 0 2px var(--surface)}
.m.base,.m.stop,.m.target{top:14px;width:2px;height:16px;margin-left:-1px;border-radius:1px;background:var(--accent)}
.m.stop{background:var(--critical)}.m.target{width:0;border-radius:0;background:none;border-left:2px dashed var(--ink2)}
.m.price{top:17px;width:10px;height:10px;margin-left:-5px;border-radius:50%;background:var(--ink);
box-shadow:0 0 0 2px var(--surface)}
.lab{position:absolute;font:11px var(--mono);color:var(--ink2);white-space:nowrap;transform:translateX(-50%)}
.lab.top{top:0;color:var(--ink)}.lab.bottom{top:31px}.lab.l{transform:none}.lab.r{transform:translateX(-100%)}
.panel{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:14px 18px;margin:0 0 20px}
.changes{font-size:13px}.method ul{font-size:13px;color:var(--ink2)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:0 0 24px;margin:16px 0}
.card-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 20px;
border-bottom:1px solid var(--line);background:var(--surface)}
.card-head .title{display:flex;align-items:baseline;gap:8px;min-width:0}.card-head .tk{font-size:18px}
.card-head .name{font-size:13px}.head-r{display:flex;align-items:center;gap:8px}
.nav{display:inline-flex;gap:4px}.nav button{width:28px;height:28px;border:1px solid var(--line);border-radius:6px;
background:var(--surface);color:var(--ink);font:13px var(--mono);cursor:pointer}
.nav button:hover,.icon-btn:hover,.chip:hover{border-color:var(--accent)}
.card>.reason,.card>.meta,.card>.warn,.card>.ruler,.card>.legend,.pane{margin-left:20px;margin-right:20px}
.card>.reason{margin-top:14px;font-size:14px}.card>.meta{font:12px var(--mono);color:var(--ink2)}
.card>.ruler{margin-top:10px}
.tabs{display:flex;gap:2px;overflow-x:auto;border-bottom:1px solid var(--line);margin:10px 0 0;padding:0 14px}
.tabs button{flex:none;border:0;border-bottom:2px solid transparent;background:none;color:var(--ink2);font:13px var(--sans);
padding:8px 10px;cursor:pointer}
.tabs button[aria-selected="true"]{color:var(--ink);font-weight:600;border-bottom-color:var(--accent)}
.scroll{overflow-x:auto;border:1px solid var(--line);border-radius:6px;margin:8px 0}
table{border-collapse:collapse;width:100%;font-size:13px;font-variant-numeric:tabular-nums}
th,td{padding:6px 10px;text-align:left;vertical-align:top;border-bottom:1px solid var(--hair)}
tbody tr:last-child td{border-bottom:0}th{background:var(--page);color:var(--ink2);font-size:12px;font-weight:600}
.scroll table{min-width:520px}.scroll table.kv{min-width:0}table.kv td:first-child{color:var(--ink2);width:40%}
.st{font:12px var(--mono)}.st.triggered,.st.fail{color:var(--down);font-weight:600}.st.clear,.st.pass{color:var(--up)}
.sev{display:inline-flex;align-items:center;gap:6px;min-width:70px;font:600 11px var(--mono);text-transform:uppercase}
.sev::before{content:"";width:8px;height:8px;border-radius:2px;background:var(--neutral)}
.sev.high::before{background:var(--critical)}.sev.medium::before{background:var(--serious)}
.points li,.sources li{margin:6px 0}.sources{font-size:12.5px;color:var(--ink2);word-break:break-word}
#tip{position:fixed;z-index:50;pointer-events:none;background:var(--ink);color:var(--surface);font:12px var(--mono);
padding:4px 8px;border-radius:4px;white-space:nowrap}
#scrim{display:none}
html.js #details{position:fixed;top:0;right:0;bottom:0;z-index:30;width:min(880px,100%);overflow-y:auto;
background:var(--surface);border-left:1px solid var(--line);box-shadow:-16px 0 40px rgba(0,0,0,.14);
transform:translateX(100%);visibility:hidden;transition:transform .18s ease,visibility 0s .18s}
html.js .detail-open #details{transform:none;visibility:visible;transition:transform .18s ease}
html.js .detail-open #scrim{display:block;position:fixed;inset:0;z-index:25;background:rgba(13,17,23,.4)}
html.js body.detail-open{overflow:hidden}
html.js #details .card{display:none;margin:0;border:0;border-radius:0}html.js #details .card.open{display:block}
html.js .card-head{position:sticky;top:0;z-index:2}
html:not(.js) .toolbar,html:not(.js) .nav,html:not(.js) .tabs{display:none}
@media (max-width:640px){h1{font-size:19px}.top-in{padding-top:14px}.shown{margin-left:0}.toolbar{position:static}
.card-head{padding:12px 14px;flex-wrap:wrap}.card-head .name{display:none}
.card>.reason,.card>.meta,.card>.warn,.card>.ruler,.card>.legend,.pane{margin-left:14px;margin-right:14px}.tabs{padding:0 8px}}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
"""

JS = r"""
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const root = document.documentElement;
  const tiles = $$('.tile');
  const cards = new Map($$('#details .card').map((c) => [c.id, c]));
  const state = { action: '', role: '', q: '', sort: 'action' };
  let open = null;

  $('#theme').addEventListener('click', () => {
    const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    root.dataset.theme = dark ? 'light' : 'dark';
    try { localStorage.setItem('lsea-theme', root.dataset.theme); } catch (_) { /* no storage */ }
  });

  function compare(a, b) {
    const byTicker = a.dataset.ticker.localeCompare(b.dataset.ticker);
    if (state.sort === 'ticker') return byTicker;
    if (state.sort.startsWith('ptv')) {
      const pa = parseFloat(a.dataset.ptv), pb = parseFloat(b.dataset.ptv);
      if (isNaN(pa) !== isNaN(pb)) return isNaN(pa) ? 1 : -1;
      if (!isNaN(pa) && pa !== pb) return state.sort === 'ptv-asc' ? pa - pb : pb - pa;
      return byTicker;
    }
    return a.dataset.order - b.dataset.order || byTicker;
  }

  function apply() {
    let shown = 0;
    for (const t of tiles) {
      const ok = (!state.action || t.dataset.action === state.action)
        && (!state.role || t.dataset.role === state.role)
        && (!state.q || t.dataset.search.includes(state.q));
      t.hidden = !ok;
      shown += ok ? 1 : 0;
    }
    for (const group of $$('.group')) {
      const grid = $('.grid', group);
      const items = $$('.tile', grid).sort(compare);
      items.forEach((t) => grid.appendChild(t));
      $('.empty', group).hidden = items.some((t) => !t.hidden);
    }
    $('#shown').textContent = `${shown} of ${tiles.length} stocks`;
  }

  function press(attr, button) {
    $$(`[${attr}]`).forEach((b) => b.setAttribute('aria-pressed', String(b === button)));
  }
  $$('[data-filter-action]').forEach((b) => b.addEventListener('click', () => {
    state.action = b.dataset.filterAction; press('data-filter-action', b); apply();
  }));
  $$('[data-filter-role]').forEach((b) => b.addEventListener('click', () => {
    state.role = b.dataset.filterRole; press('data-filter-role', b); apply();
  }));
  $('#q').addEventListener('input', (ev) => { state.q = ev.target.value.trim().toLowerCase(); apply(); });
  $('#sort').addEventListener('change', (ev) => { state.sort = ev.target.value; apply(); });

  function selectTab(card, key) {
    $$('[data-tab]', card).forEach((b) => b.setAttribute('aria-selected', String(b.dataset.tab === key)));
    $$('.pane', card).forEach((p) => { p.hidden = p.dataset.pane !== key; });
  }

  function show(id) {
    if (open) open.classList.remove('open');
    open = cards.get(id) || null;
    document.body.classList.toggle('detail-open', Boolean(open));
    if (!open) return;
    const tab = $('[data-tab][aria-selected="true"]', open) || $('[data-tab]', open);
    if (tab) selectTab(open, tab.dataset.tab);
    open.classList.add('open');
    $('#details').scrollTop = 0;
    $('[data-close]', open).focus({ preventScroll: true });
  }

  function close() {
    // The tile of the card in view: after arrow steps, the user is there, not at the tile that opened the panel.
    const tile = open && tiles.find((t) => t.dataset.ticker === open.id);
    history.replaceState(null, '', location.pathname + location.search);
    show(null);
    if (tile) tile.focus();
  }

  function step(delta) {
    const ids = $$('.tile').filter((t) => !t.hidden).map((t) => t.dataset.ticker);
    // The hash, not open: open changes only when the hashchange event runs, after a quick second key.
    const i = open ? ids.indexOf(decodeURIComponent(location.hash.slice(1))) : -1;
    if (i < 0) return;
    location.hash = ids[(i + delta + ids.length) % ids.length];
  }

  window.addEventListener('hashchange', () => show(decodeURIComponent(location.hash.slice(1))));
  $('#scrim').addEventListener('click', close);
  document.addEventListener('click', (ev) => {
    if (ev.target.closest('[data-close]')) close();
    const s = ev.target.closest('[data-step]');
    if (s) step(Number(s.dataset.step));
    const tab = ev.target.closest('[data-tab]');
    if (tab) selectTab(tab.closest('.card'), tab.dataset.tab);
  });
  document.addEventListener('keydown', (ev) => {
    const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement && document.activeElement.tagName);
    if (ev.key === 'Escape' && open) close();
    else if (open && !typing && ev.key === 'ArrowRight') step(1);
    else if (open && !typing && ev.key === 'ArrowLeft') step(-1);
    else if (!open && !typing && ev.key === '/') { ev.preventDefault(); $('#q').focus(); }
  });

  const tip = $('#tip');
  document.addEventListener('mouseover', (ev) => {
    const m = ev.target.closest('[data-tip]');
    tip.hidden = !m;
    if (m) tip.textContent = m.dataset.tip;
  });
  document.addEventListener('mousemove', (ev) => {
    if (tip.hidden) return;
    tip.style.left = `${Math.min(ev.clientX + 12, innerWidth - tip.offsetWidth - 8)}px`;
    tip.style.top = `${ev.clientY + 14}px`;
  });

  for (const card of cards.values()) {
    const first = $('[data-tab]', card);
    if (first) selectTab(card, first.dataset.tab);
  }
  apply();
  if (location.hash) show(decodeURIComponent(location.hash.slice(1)));
})();
"""


def changes(cards: list[Card], old: list[Card]) -> list[str]:
    """What changed since the last run: new and gone stocks, actions, IV, method, moat, red team, add zones."""
    out = []
    by_ticker = {c.ticker: c for c in old}
    for c in cards:
        p, t = by_ticker.get(c.ticker), c.ticker
        if p is None:
            out.append(f"{t}: new in this run.")
            continue
        if (a0 := action(p)[0]) != (a1 := action(c)[0]):
            out.append(f"{t}: action {a0} → {a1}.")
        if p.analysis and c.analysis and p.analysis.base and c.analysis.base:
            b0, b1 = p.analysis.base, c.analysis.base
            change = (b1 - b0) / abs(b0)  # abs: a negative IV that rises is a rise
            if abs(change) >= 0.005:
                out.append(f"{t}: IV {money(b0)} → {money(b1)} ({pct(change, sign=True)}).")
        if p.inputs and c.inputs:
            m0, m1 = p.inputs.primary_method, c.inputs.primary_method
            if p.inputs.business_type != c.inputs.business_type or m0 != m1:
                out.append(
                    f"{t}: method {p.inputs.business_type.value} {m0.value if m0 else 'none'} → "
                    f"{c.inputs.business_type.value} {m1.value if m1 else 'none'}."
                )
            if p.inputs.moat != c.inputs.moat:
                out.append(f"{t}: moat {p.inputs.moat.value} → {c.inputs.moat.value}.")
        if p.bear and c.bear and p.bear.verdict != c.bear.verdict:
            v0, v1 = (x.verdict.value.replace("_", " ") for x in (p.bear, c.bear))
            out.append(f"{t}: red team {v0} → {v1}.")
        z0 = zones_text(p.levels) if p.levels else ""
        z1 = zones_text(c.levels) if c.levels else ""
        if z0 != z1:
            out.append(f"{t}: add zones {z0 or 'none'} → {z1 or 'none'}.")
    now = {c.ticker for c in cards}
    out += [f"{t}: not in this run." for t in by_ticker if t not in now]
    return out


def summary_text(cards: list[Card]) -> str:
    """A plain-text summary: two lines per stock. The skill shows it to the user as it is."""
    lines = [f"{'STOCK':<7}{'ACTION':<14}{'PRICE':>10}  {'IV BEAR/BASE/BULL':<28}{'VALUE EXIT':>12}  ADD ZONES"]
    for c in cards:
        label, reason = action(c)
        a, lv = c.analysis, c.levels
        iv = f"{money(a.bear)}/{money(a.base)}/{money(a.bull)}" if a and a.base is not None else "—"
        exit_ = (
            money(lv.value_exit.price)
            if lv and lv.value_exit
            else (f"stop {money(lv.trade.stop)}" if lv and lv.trade else "—")
        )
        zones = zones_text(lv) if lv and lv.add_zones else "none"
        lines.append(f"{c.ticker:<7}{label:<14}{money(lv.close) if lv else '—':>10}  {iv:<28}{exit_:>12}  {zones}")
        lines.append(f"{'':<7}{reason}")
    return "\n".join(lines)


def journal_rows(run: Path, cards: list[Card]) -> list[dict[str, str]]:
    """One journal row per stock: the levels and the action of this run."""
    rows = []
    for c in cards:
        a, lv = c.analysis, c.levels
        label, _ = action(c)

        def num(v: float | None) -> str:
            return "" if v is None else f"{v:.4f}"

        rows.append(
            {
                "run": run_label(run),
                "ticker": c.ticker,
                "role": c.role,
                "as_of": str(lv.as_of) if lv else "",
                "price": num(lv.close if lv else None),
                "bear": num(a.bear if a else None),
                "base": num(a.base if a else None),
                "bull": num(a.bull if a else None),
                "price_to_iv": num(a.price_to_value if a else None),
                "value_exit": num(lv.value_exit.price if lv and lv.value_exit else None),
                "mos_price": num(lv.value.mos_price if lv and lv.value else None),
                "add_zones": ";".join(f"{z.zone.bottom:.2f}-{z.zone.top:.2f}" for z in lv.add_zones) if lv else "",
                "mode": lv.mode.value if lv else "",
                "trade_stop": num(lv.trade.stop if lv and lv.trade else None),
                "action": label,
                "verdict": c.bear.verdict.value if c.bear else "",
                "unmatched": str(len(c.unmatched)),
            }
        )
    return rows


def write_journal(run: Path, cards: list[Card]) -> Path:
    """Write the journal of a run: one row per stock, in ticker order. Return its path."""
    path = journal_path(run)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=JOURNAL_FIELDS)
        w.writeheader()
        w.writerows(sorted(journal_rows(run, cards), key=lambda r: r["ticker"]))
    return path
