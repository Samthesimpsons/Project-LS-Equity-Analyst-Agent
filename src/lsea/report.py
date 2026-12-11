"""HTML report for one run folder."""

import html
import re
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
    MOS_MAX,
    MOS_MIN,
    REVIEW_DRAWDOWN,
    REVIEW_RELATIVE,
    TARGET_R,
    VOLATILITY_STOP_ATR,
    AddZone,
    LevelPlan,
    Mode,
    TriggerStatus,
)
from lsea.peers import METRICS, PeerRow, PeerTable
from lsea.provenance import Finding, check
from lsea.quality import DEBT_TO_EBITDA_MAX, QualityReport, RankName, Status
from lsea.regime import BALANCE_DAYS, QUADRANTS, Regime
from lsea.valuation import MEAN_YEARS, Method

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
OPTIONAL_FILES = {"peers": PeerTable}  # a run from before the peer table has none


@dataclass
class Card:
    """Everything the report knows about one stock.

    role: "holding", "added", or "stock" (a run without holdings.json).
    problem: why the stock has no full analysis. previous: the same stock in the last run.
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
    peers: PeerTable | None = None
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


def load_run(run: Path, previous: list[Card] | None = None) -> tuple[HoldingsSnapshot | None, list[Card]]:
    """The holdings snapshot (if any), one card per US stock holding, and one card per added stock.

    A run folder holds holdings.json (the IBKR snapshot) and one stock folder per ticker.
    A stock folder that is not a US stock holding is an added stock.
    A stock folder has fundamentals.json, or refused.txt with the error of `lsea fundamentals`.
    previous: the cards of the last run. They set Card.previous.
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
    for name, model in (FILES | OPTIONAL_FILES).items():
        path = folder / f"{name}.json"
        if not path.exists():
            if name in FILES:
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
RETURN_NAMES = {"roic": "ROIC", "incremental_roic": "Incremental ROIC, 5 years"}


def _moat_downgrade(card: Card) -> str:
    """The moat_downgrade thesis-exit trigger: the moat is lower than in the last run."""
    p = card.previous
    if p and p.inputs and card.inputs and MOAT_RANK[card.inputs.moat.value] < MOAT_RANK[p.inputs.moat.value]:
        return f"moat {p.inputs.moat.value} → {card.inputs.moat.value} since the last run"
    return ""


def _stop_break(card: Card) -> str:
    """For a held stock, a close below the trade stop of the last run forces a review."""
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

    A thesis-exit trigger or a broken thesis is an exit at any price.
    A stock that is not held gets WAIT in place of EXIT or HOLD.
    A fired review trigger adds a note, not an action. A review is not a sell signal.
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


PLAIN_WORD = re.compile(r"[a-z]+(?:-[a-z]+)*")


def cap(text: str) -> str:
    """The text with a capital first letter when its first word is a plain lowercase word.

    A code name, a file name, or a brand name keeps its case, for example eps_growth, quality.json, or iPhone.
    """
    words = text.split(maxsplit=1)
    return text[0].upper() + text[1:] if words and PLAIN_WORD.fullmatch(words[0].rstrip(",.:;)")) else text


def link(source: Source) -> str:
    url = str(source.url)
    target = f'<a href="{e(url)}">{e(url)}</a>' if url.startswith(("https://", "http://")) else e(url)
    return f"<li>{e(cap(source.claim))} — {target} (accessed {e(source.accessed)})</li>"


def table(head: list[str], rows: list[list[str]], cls: str = "") -> str:
    """A table. Cells are HTML already: the caller escapes text. A cell that starts with a plain word gets a capital."""
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{cap(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


ACTION_ORDER = ["EXIT", "ADD", "STOP-MANAGED", "HOLD", "WAIT", "NOT ANALYZED"]
ICONS = {"EXIT": "▼", "ADD": "▲", "STOP-MANAGED": "◆", "HOLD": "●", "WAIT": "○", "NOT ANALYZED": "✕"}
ROLE_NAMES = {"holding": "Holding", "added": "Watchlist", "stock": "Stock"}
TABS = {
    "value": "Value",
    "peers": "Peers",
    "exit": "Exit",
    "add": "Add",
    "thesis": "Thesis",
    "red": "Red team",
    "data": "Data",
}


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
    body = "".join(f'<tr class="{k}"><th>{e(n)}</th><td>{e(v)}</td><td>{e(cap(d))}</td></tr>' for n, v, d, k in rows)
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
        _panel(
            "method", "Method and assumptions", "How the report gets its numbers and actions, and its limits.", METHOD
        ),
        _panel("safety", "Safety guardrails", "How the workflow keeps your account and your data safe.", SAFETY),
        _toolbar(rows, bool(added)),
        '<main class="wrap">',
        _regime(run),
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
        f"<title>{TITLE} · {e(run.name)}</title>\n<script>{HEAD_JS}</script>\n<style>\n{CSS}</style>\n</head>\n"
        f"<body>\n{body}\n<script>\n{JS}</script>\n</body>\n</html>\n"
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
    """The title, the review date, and 3 buttons: the method panel, the safety panel, and the theme.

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
        '<button id="safety-btn" class="icon-btn" type="button" popovertarget="safety" '
        f'aria-label="Safety guardrails" title="Safety guardrails">{SHIELD}</button>'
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


def _regime(run: Path) -> str:
    """The Fed quadrant of regime.json in the run folder, or nothing without the file. No action uses it."""
    path = run / "regime.json"
    if not path.exists():
        return ""
    r = Regime.model_validate_json(path.read_text())
    move = (
        f"last move {r.last_move:+.2f} points on {r.last_move_date}"
        if r.last_move is not None
        else "no move in the data"
    )
    change = f"{r.balance_change:+.2%} in {BALANCE_DAYS // 7} weeks" if r.balance_change is not None else "no change"
    rows = [
        [f"<b>{q}</b>", e(x.liquidity), e(x.max_invested), e(x.archetype), e(x.focus)]
        for q, x in QUADRANTS.items()
        if q in r.quadrants
    ]
    head = ["Quadrant", "Liquidity", "Most to invest", "Preferred stock type", "Market focus"]
    flat = (
        '<p class="small">A flat direction fits more than one quadrant, so the panel shows each of them.</p>'
        if len(r.quadrants) > 1
        else ""
    )
    return (
        '<aside class="regime"><details><summary>'
        f"<h2>Fed regime</h2> <b>{' or '.join(r.quadrants)}</b>: policy rate {r.rate:.2f}% on {r.rate_date}, "
        f"{r.rate_direction} ({move}). Fed balance sheet ${r.balance / 1e6:.2f} trillion, "
        f"{r.balance_direction} ({change}).</summary>"
        '<p class="small">Information only. No action in this report uses it. '
        "The quadrants follow Defiant Gatekeeper (worklog/stock-analysis-notes.md §4.3).</p>"
        f'{table(head, rows)}{flat}<ul class="small">{"".join(link(s) for s in r.sources)}</ul>'
        "</details></aside>"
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
    return f"<ul{attr}>" + "".join(f"<li>{e(cap(x))}</li>" for x in items) + "</ul>"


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
        panes.append(("value", _value(a, inp, c.quality)))
    if c.peers:
        panes.append(("peers", _peers(c.peers)))
    if lv:
        panes += [("exit", _exit(lv, inp)), ("add", _add(lv))]
    if inp:
        cats = "".join(
            f'<li>{e(cap(x.event))} <span class="muted">({e(x.expected)})</span></li>' for x in inp.catalysts
        )
        issues = ""
        if inp.share_issues is not None:  # None: a file from before the field
            none = '<p class="small">None found in the 10-Q, the 8-Ks, and the 424B and S-3 filings.</p>'
            issues = f"<h4>Planned share issues</h4>{bullets(inp.share_issues) if inp.share_issues else none}"
        panes.append(("thesis", f"<h3>Thesis</h3>{bullets(inp.variant_view)}<h4>Catalysts</h4><ul>{cats}</ul>{issues}"))
    if c.bear:
        pts = "".join(
            f'<li><span class="sev {p.severity.value}">{e(p.severity.value)}</span> <b>{e(cap(p.claim))}</b>'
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


def _upside_downside(a: StockAnalysis) -> str:
    """(bull - price) ÷ (price - bear), with the moves in % from the price to the bull and bear values."""
    if a.bear is None or a.bull is None:
        return "—"
    if a.price <= a.bear:
        return "The price is at or below the bear value: no downside to it"
    moves = f"bull {pct(a.bull / a.price - 1, sign=True)}, bear {pct(a.bear / a.price - 1, sign=True)}"
    if a.upside_downside is None:  # a file from before the field
        return moves
    return f"<b>{a.upside_downside:.2f}</b> : 1 ({moves})"


def _value(a: StockAnalysis, inp: AnalystInputs, q: QualityReport | None) -> str:
    method = inp.primary_method.value if inp.primary_method else "none (outside the method)"
    rate = pct(inp.discount_rate) if inp.discount_rate is not None else "not used"
    rows = [
        ["Business type", f"<code>{e(inp.business_type.value)}</code>"],
        ["Method", e(method)],
        ["Discount rate", rate],
        ["Moat", e(inp.moat.value)],
        ["IV range (bear / base / bull)", f"{money(a.bear)} / <b>{money(a.base)}</b> / {money(a.bull)}"],
        ["Price ÷ IV", money(a.price_to_value)],
        ["Upside ÷ downside", _upside_downside(a)],
    ]
    if a.base_after_sbc is not None:
        rows.append(["Base value with SBC as a cost", money(a.base_after_sbc)])
    rows += _expectation_rows(a, q)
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


def _expectation_rows(a: StockAnalysis, q: QualityReport | None) -> list[list[str]]:
    """What the price expects, next to the growth of the last 10 years."""
    x = a.expectation
    if x is None:  # an analysis.json file from before the expectation
        return [["Implied growth, years 1–10", pct(a.implied_growth)]]
    flow = "FCF" if x.flow_name == "fcf" else "net income"
    rows = [
        [
            f"Price expects {flow} growth, years 1–10",
            f"<b>{pct(x.growth)}</b> a year at a {pct(x.rate)} rate"
            + (bullets([s for n in x.notes for s in sentences(n)], "small") if x.notes else ""),
        ]
    ]
    if x.flow_name == "fcf":
        rows.append(["Same, with SBC as a cost", pct(x.growth_after_sbc)])
        rows.append(["Same, with the 5-year mean CapEx", pct(x.growth_mean_capex)])
    if a.inputs.primary_method is Method.DCF_20:
        rows.append(["Implied OCF growth (DCF-20)", pct(a.implied_growth)])
    name = "net_income" if x.flow_name == "net_income" else "ocf"
    if q and (past := q.ranks[RankName.GROWTH].measures.get(name)):  # a new listing has no measures
        label = "Net income" if name == "net_income" else "OCF"
        rows.append(
            [f"{label} growth a year, history", f'{pct(past.value)} <span class="muted">({e(past.note)})</span>']
        )
    return rows


def _peers(t: PeerTable) -> str:
    def row(r: PeerRow, head: str) -> list[str]:
        return [
            head,
            money(r.ev_to_ebitda),
            money(r.pe),
            pct(r.eps_growth),
            pct(r.revenue_growth),
            pct(r.operating_margin),
            pct(r.roic),
            pct(r.fcf_yield),
        ]

    rows = [row(t.rows[0], f"<b>{e(t.ticker)}</b>")]
    rows += [row(r, f'{e(r.ticker)} <span class="muted">{e(r.name)}</span>') for r in t.rows[1:] if not r.error]
    median = [t.medians.get(m) for m in METRICS]
    rows.append(["<b>Peer median</b>", money(median[0]), money(median[1]), *(pct(v) for v in median[2:])])
    head = ["Company", "EV/EBITDA", "P/E", "EPS growth, 5 years", "Revenue growth", "Op. margin", "ROIC", "FCF yield"]
    premiums = (
        f"<p>Against the peer median: EV/EBITDA {pct(t.premiums.get('ev_to_ebitda'), sign=True)}, "
        f"P/E {pct(t.premiums.get('pe'), sign=True)}.</p>"
    )
    notes = bullets([s for n in t.notes for s in sentences(n)], "small")
    return f"<h3>Peers</h3>{table(head, rows)}{premiums}<h4>Notes</h4>{notes}"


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
        out.append("<h4>Kill criteria</h4>" + bullets(inp.kill_criteria))
    return "".join(out)


def _status(status: str) -> str:
    return f'<span class="st {e(status)}">{e(cap(status.replace("_", " ")))}</span>'


def _add(lv: LevelPlan) -> str:
    out = ["<h3>Where to add</h3>"]
    if lv.value:
        v = lv.value
        # a file from before the range-based margin has no reason: its margin followed the moat
        reason = v.mos_reason or f"moat {v.moat.value}{', cyclical' if CYCLICAL_MOS in lv.notes else ''}"
        out.append(
            f"<p>Margin-of-safety price {money(v.mos_price)}: IV {money(v.base)} × (1 − {pct(v.margin_of_safety)}). "
            f"{e(cap(reason))}.</p>"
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
        if q.returns:
            rows = [
                [RETURN_NAMES.get(n, e(n)), pct(m.value), _status(m.level.value), e(cap(m.note))]
                for n, m in q.returns.items()
            ]
            out.append(f"<h4>Return on capital</h4>{table(['Measure', 'Value', 'Level', 'Note'], rows)}")
    if c.fundamentals:
        out.append("<h4>Data flags</h4>" + bullets(c.fundamentals.flags))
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


# The sections of a header panel: (title, bullets). A (text, items) bullet has a sub-list.
type Panel = list[tuple[str, list[str | tuple[str, list[str]]]]]

METHOD: Panel = [
    (
        "Where the numbers come from",
        [
            (
                "Company financials: the SEC filings. Sales, profit, and cash flow cover the last 12 months, "
                "from the 10-K and later 10-Qs."
            ),
            "Prices: the daily closing prices from Yahoo Finance.",
            "The Fed regime: the policy rate and the Fed balance sheet from FRED, the data site of the St. Louis Fed.",
            "Your holdings and your average cost: your IBKR account. The workflow only reads it.",
            "Only US stocks get an analysis. ETFs and non-US stocks do not.",
        ],
    ),
    (
        "Intrinsic value (IV)",
        [
            "The IV is an estimate of what one share of the business is worth. The IV is the base value.",
            (
                (
                    "An AI analyst chooses the method. The code calculates 3 values: bear (bad), base (expected), "
                    "and bull (good)."
                ),
                [
                    "DCF-20, DFCF-20, and DNI-20: the analyst writes 3 growth cases, and the code discounts them.",
                    f"Mean P/E, P/S, or P/B: the lowest, mean, and highest multiple of the last {MEAN_YEARS} years.",
                ],
            ),
            ("The discount rate is the yearly return that you ask for. Only DCF-20, DFCF-20, and DNI-20 use it."),
            (
                "The rate is 8% by default, 7% for strong and steady companies, and 9–10% for weak or cyclical companies. "
                "You can set another rate."
            ),
            (
                "Price expects: the FCF growth for years 1–10 that makes the DFCF-20 value equal the price. "
                "Each stock gets it."
            ),
            "Upside ÷ downside: (bull − price) ÷ (price − bear). Below 1, the fall to the bear value is larger.",
            (
                "It uses the analyst rate, else 8%. Banks and financial companies use net income. "
                "Two more values treat SBC as a cost, or use the 5-year mean CapEx."
            ),
        ],
    ),
    (
        "When to add (ADD)",
        [
            (
                f"Only well below the IV: at or below the bear value, and {MOS_MIN:.0%} to {MOS_MAX:.0%} below the IV. "
                "This buffer is the margin of safety."
            ),
            f"Companies with no moat (no lasting edge) and cyclical companies always get {MOS_MAX:.0%}.",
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
                    (
                        f"The sales and the cash flow fall for {FALL_YEARS} years in a row. "
                        "Banks and financial companies use the profit."
                    ),
                    f"The debt is more than {DEBT_TO_EBITDA_MAX:g} years of operating profit (EBITDA).",
                    "The moat is lower than in the last review.",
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
                f"margin of 10 years, or the book value. The margin of safety is {MOS_MAX:.0%}."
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
            f"The stock is {REVIEW_RELATIVE:.0%} behind the S&P 500 (SPY) over 12 months.",
            "A STOP-MANAGED holding closes below the stop of your last review.",
        ],
    ),
    (
        "Return on capital",
        [
            "ROIC: the operating profit after a 21% tax, ÷ the debt plus the equity less the cash.",
            "The report gives the median of 10 years. A lasting moat keeps ROIC above the discount rate.",
            (
                "Incremental ROIC: the gain in that profit over 5 years ÷ the capital that the company added. "
                "It tests if new CapEx earns a return."
            ),
            "Banks and financial companies get no ROIC, because debt is part of their business.",
        ],
    ),
    (
        "Fed regime (information only)",
        [
            "Defiant Gatekeeper sorts the market into 4 quadrants by 2 Fed tools: the policy rate and the balance sheet.",
            "Rate: the sign of the last policy move. Balance sheet: the change over 13 weeks. Below 0.5% is flat.",
            "Each quadrant has a preferred stock type and a most-to-invest share. No action in the report uses them.",
        ],
    ),
    (
        "Peers",
        [
            "The AI analyst picks 4 to 8 US peers. The code compares EV/EBITDA, P/E, growth, margin, ROIC, and FCF yield.",
            "The method follows the notes of Defiant Gatekeeper: EV/EBITDA, and a line of P/E against growth.",
            "The line counts only at an R² of 0.8 or more. Below that, growth does not explain the P/E.",
            "All values are trailing. Free data has no forecasts.",
            "EBITDA uses GAAP operating income, so a write-down or a gain on a sale changes it.",
        ],
    ),
    (
        "Limits: the values",
        [
            "The values depend on the assumptions of the analyst: the growth, the discount rate, and the moat.",
            (
                "The add zones and the stops are simple rules. In a 10-year test of 35 US stocks, "
                "support zones bounced no more often than random levels."
            ),
            "Thus the margin of safety is the reason to add. A zone only gives a price for each part.",
            (
                "Only the latest values cover the last 12 months. "
                "The 10-year history, the quality checks, and the sell rules use fiscal years."
            ),
            "The EPS leaves out gains on investments. Other one-time gains and costs stay in it.",
        ],
    ),
    (
        "Limits: the data",
        [
            (
                "The SEC data has gaps. Each gap gives a flag in the Data tab, or no analysis. The code does not guess:",
                [
                    "A company that reports its EPS for each share class only gets no analysis, for example BRK-B.",
                    "Without a year-end share count, the book value per share uses the diluted shares.",
                    "Cash leaves out the general Investments value, because it can be long-term.",
                    "A company can use its own data names, so a value can be missing. A missing debt or cash is 0.",
                ],
            ),
            "The source check shows that each number has a source. It does not show that the number is used correctly.",
            "Free data can fail or change. Yahoo Finance is not an official source.",
        ],
    ),
    (
        "Limits: the stocks",
        [
            "Foreign companies that file a 20-F, for example most ADRs, get no analysis.",
            "A new listing without a 10-K gets no IV. It gets a stop and a target.",
            "The debt checks fit industrial companies. The SEC data of banks and insurers has no operating income.",
        ],
    ),
]

SAFETY: Panel = [
    (
        "Your IBKR account is read-only",
        [
            "The workflow reads your positions and your average cost. It cannot place an order or change the account.",
            (
                "Three locks make sure of it. None of them depends on the judgment of the AI:",
                [
                    "The IBKR sign-in asks only for read access (the scope mcp.read).",
                    (
                        "A hook (.claude/hooks/ibkr_read_only.py) checks each IBKR tool call. "
                        "It allows only a fixed list of read tools."
                    ),
                    "The hook blocks all other IBKR tools, also new ones. If the hook cannot run, the call stops.",
                    (
                        "The project settings (.claude/settings.json) deny the IBKR order and account-change tools. "
                        "This works in every permission mode."
                    ),
                ],
            ),
            "The workflow never shows your account ID, and it never writes it to a file.",
        ],
    ),
    (
        "Your data stays private",
        [
            "Your holdings, your reports, and your settings never go into git or GitHub.",
            "A check before each commit blocks run files, the settings file, holdings files, and IBKR account IDs.",
        ],
    ),
    (
        "The report site",
        [
            "Only a login with your Vercel account opens the site, on a PC or a phone.",
            "Your PC uploads the reports to Vercel. GitHub never gets them.",
        ],
    ),
]


def _panel_item(item: str | tuple[str, list[str]]) -> str:
    """One bullet of a header panel. A (text, items) pair gives a bullet with a sub-list."""
    if isinstance(item, str):
        return f"<li>{e(item)}</li>"
    text, sub = item
    return f"<li>{e(text)}{bullets(sub)}</li>"


def _panel(pid: str, title: str, lead: str, sections: Panel) -> str:
    """A popover of the header, in plain words. Its button in the header opens it.

    The browser closes it on Escape or on a click outside it, also without JS.
    """
    blocks = "".join(
        f"<section><h3>{e(head)}</h3><ul>{''.join(_panel_item(x) for x in items)}</ul></section>"
        for head, items in sections
    )
    return (
        f'<div id="{pid}" class="panel" popover role="dialog" aria-labelledby="{pid}-h">'
        f'<div class="panel-head"><h2 id="{pid}-h">{e(title)}</h2>'
        f'<button type="button" class="icon-btn" popovertarget="{pid}" popovertargetaction="hide" '
        'aria-label="Close" title="Close (Esc)">✕</button></div>'
        f'<p class="small">{e(lead)}</p>'
        f'<div class="panel-grid">{blocks}</div></div>'
    )


# The style and the script of the page. render() puts both inline, so the report stays one offline file.
CSS = Path(__file__).with_name("report.css").read_text()
JS = Path(__file__).with_name("report.js").read_text()
SHIELD = (
    '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>'
)
HEAD_JS = (
    "document.documentElement.classList.add('js');"
    "try{var t=localStorage.getItem('lsea-theme');if(t)document.documentElement.dataset.theme=t}catch(_){}"
)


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
