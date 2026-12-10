"""HTML report and journal for one run folder (plan P8)."""

import csv
import html
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from lsea.contract import (
    AnalystInputs,
    BearCase,
    Fundamentals,
    HoldingsSnapshot,
    Kind,
    Source,
    StockAnalysis,
    Verdict,
    sentences,
)
from lsea.levels import (
    BREAK_ATR,
    BREAK_CLOSES,
    CYCLICAL_MOS,
    FALL_YEARS,
    HEURISTIC,
    MAX_ADD_ZONES,
    MAX_RISK_ATR,
    MOS_OTHER,
    MOS_WIDE,
    REVIEW_DRAWDOWN,
    REVIEW_RELATIVE,
    TARGET_R,
    VOLATILITY_STOP_ATR,
    AddZone,
    LevelPlan,
    Mode,
    TriggerStatus,
)
from lsea.provenance import Finding, check
from lsea.quality import DEBT_TO_EBITDA_MAX, QualityReport, Status

TITLE = "Stock review"
REFUSED = "refused.txt"
DATA = "data"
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


def runs_root(run: Path) -> Path:
    """The runs/ folder of a run folder. A run folder is runs/data/<date>: a full run or a deep dive."""
    if run.parent.name != DATA:
        raise ValueError(f"{run} is not a run folder: use runs/{DATA}/<date>")
    return run.parent.parent


def artifact(run: Path, kind: str, suffix: str) -> Path:
    """The file of one kind for a run: runs/<kind>/<date><suffix>."""
    return runs_root(run) / kind / f"{run.name}{suffix}"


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
ROLE_NAMES = {"holding": "holding", "added": "watchlist", "stock": "stock"}
TABS = {"value": "Value", "exit": "Exit", "add": "Add", "thesis": "Thesis", "red": "Red team", "data": "Data"}


def slug(label: str) -> str:
    return label.lower().replace(" ", "-")


def icon(label: str) -> str:
    return f'<i class="ic-{slug(label)}" aria-hidden="true">{ICONS.get(label, "•")}</i>'


def badge(label: str) -> str:
    return f'<span class="badge {slug(label)}">{icon(label)}{e(label)}</span>'


@dataclass(frozen=True)
class Mark:
    """One mark on the value ruler. kind: zone (add zone), base (intrinsic value), exit, stop, target, or price."""

    kind: str
    low: float
    high: float
    tip: str


DRAW_ORDER = {"zone": 0, "exit": 0, "stop": 0, "base": 1, "target": 1, "price": 2}


def ruler_marks(card: Card) -> list[Mark]:
    """The marks of the value ruler: the levels that change the action, and the price."""
    lv, a = card.levels, card.analysis
    if lv is None:
        return []
    marks = [
        Mark("zone", z.zone.bottom, z.zone.top, f"Add zone {money(z.zone.bottom)}–{money(z.zone.top)}")
        for z in lv.add_zones
    ]
    if a and a.base is not None:
        marks.append(Mark("base", a.base, a.base, f"Intrinsic value {money(a.base)}"))
    if lv.value_exit:
        p = lv.value_exit.price
        marks.append(Mark("exit", p, p, f"Exit at or above {money(p)} (the bull value)"))
    if lv.trade:
        marks.append(Mark("stop", lv.trade.stop, lv.trade.stop, f"Stop {money(lv.trade.stop)}"))
        marks.append(Mark("target", lv.trade.target, lv.trade.target, f"Target {money(lv.trade.target)}"))
    marks.append(Mark("price", lv.close, lv.close, f"Now {money(lv.close)}"))
    return marks


def _ruler(card: Card) -> str:
    """The value ruler: a scale from the lowest to the highest level, with an 8% pad.

    Green: the add zones. Red: the exit area (at or above the value exit), or the area below the stop.
    Above the bar: the intrinsic value (IV) and the price. Below the bar: the add, exit, stop, and target levels.
    """
    marks = ruler_marks(card)
    if len(marks) < 2:  # the price alone tells nothing
        return ""
    lo, hi = min(m.low for m in marks), max(m.high for m in marks)
    pad = (hi - lo) * 0.08 or abs(hi) * 0.05 or 1.0
    lo, hi = lo - pad, hi + pad

    def x(v: float) -> float:
        return (v - lo) / (hi - lo) * 100

    def label(v: float, text: str, row: str, kind: str = "") -> str:
        side = " l" if x(v) < 14 else " r" if x(v) > 86 else ""
        return f'<span class="lab {row}{side} {kind}" style="left:{x(v):.2f}%">{e(text)}</span>'

    out = []
    for m in sorted(marks, key=lambda m: DRAW_ORDER[m.kind]):
        if m.kind == "exit":
            where = f"left:{x(m.low):.2f}%;right:0"
        elif m.kind == "stop":
            where = f"left:0;width:{x(m.low):.2f}%"
        elif m.high > m.low:
            where = f"left:{x(m.low):.2f}%;width:{x(m.high) - x(m.low):.2f}%"
        else:
            where = f"left:{x(m.low):.2f}%"
        out.append(f'<span class="m {m.kind}" style="{where}" data-tip="{e(m.tip)}"></span>')
    kinds = {m.kind: m for m in marks}
    if base := kinds.get("base"):
        out.append(label(base.low, f"IV {money(base.low)}", "t1", "iv"))
    out.append(label(kinds["price"].low, f"Now {money(kinds['price'].low)}", "t2"))
    if zones := [m for m in marks if m.kind == "zone"]:
        z0, z1 = min(m.low for m in zones), max(m.high for m in zones)
        out.append(label((z0 + z1) / 2, f"Add {money(z0)}–{money(z1)}", "b", "add"))
    if ex := kinds.get("exit"):
        out.append(label(ex.low, f"Exit ≥ {money(ex.low)}", "b", "exit"))
    if stop := kinds.get("stop"):
        out.append(label(stop.low, f"Stop {money(stop.low)}", "b", "exit"))
    if target := kinds.get("target"):
        out.append(label(target.low, f"Target {money(target.low)}", "b"))
    aria = ". ".join(m.tip for m in marks)
    iv = " has-iv" if base else ""
    return f'<div class="ruler{iv}" role="img" aria-label="{e(aria)}">{"".join(out)}</div>'


def _levels(card: Card) -> str:
    """The levels that change the action, each with its distance from the price now."""
    lv, a = card.levels, card.analysis
    if lv is None:
        return ""
    now = lv.close

    def away(v: float) -> str:
        return f"{v / now - 1:+.0%}"

    rows = []
    if a and a.base is not None:
        rows.append(("IV", money(a.base), away(a.base), "iv"))
    for z in sorted(lv.add_zones, key=lambda z: -z.zone.top):
        b, t = z.zone.bottom, z.zone.top
        # The distance to the near edge: how far the price must move to enter the zone.
        where = "in zone" if b <= now <= t else away(t if now > t else b)
        rows.append(("Add", f"{money(b)}–{money(t)}", where, "add"))
    if ve := lv.value_exit:
        rows.append(("Exit", money(ve.price), "reached" if ve.reached else away(ve.price), "exit"))
    if t := lv.trade:
        rows.append(("Stop", money(t.stop), away(t.stop), "exit"))
        rows.append(("Target", money(t.target), away(t.target), ""))
    if not rows:
        return ""
    body = "".join(f'<tr class="{k}"><th>{e(n)}</th><td>{e(v)}</td><td>{e(d)}</td></tr>' for n, v, d, k in rows)
    return (
        '<table class="lv"><thead><tr><th></th><th>Level</th><th>From now</th></tr></thead>'
        f"<tbody>{body}</tbody></table>"
    )


def render(run: Path, snap: HoldingsSnapshot | None, cards: list[Card], runs: list[str] | None = None) -> str:
    """The report as one offline HTML file: a stock grid with filters, and one detail card per stock.

    The code computes each number and each action. Agent text and source text go in as written, HTML-escaped.
    runs: the review dates of the site, newest first. The header then has a date menu that opens <date>.html.
    """
    rows = [(c, *action(c)) for c in cards]
    holdings = [r for r in rows if r[0].role != "added"]
    added = [r for r in rows if r[0].role == "added"]
    parts = [
        _top(run, runs),
        _method(),
        _toolbar(rows, bool(added)),
        '<main class="wrap">',
        _grid("Holdings", holdings, "US stocks that you own in your IBKR account.")
        if snap
        else _grid("Stocks", holdings, "Stocks that you analyzed with /stock-deep-dive."),
    ]
    if added:
        parts.append(_grid("Watchlist", added, "Stocks that you named for this review. You do not own them."))
    parts += [
        "</main>",
        '<div id="scrim"></div><section id="details" aria-label="Stock details">',
        *(_card(c, label, reason) for c, label, reason in rows),
        '</section><div id="tip" role="tooltip" hidden></div>',
    ]
    body = "\n".join(parts)
    return (
        f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{TITLE} · {e(run.name)}</title>\n<script>{HEAD_JS}</script>\n<style>{CSS}</style>\n</head>\n"
        f"<body>\n{body}\n<script>{JS}</script>\n</body>\n</html>\n"
    )


def render_index(latest: str) -> str:
    """The index page of the site: it opens the page of the newest review, with the same #ticker."""
    page = f"{e(latest)}.html"
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f'<title>{TITLE}</title>\n<meta http-equiv="refresh" content="0; url={page}">\n'
        f"<script>location.replace('{page}' + location.hash)</script>\n</head>\n"
        f'<body><p><a href="{page}">Latest review: {e(latest)}</a></p></body>\n</html>\n'
    )


def _top(run: Path, runs: list[str] | None = None) -> str:
    """The title, the review date, and 2 buttons: the method panel and the theme.

    A full review gets the holdings, the research, and the prices on that day.
    The grid titles and the toolbar show the stock counts.
    With runs (the site), the date is a menu of the review dates. Without JS, the date shows as text.
    """
    date = e(run.name)
    if runs:
        options = "".join(f'<option value="{e(r)}"{" selected" * (r == run.name)}>{e(r)}</option>' for r in runs)
        date = f'<span class="run-date">{date}</span><select id="run" aria-label="Review date">{options}</select>'
    return (
        '<header class="top"><div class="wrap top-in">'
        f'<h1>{TITLE} <span class="when">Review date {date}</span></h1><span class="top-r">'
        '<button id="method-btn" class="icon-btn" type="button" popovertarget="method" '
        'aria-label="Method and assumptions" title="Method and assumptions">!</button>'
        '<button id="theme" class="icon-btn" type="button" aria-label="Switch between light and dark">◐</button>'
        "</span></div></header>"
    )


def _toolbar(rows: list[tuple[Card, str, str]], has_added: bool) -> str:
    """One row: the search, the action and holdings/watchlist filters, a button that clears both, and the sort."""
    counts = Counter(label for _, label, _ in rows)
    actions = f'<option value="">Action: all ({len(rows)})</option>' + "".join(
        f'<option value="{e(a)}">Action: {ICONS.get(a, "•")} {e(a)} ({counts[a]})</option>'
        for a in ACTION_ORDER
        if counts[a]
    )
    roles = ""
    if has_added:
        roles = (
            '<select id="role" aria-label="Show"><option value="">Show: all stocks</option>'
            '<option value="holding">Show: holdings</option><option value="added">Show: watchlist</option></select>'
        )
    return (
        '<div class="toolbar"><div class="wrap bar">'
        '<input id="q" class="search" type="search" placeholder="Search: ticker, name, or method   ( / )" '
        'aria-label="Search stocks" autocomplete="off">'
        f'<select id="action" aria-label="Action">{actions}</select>{roles}'
        '<button type="button" id="clear" class="clear" disabled>Clear filters</button>'
        '<select id="sort" aria-label="Sort"><option value="action">Sort: action</option>'
        '<option value="ticker">Sort: ticker</option></select>'
        "</div></div>"
    )


def _grid(title: str, rows: list[tuple[Card, str, str]], note: str = "") -> str:
    tiles = "".join(_tile(c, label) for c, label, _ in rows)
    return (
        f'<section class="group"><h2>{e(title)} <span class="count">{len(rows)}</span></h2>'
        + (f'<p class="small">{e(note)}</p>' if note else "")
        + f'<div class="grid">{tiles}</div><p class="empty" hidden>No stock matches the filters.</p></section>'
    )


def _tile(c: Card, label: str) -> str:
    """A quick view: the action and the value ruler. The card has the reason, the cost, and the details."""
    q, inp = c.quality, c.inputs
    method = inp.primary_method.value if inp and inp.primary_method else ""
    search = " ".join([c.ticker, q.name if q else "", inp.business_type.value if inp else "", method]).lower()
    return (
        f'<a href="#{e(c.ticker)}" class="tile" data-ticker="{e(c.ticker)}" data-role="{e(c.role)}" '
        f'data-action="{e(label)}" data-order="{ACTION_ORDER.index(label)}" '
        f'data-search="{e(search)}">'
        f'<span class="tile-head"><span class="tk">{e(c.ticker)}</span>'
        f'<span class="name">{e(q.name) if q else ""}</span>{badge(label)}</span>{_ruler(c)}{_levels(c)}</a>'
    )


def bullets(items: list[str], cls: str = "") -> str:
    """A bulleted list of texts, HTML-escaped. A code note gives one bullet per sentence: bullets(sentences(note))."""
    attr = f' class="{cls}"' if cls else ""
    return f"<ul{attr}>" + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>"


def _card(c: Card, label: str, reason: str) -> str:
    name = f'<span class="name">{e(c.quality.name)}</span>' if c.quality else ""
    head = (
        f'<header class="card-head"><div class="title"><span class="tk">{e(c.ticker)}</span>{name}'
        f'<span class="role">{ROLE_NAMES[c.role]}</span></div><div class="head-r">{badge(label)}<span class="nav">'
        '<button type="button" data-step="-1" aria-label="Previous stock" title="Previous (←)">←</button>'
        '<button type="button" data-step="1" aria-label="Next stock" title="Next (→)">→</button>'
        '<button type="button" data-close aria-label="Close" title="Close (Esc)">✕</button></span></div></header>'
    )
    if c.problem and c.levels is None:  # no chart: the reason is the only text, for example why it is not analyzed
        return f'<section class="card" id="{e(c.ticker)}">{head}<p class="reason">{e(reason)}</p></section>'
    out = [head]
    if c.problem:
        out.append(f'<p class="warn">{e(c.problem)}</p>')
    lv, a, inp = c.levels, c.analysis, c.inputs
    if lv:
        out += [_ruler(c), _levels(c)]
    panes = []
    if a and inp:
        panes.append(("value", _value(a, inp)))
    if lv:
        panes += [("exit", _exit(lv, inp)), ("add", _add(lv))]
    if inp:
        cats = "".join(f'<li>{e(x.event)} <span class="muted">({e(x.expected)})</span></li>' for x in inp.catalysts)
        issues = ""
        if inp.share_issues is not None:  # None: a file from before the field
            none = '<p class="small">None found in the 10-Q, the 8-Ks, and the 424B and S-3 filings.</p>'
            issues = f"<h4>Planned share issues</h4>{bullets(inp.share_issues) if inp.share_issues else none}"
        panes.append(("thesis", f"<h3>Thesis</h3>{bullets(inp.variant_view)}<h4>Catalysts</h4><ul>{cats}</ul>{issues}"))
    if c.bear:
        pts = "".join(
            f'<li><span class="sev {p.severity.value}">{e(p.severity.value)}</span> <b>{e(p.claim)}</b>'
            f"{bullets(p.evidence) if p.evidence else ''}</li>"
            for p in c.bear.points
        )
        verdict = c.bear.verdict.value.replace("_", " ")
        panes.append(
            (
                "red",
                f'<h3>Red team: {e(verdict)}</h3>{bullets(c.bear.summary)}<h4>Points</h4><ul class="points">{pts}</ul>',
            )
        )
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
            money(s.value) + (bullets(sentences(s.note), "small") if s.note else ""),
        ]
        for s in a.secondary
    ]
    notes = f"<h4>Engine notes</h4>{bullets([s for n in a.notes for s in sentences(n)])}" if a.notes else ""
    return (
        f"<h3>Intrinsic value</h3>{table(['Item', 'Value'], rows, 'kv')}{notes}"
        f"<h4>Method reason</h4>{bullets(inp.method_reason)}"
    )


def _exit(lv: LevelPlan, inp: AnalystInputs | None) -> str:
    out = ["<h3>When to exit</h3>"]
    if lv.value_exit:
        x = lv.value_exit
        state = "reached" if x.reached else f"{pct(x.from_close, sign=True)} from the close"
        out.append(f"<p><b>Value exit: {money(x.price)}</b> ({e(state)}).</p>{bullets(sentences(x.note))}")
    if lv.trade:
        t = lv.trade
        out.append(
            f"<p><b>Stop-managed:</b> {e(_trade_text(lv))} Risk {t.risk_atr:.2f} × ATR.</p>"
            f"{bullets(sentences(t.note), 'small')}"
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


METHOD = [
    (
        "Where the numbers come from",
        [
            (
                "Company financials: the SEC filings. Sales, profit, and cash flow cover the last 12 months, "
                "from the 10-K and later 10-Qs."
            ),
            "Prices: the daily closing prices from Yahoo Finance.",
            "Your holdings and your average cost: your IBKR account. The workflow only reads it.",
            "Only US stocks get an analysis. ETFs and non-US stocks do not.",
        ],
    ),
    (
        "Intrinsic value (IV)",
        [
            "The IV is an estimate of what one share of the business is worth.",
            (
                "An AI analyst writes 3 growth cases: bear (bad), base (expected), and bull (good). "
                "The code calculates the value of each case. The IV is the base case."
            ),
            (
                "The discount rate is the yearly return that you ask for. It is 8% by default, 7% for strong and "
                "steady companies, and 9–10% for weak or cyclical companies. You can set another rate."
            ),
        ],
    ),
    (
        "When to add (ADD)",
        [
            (
                f"Only well below the IV: {MOS_WIDE:.0%} below it for a wide moat (a strong, lasting edge), "
                f"{MOS_OTHER:.0%} for other companies. This buffer is the margin of safety."
            ),
            "Only in a support zone: a price range where buyers stopped a fall before.",
            f"In up to {MAX_ADD_ZONES} equal parts, one for each zone.",
        ],
    ),
    (
        "When to sell (EXIT)",
        [
            "The price reaches the bull value: the stock is expensive.",
            (
                "The story breaks. Then sell at any price. Each of these facts breaks it:",
                [
                    f"The sales and the cash flow fall for {FALL_YEARS} years in a row.",
                    f"The debt is more than {DEBT_TO_EBITDA_MAX:g} years of operating profit (EBITDA).",
                    "The analyst lowers the moat.",
                    "The red team finds the thesis broken.",
                ],
            ),
            "A price at the IV is not a reason to sell.",
        ],
    ),
    (
        "Special cases",
        [
            (
                "Cyclical companies: their profits rise and fall with the economy. The value uses the typical profit "
                f"margin of 10 years, or the book value. The margin of safety is {MOS_OTHER:.0%}."
            ),
            (
                "Companies that the method cannot value (STOP-MANAGED): no IV. A stop price limits the loss, "
                f"and a target at {TARGET_R:g} × the risk takes the profit."
            ),
        ],
    ),
    (
        "Review alerts (not sell signals)",
        [
            f"The price is {REVIEW_DRAWDOWN:.0%} below your cost.",
            f"The stock is {REVIEW_RELATIVE:.0%} behind the S&P 500 (SPY) over 12 months, or since you bought it.",
            "A STOP-MANAGED holding closes below the stop of your last review.",
        ],
    ),
]


def _method_item(item: str | tuple[str, list[str]]) -> str:
    """One bullet of the Method panel. A (text, items) pair gives a bullet with a sub-list."""
    if isinstance(item, str):
        return f"<li>{e(item)}</li>"
    text, sub = item
    return f"<li>{e(text)}{bullets(sub)}</li>"


def _method() -> str:
    """How the report works, in plain words. A popover: the ! button in the header opens it.

    The browser closes it on Escape or on a click outside it, also without JS.
    """
    blocks = "".join(
        f"<section><h3>{e(title)}</h3><ul>{''.join(_method_item(x) for x in items)}</ul></section>"
        for title, items in METHOD
    )
    return (
        '<div id="method" popover role="dialog" aria-labelledby="method-h">'
        '<div class="method-head"><h2 id="method-h">Method and assumptions</h2>'
        '<button type="button" class="icon-btn" popovertarget="method" popovertargetaction="hide" '
        'aria-label="Close" title="Close (Esc)">✕</button></div>'
        '<p class="small">How the report gets its numbers and actions.</p>'
        f'<div class="method-grid">{blocks}</div></div>'
    )


HEAD_JS = (
    "document.documentElement.classList.add('js');"
    "try{var t=localStorage.getItem('lsea-theme');if(t)document.documentElement.dataset.theme=t}catch(_){}"
)

CSS = """
:root{--page:#f6f8fa;--surface:#fff;--ink:#1f2328;--ink2:#59636e;--line:#d1d9e0;--hair:#e8ecf0;--accent:#0969da;
--good:#0aac23;--critical:#dc3c3d;--serious:#f18a59;--neutral:#6e7781;--up:#1a7f37;--down:#cf222e;
--note:#fff8c5;--mono:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,"Liberation Mono",monospace;
--sans:system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--page:#0d1117;--surface:#151b23;--ink:#f0f6fc;
--ink2:#9198a1;--line:#3d444d;--hair:#262c36;--accent:#4493f8;--up:#3fb950;--down:#f85149;
--note:#2d2610;color-scheme:dark}}
:root[data-theme="dark"]{--page:#0d1117;--surface:#151b23;--ink:#f0f6fc;--ink2:#9198a1;--line:#3d444d;--hair:#262c36;
--accent:#4493f8;--up:#3fb950;--down:#f85149;--note:#2d2610;color-scheme:dark}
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
.top-in{display:flex;justify-content:space-between;align-items:center;gap:16px;padding-top:14px;padding-bottom:14px}
.when{margin-left:10px;font:400 13px var(--mono);color:var(--ink2);white-space:nowrap}
#run{margin-left:4px;padding:3px 6px;font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--line);
border-radius:6px;cursor:pointer}#run:hover{border-color:var(--accent)}
html.js .run-date,html:not(.js) #run{display:none}
.icon-btn{flex:none;width:32px;height:32px;border:1px solid var(--line);border-radius:6px;background:var(--surface);
color:var(--ink);font-size:15px;cursor:pointer}.top-r{display:flex;gap:8px}#method-btn{font-weight:700}
.toolbar{position:sticky;top:0;z-index:10;background:var(--page);border-bottom:1px solid var(--line)}
.bar{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding-top:10px;padding-bottom:10px}
.search,select,.clear{font:13px var(--sans);color:var(--ink);background:var(--surface);border:1px solid var(--line);
border-radius:6px;padding:6px 10px;min-width:0}.search{flex:1 1 240px}
.clear{cursor:pointer}.clear:disabled{color:var(--ink2);opacity:.6;cursor:default}
.search:focus,select:focus,.clear:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
.ic-exit{color:var(--critical)}.ic-add{color:var(--good)}.ic-stop-managed{color:var(--serious)}
.ic-hold,.ic-wait,.ic-not-analyzed{color:var(--neutral)}i[class^="ic-"]{font-style:normal;font-size:10px}
.badge{display:inline-flex;align-items:center;gap:5px;font:600 11px var(--mono);letter-spacing:.02em;color:var(--ink);
background:var(--surface);border:1px solid var(--line);border-radius:4px;padding:1px 6px;white-space:nowrap}
.badge.exit{border-color:var(--critical)}.badge.add{border-color:var(--good)}.badge.stop-managed{border-color:var(--serious)}
main.wrap{padding-top:16px;padding-bottom:48px}
.group{margin:0 0 28px}.count{font:500 11px var(--mono);color:var(--ink2);background:var(--hair);border-radius:999px;
padding:1px 7px;margin-left:4px;letter-spacing:0;text-transform:none}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(272px,1fr));gap:12px}
.empty{color:var(--ink2);font-size:13px}
.tile{display:flex;flex-direction:column;gap:6px;min-width:0;background:var(--surface);border:1px solid var(--line);
border-radius:8px;padding:14px;color:inherit;text-decoration:none;transition:border-color .12s,box-shadow .12s}
.tile:hover{border-color:var(--accent);box-shadow:0 1px 0 var(--accent);text-decoration:none}
.tile:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.tile-head{display:flex;align-items:baseline;gap:8px}.tile-head .name{flex:1;min-width:0}
.tk{font:600 15px var(--mono);letter-spacing:.01em}
.role{font:11px var(--mono);color:var(--ink2);border:1px solid var(--line);border-radius:4px;padding:0 5px}
.name{display:block;font-size:12px;color:var(--ink2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ruler{--y:0px;position:relative;height:calc(52px + var(--y));margin:6px 0 0}.ruler.has-iv{--y:15px}
.ruler::before{content:"";position:absolute;left:0;right:0;top:calc(22px + var(--y));height:4px;border-radius:2px;
background:var(--hair)}
.m{position:absolute;top:calc(20px + var(--y));height:8px;border-radius:4px}.m::after{content:"";position:absolute;inset:-8px -5px}
.m.zone{min-width:12px;background:var(--good)}
.m.exit,.m.stop{background:color-mix(in srgb,var(--critical) 35%,transparent)}
.m.base,.m.target{top:calc(15px + var(--y));width:2px;height:18px;margin-left:-1px;border-radius:1px;background:var(--accent)}
.m.target{background:var(--ink)}
.m.price{top:calc(18px + var(--y));width:12px;height:12px;margin-left:-6px;border-radius:50%;background:var(--ink);
box-shadow:0 0 0 2px var(--surface),0 0 0 3px var(--ink)}
.lab{position:absolute;font:11px var(--mono);color:var(--ink2);white-space:nowrap;transform:translateX(-50%)}
.lab.t1{top:0}.lab.t2{top:var(--y);color:var(--ink);font-weight:600}.lab.b{top:calc(36px + var(--y))}
.lab.l{transform:none}.lab.r{transform:translateX(-100%)}.lab.iv{color:var(--accent)}.lab.add{color:var(--good)}.lab.exit{color:var(--critical)}
table.lv{width:100%;border-collapse:collapse;font:12px var(--mono);margin:6px 0 0}
table.lv th,table.lv td{padding:3px 4px;text-align:right;border:0;border-top:1px solid var(--hair);background:none;
white-space:nowrap}
table.lv td:last-child{white-space:normal}table.lv th:first-child,table.lv td:first-child{padding-left:0}
table.lv th:last-child,table.lv td:last-child{padding-right:0}
table.lv thead th{font:11px var(--sans);color:var(--ink2);border-top:0}
table.lv tbody th{text-align:left;font:600 12px var(--sans)}
table.lv tr.iv th,table.lv tr.iv td:last-child{color:var(--accent)}
table.lv tr.add th,table.lv tr.add td:last-child{color:var(--good)}
table.lv tr.exit th,table.lv tr.exit td:last-child{color:var(--critical)}
.card>table.lv{width:min(420px,calc(100% - 40px))}
#method{width:min(960px,calc(100% - 32px));max-height:calc(100% - 64px);margin:auto;padding:16px 22px 22px;
overflow:auto;background:var(--surface);color:var(--ink);border:1px solid var(--line);border-radius:8px;
box-shadow:0 8px 30px rgba(0,0,0,.25)}
#method::backdrop{background:rgba(13,17,23,.4)}
.method-head{display:flex;align-items:center;justify-content:space-between;gap:12px}.method-head h2{margin:0}
.method-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:4px 28px;margin-top:4px}
#method h3{font-size:14px;margin:12px 0 4px}#method ul{font-size:13px;margin:0}
.card{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:0 0 24px;margin:16px 0}
.card-head{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px 20px;
border-bottom:1px solid var(--line);background:var(--surface)}
.card-head .title{display:flex;align-items:baseline;gap:8px;min-width:0}.card-head .tk{font-size:18px}
.card-head .name{font-size:13px}.head-r{display:flex;align-items:center;gap:8px}
.nav{display:inline-flex;gap:4px}.nav button{width:28px;height:28px;border:1px solid var(--line);border-radius:6px;
background:var(--surface);color:var(--ink);font:13px var(--mono);cursor:pointer}
.nav button:hover,.icon-btn:hover{border-color:var(--accent)}
.card>.reason,.card>.warn,.card>.ruler,.card>.lv,.pane{margin-left:20px;margin-right:20px}
.card>.reason{margin-top:14px;font-size:14px}.card>.ruler{margin-top:16px}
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
.points{list-style:none;padding-left:0}.points>li{display:grid;grid-template-columns:76px 1fr;align-items:baseline}.points>li>ul{grid-column:2;margin:2px 0 8px;padding-left:18px}.points>li,.sources li{margin:6px 0}td ul.small{margin:2px 0 0;padding-left:16px}.sources{font-size:12.5px;color:var(--ink2);word-break:break-word}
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
@media (max-width:640px){.points>li>ul{grid-column:1/-1}h1{font-size:19px}.toolbar{position:static}
.card-head{padding:12px 14px;flex-wrap:wrap}.card-head .name{display:none}
.card>.reason,.card>.warn,.card>.ruler,.card>.lv,.pane{margin-left:14px;margin-right:14px}.card>table.lv{width:calc(100% - 28px)}.tabs{padding:0 8px}}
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

  // A focused tile above the view scrolls to the top edge. Keep it below the sticky toolbar, which can wrap.
  const bar = $('.toolbar');
  function padTop() {
    const sticky = getComputedStyle(bar).position === 'sticky';
    root.style.scrollPaddingTop = sticky ? `${bar.offsetHeight + 12}px` : '';
  }
  padTop();
  window.addEventListener('resize', padTop);

  // The date menu of the site: open the page of that review, with the same stock card open.
  $('#run')?.addEventListener('change', (ev) => { location.href = `${ev.target.value}.html${location.hash}`; });

  $('#theme').addEventListener('click', () => {
    const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    root.dataset.theme = dark ? 'light' : 'dark';
    try { localStorage.setItem('lsea-theme', root.dataset.theme); } catch (_) { /* no storage */ }
  });

  function compare(a, b) {
    const byTicker = a.dataset.ticker.localeCompare(b.dataset.ticker);
    if (state.sort === 'ticker') return byTicker;
    return a.dataset.order - b.dataset.order || byTicker;
  }

  function apply() {
    for (const t of tiles) {
      t.hidden = !((!state.action || t.dataset.action === state.action)
        && (!state.role || t.dataset.role === state.role)
        && (!state.q || t.dataset.search.includes(state.q)));
    }
    for (const group of $$('.group')) {
      const grid = $('.grid', group);
      const items = $$('.tile', grid).sort(compare);
      items.forEach((t) => grid.appendChild(t));
      const shown = items.filter((t) => !t.hidden).length;
      $('.count', group).textContent = shown;  // the group title counts the stocks that the filters show
      $('.empty', group).hidden = shown > 0;
    }
    $('#clear').disabled = !state.action && !state.role;
  }

  $('#action').addEventListener('change', (ev) => { state.action = ev.target.value; apply(); });
  $('#role')?.addEventListener('change', (ev) => { state.role = ev.target.value; apply(); });
  $('#clear').addEventListener('click', () => {
    state.action = state.role = '';
    for (const menu of $$('#action, #role')) menu.value = '';
    apply();
  });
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
                "run": run.name,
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
