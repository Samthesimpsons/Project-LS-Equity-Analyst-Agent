"""HTML report and journal for one run folder (plan P8).

A run folder `runs/<date>/` holds `holdings.json` (the IBKR snapshot) and one stock folder per ticker with the
engine files and the agent files. A stock folder that is not a US stock holding is a stock that the user added
(plan decision 16).
For each stock, the report shows the intrinsic value (IV) range, the exit rule (the value exit and the
thesis-exit triggers), and the add zones. The code computes each number and each action.
Agent text and source text go in as written, HTML-escaped.
"""

import csv
import html
from dataclasses import dataclass, field
from pathlib import Path

from lsea.contract import AnalystInputs, BearCase, Fundamentals, HoldingsSnapshot, Kind, Source, StockAnalysis, Verdict
from lsea.levels import HEURISTIC, MAX_RISK_ATR, VOLATILITY_STOP_ATR, LevelPlan, Mode, TriggerStatus
from lsea.provenance import Finding, check
from lsea.quality import QualityReport, Status

TITLE = "Holdings Stock Review"
REFUSED = "refused.txt"  # the skill writes the error of `lsea fundamentals` here
FILES = {
    "fundamentals": Fundamentals,
    "quality": QualityReport,
    "inputs": AnalystInputs,
    "analysis": StockAnalysis,
    "levels": LevelPlan,
    "bear": BearCase,
}
JOURNAL_FIELDS = [
    "run", "ticker", "role", "as_of", "price", "bear", "base", "bull", "price_to_iv", "value_exit",
    "mos_price", "add_zones", "mode", "trade_stop", "action", "verdict", "unmatched",
]


@dataclass
class Card:
    """Everything the report knows about one stock."""

    ticker: str
    role: str  # "holding", "added" (a stock that the user added), or "stock" (a run without holdings.json)
    cost: float | None = None
    fundamentals: Fundamentals | None = None
    quality: QualityReport | None = None
    inputs: AnalystInputs | None = None
    analysis: StockAnalysis | None = None
    levels: LevelPlan | None = None
    bear: BearCase | None = None
    findings: list[Finding] = field(default_factory=list)
    problem: str = ""  # why the stock has no full analysis
    previous: "Card | None" = None  # the same stock in the last run (plan P11)

    @property
    def unmatched(self) -> list[Finding]:
        return [f for f in self.findings if f.status == "unmatched"]


def load_run(run: Path, previous: list[Card] | None = None) -> tuple[HoldingsSnapshot | None, list[Card]]:
    """The holdings snapshot (if any), one card per US stock holding, and one card per added stock.

    A stock folder is a folder with fundamentals.json or refused.txt.

    previous: the cards of the last run. Each card then knows its stock in the last run (plan P11).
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
        if path.exists():
            setattr(card, name, model.model_validate_json(path.read_text()))
        else:
            missing.append(path.name)
    if missing:
        card.problem = "Incomplete: missing " + ", ".join(missing) + "."
    card.findings = check(folder)
    return card


# --- actions ------------------------------------------------------------------------------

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
    if card.role == "holding" and p and p.levels and p.levels.trade and card.levels:
        if card.levels.close < p.levels.trade.stop:
            return f"the close {money(card.levels.close)} is below the last stop {money(p.levels.trade.stop)}"
    return ""


def action(card: Card) -> tuple[str, str]:
    """The action label and its reason. Order: thesis exit, value exit, trade mode, add, hold.

    A thesis-exit trigger or a broken thesis is an exit at any price (plan decision 13).
    A stock that is not held is never an exit: it is "wait" until the price is in an add zone.
    A review trigger forces a new deep dive. Each card in a run is a fresh deep dive, so a fired review trigger
    is a note on the action, not an action of its own (plan decision 12: a review is not a sell signal).
    """
    label, reason = _action(card)
    review = []
    if card.levels and not card.problem:
        review = [t.name for t in card.levels.review if t.status is TriggerStatus.TRIGGERED]
        if stop := _stop_break(card):
            review.append(stop)
    if review and label != "EXIT":
        reason += (f" Review trigger: {', '.join(review)}. It is not a sell signal. "
                   "The deep dive in this run is the review.")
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
        return "TRADE MODE", _trade_text(lv)
    if any(z.zone.bottom <= lv.close <= z.zone.top for z in lv.add_zones):
        return "ADD", "The price is in an add zone."
    if lv.add_zones:
        return ("HOLD" if holding else "WAIT"), "Add zones wait below the price: " + zones_text(lv) + "."
    return ("HOLD" if holding else "WAIT"), lv.no_add_reason


# --- formatting ---------------------------------------------------------------------------


def money(v: float | None) -> str:
    return "—" if v is None else f"{v:,.2f}"


def pct(v: float | None, sign: bool = False) -> str:
    return "—" if v is None else (f"{v:+.1%}" if sign else f"{v:.1%}")


def zones_text(lv: LevelPlan) -> str:
    return "; ".join(f"{money(z.zone.bottom)}–{money(z.zone.top)}" for z in lv.add_zones)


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


def badge(label: str) -> str:
    return f'<span class="badge {label.split()[0].lower()}">{e(label)}</span>'


# --- HTML ---------------------------------------------------------------------------------


def render(run: Path, snap: HoldingsSnapshot | None, cards: list[Card], changes: list[str] | None = None) -> str:
    """The report as one offline HTML file."""
    holdings = [c for c in cards if c.role != "added"]
    added = [c for c in cards if c.role == "added"]
    parts = [_header(run, snap, holdings), _summary(holdings, "Holdings: summary" if snap else "Stocks: summary")]
    if changes is not None:
        items = "".join(f"<li>{e(c)}</li>" for c in changes) or "<li>No change.</li>"
        parts.append(f'<section><h2>What changed since the last run</h2><ul>{items}</ul></section>')
    parts += [_card(c) for c in holdings]
    if added:
        parts += [_summary(added, "Added stocks: summary")] + [_card(c) for c in added]
    parts.append(_method())
    body = "\n".join(parts)
    return (
        f'<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        f'<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{TITLE}</title>\n<style>{CSS}</style>\n</head>\n<body>\n<main>\n{body}\n</main>\n</body>\n</html>\n"
    )


def _header(run: Path, snap: HoldingsSnapshot | None, holdings: list[Card]) -> str:
    snapshot = f"IBKR snapshot {e(snap.as_of.date())}. " if snap else ""
    return (
        f"<header><h1>{TITLE}</h1><p class=\"muted\">Run {e(run.name)}. {snapshot}"
        f"{len(holdings)} US stocks. ETFs and non-US stocks are not analyzed (plan decision 14). "
        "Decision support only: the workflow never trades.</p></header>"
    )


def _summary(cards: list[Card], title: str) -> str:
    rows = []
    for c in cards:
        label, reason = action(c)
        a, lv = c.analysis, c.levels
        iv = f"{money(a.bear)} / <b>{money(a.base)}</b> / {money(a.bull)}" if a and a.base is not None else "—"
        exit_ = money(lv.value_exit.price) if lv and lv.value_exit else (
            f"stop {money(lv.trade.stop)}" if lv and lv.trade else "—")
        fired = [t.name for t in lv.thesis_exit if t.status is TriggerStatus.TRIGGERED] if lv else []
        rows.append([
            f'<a href="#{e(c.ticker)}">{e(c.ticker)}</a>',
            badge(label) + f'<div class="small">{e(reason)}</div>',
            money(lv.close) if lv else "—",
            iv,
            money(a.price_to_value) if a and a.price_to_value is not None else "—",
            exit_,
            e(zones_text(lv)) if lv and lv.add_zones else "none",
            e(", ".join(fired)) if fired else "none fired",
            e(c.bear.verdict.value.replace("_", " ")) if c.bear else "—",
        ])
    head = ["Stock", "Action", "Price", "IV range (bear / base / bull)", "Price ÷ IV", "Value exit",
            "Add zones", "Thesis exit", "Red team"]
    return f"<section><h2>{e(title)}</h2>{table(head, rows, 'summary')}</section>"


def _card(c: Card) -> str:
    label, reason = action(c)
    head = f'<h2 id="{e(c.ticker)}">{e(c.ticker)} {badge(label)}</h2><p>{e(reason)}</p>'
    if c.problem and c.levels is None:
        return f'<section class="card">{head}</section>'
    out = [head]
    if c.problem:
        out.append(f'<p class="warn">{e(c.problem)}</p>')
    lv, a, inp = c.levels, c.analysis, c.inputs
    if lv:
        held = ""
        if c.cost is not None:
            held = f" Cost {money(c.cost)} ({pct(lv.close / c.cost - 1, sign=True)})."
        out.append(f'<p class="muted">Close {money(lv.close)} on {e(lv.as_of)}.{held} Mode: {e(lv.mode.value)}.</p>')
    if a and inp:
        out.append(_value(a, inp))
    if lv:
        out.append(_exit(lv, inp))
        out.append(_add(lv))
    if inp:
        cats = "".join(f"<li>{e(x.event)} ({e(x.expected)})</li>" for x in inp.catalysts)
        out.append(f"<h3>Thesis</h3><p>{e(inp.variant_view)}</p><h4>Catalysts</h4><ul>{cats}</ul>")
    if c.bear:
        pts = "".join(
            f'<li><span class="sev {p.severity.value}">{e(p.severity.value)}</span> {e(p.claim)}</li>'
            for p in c.bear.points
        )
        out.append(
            f"<h3>Red team: {e(c.bear.verdict.value.replace('_', ' '))}</h3><p>{e(c.bear.summary)}</p><ul>{pts}</ul>"
        )
    if c.quality or c.fundamentals:
        out.append(_quality(c))
    out.append(_sources(c))
    return f'<section class="card">{"".join(out)}</section>'


def _trade_text(lv: LevelPlan) -> str:
    t = lv.trade
    if t is None:  # a levels.json file from before the volatility stop
        return "No intact zone below the price, so no stop."
    if t.zone is None:
        text = (f"No support zone below the price. Volatility stop {money(t.stop)} ({VOLATILITY_STOP_ATR:g} × ATR), "
                f"target {money(t.target)}.")
    else:
        text = f"Stop {money(t.stop)}, target {money(t.target)}."
    if not t.new_entry:
        text += " No new entry: " + ("no support below the price." if t.zone is None else
                                     f"the risk is {t.risk_atr:.2f} × ATR, above {MAX_RISK_ATR:g} × ATR.")
    return text


def _value(a: StockAnalysis, inp: AnalystInputs) -> str:
    method = inp.primary_method.value if inp.primary_method else "none (outside the method)"
    rate = pct(inp.discount_rate) if inp.discount_rate is not None else "not used"
    rows = [
        ["Business type", e(inp.business_type.value)], ["Method", e(method)], ["Discount rate", rate],
        ["Moat", e(inp.moat.value)],
        ["IV range (bear / base / bull)", f"{money(a.bear)} / <b>{money(a.base)}</b> / {money(a.bull)}"],
        ["Price ÷ IV", money(a.price_to_value)], ["Implied growth, years 1–10", pct(a.implied_growth)],
    ]
    rows += [[e(f"Secondary: {s.method.value}"), money(s.value) + (f' <span class="small">{e(s.note)}</span>'
             if s.note else "")] for s in a.secondary]
    notes = "".join(f"<p><b>Engine note:</b> {e(n)}</p>" for n in a.notes)
    return f"<h3>Intrinsic value</h3>{table(['Item', 'Value'], rows, 'kv')}{notes}<p>{e(inp.method_reason)}</p>"


def _exit(lv: LevelPlan, inp: AnalystInputs | None) -> str:
    out = ["<h3>When to exit</h3>"]
    if lv.value_exit:
        x = lv.value_exit
        state = "reached" if x.reached else f"{pct(x.from_close, sign=True)} from the close"
        out.append(f"<p><b>Value exit: {money(x.price)}</b> ({e(state)}). {e(x.note)}</p>")
    if lv.trade:
        t = lv.trade
        out.append(
            f"<p><b>Trade mode:</b> stop {money(t.stop)}, target {money(t.target)}, "
            f"risk {t.risk_atr:.2f} × ATR. {e(t.note)}</p>"
        )
    rows = [[e(t.name), e(t.status.value), e(t.rule)] for t in lv.thesis_exit]
    if rows:
        out.append(table(["Thesis-exit trigger", "Status", "Rule"], rows))
    if lv.review:
        out.append(table(["Review trigger", "Status", "Rule"], [[e(t.name), e(t.status.value), e(t.rule)]
                                                               for t in lv.review]))
    if inp:
        out.append("<h4>Kill criteria</h4><ul>" + "".join(f"<li>{e(k)}</li>" for k in inp.kill_criteria) + "</ul>")
    return "".join(out)


def _add(lv: LevelPlan) -> str:
    out = ["<h3>Where to add</h3>"]
    if lv.value:
        v = lv.value
        out.append(f"<p>Margin-of-safety price {money(v.mos_price)}: IV {money(v.base)} × (1 − {pct(v.margin_of_safety)}), "
                   f"moat {e(v.moat.value)}.</p>")
    if lv.add_zones:
        rows = [[f"{money(z.zone.bottom)}–{money(z.zone.top)}", pct(z.from_close, sign=True), pct(z.tranche),
                 e(z.zone.strength.value), "yes" if z.needs_demand_sign else "no"] for z in lv.add_zones]
        out.append(table(["Add zone", "From close", "Tranche", "Strength", "Wait for a demand sign"], rows))
    else:
        out.append(f"<p>No add zone: {e(lv.no_add_reason)}</p>")
    t = lv.trend
    smas = ", ".join(f"SMA{k} {money(v)}" for k, v in sorted(t.sma.items()))
    downtrend = {True: "yes", False: "no", None: "unknown"}[t.clear_downtrend]
    out.append(f'<p class="small">Trend: {pct(t.from_52w_high, sign=True)} from the 52-week high {money(t.high_52w)}; '
               f"clear downtrend: {downtrend}; {e(smas)}. {e(HEURISTIC)}</p>")
    return "".join(out)


def _quality(c: Card) -> str:
    out = ["<details><summary>Quality and data flags</summary>"]
    if c.quality:
        q = c.quality
        gates = [[e(n.value), e(g.status.value), money(g.value), e(g.rule)] for n, g in q.gates.items()]
        out.append(table(["Gate", "Status", "Value", "Rule"], gates))
        ranks = ", ".join(f"{n.value} {r.level.value}" for n, r in q.ranks.items())
        raised = [n.value for n, f in q.flags.items() if f.raised]
        out.append(f"<p>Ranks: {e(ranks)}. Earnings-quality flags raised: {e(', '.join(raised) or 'none')}.</p>")
        failed = [n.value for n, g in q.gates.items() if g.status is Status.FAIL]
        if failed:
            out.append(f'<p class="warn">Failed gates: {e(", ".join(failed))}.</p>')
    if c.fundamentals:
        out.append("<ul>" + "".join(f"<li>{e(f)}</li>" for f in c.fundamentals.flags) + "</ul>")
    out.append("</details>")
    return "".join(out)


def _sources(c: Card) -> str:
    seen, items = set(), []
    groups = [c.inputs.sources if c.inputs else [], *(p.sources for p in (c.bear.points if c.bear else [])),
              c.fundamentals.sources if c.fundamentals else []]
    for s in (s for g in groups for s in g):
        if (key := (s.claim, str(s.url))) not in seen:
            seen.add(key)
            items.append(link(s))
    checked = len(c.findings)
    prov = (f"Provenance: {checked} numbers in the agent text, all matched or cited." if not c.unmatched else
            f"Provenance: {len(c.unmatched)} of {checked} numbers have no source: "
            + ", ".join(f"{f.file} {f.field} {f.text}" for f in c.unmatched) + ".")
    cls = "small" if not c.unmatched else "warn"
    return (f'<details><summary>Sources ({len(items)})</summary><ul class="small">{"".join(items)}</ul></details>'
            f'<p class="{cls}">{e(prov)}</p>')


def _method() -> str:
    return """<section><h2>Method and assumptions</h2><ul>
<li>Data: SEC EDGAR company facts (latest fiscal year, not trailing twelve months) and Yahoo Finance daily prices.</li>
<li>The analyst agent picks the business type, the method, the growth scenarios, the discount rate, and the moat.
The engine computes every value. The final intrinsic value (IV) is the base value.</li>
<li>Discount rate defaults: 8%; 7% for a wide moat with high quality; 9–10% for weak or cyclical companies.
The user can set another rate.</li>
<li>Value exit: sell the position at or above the bull value. A price at the IV alone is not a sell signal.
A thesis-exit trigger is an exit at any price.</li>
<li>Add zones: support zones below IV × (1 − margin of safety): 15% for a wide moat, 30% otherwise.
At most 3 tranches of 1/3 each.</li>
<li>Cyclical companies and companies outside the method get trade mode: a stop and a target.
For a held stock, a close below the stop forces a new deep dive.</li>
<li>Review triggers (−20% from cost, −15% against SPY) force a new deep dive. They are not sell signals.</li>
</ul><p class="muted">This report is decision support, not financial advice. The workflow never places orders.</p></section>"""


CSS = """
:root{--bg:#f7f6f3;--fg:#1c1c1e;--muted:#66666b;--card:#fff;--line:#e2e0db;--accent:#2b5c8a;
--exit:#b3261e;--add:#1e7a46;--review:#946200;--hold:#4a4a50;--wait:#5b5b8f;--trade:#7a3e9d}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#141416;--fg:#ececee;--muted:#a0a0a6;
--card:#1e1e21;--line:#34343a;--accent:#7fb0e0;--exit:#ff8a80;--add:#6fd39a;--review:#f0c060;--hold:#c4c4ca;
--wait:#b0b0ee;--trade:#d7a6f0}}
:root[data-theme="dark"]{--bg:#141416;--fg:#ececee;--muted:#a0a0a6;--card:#1e1e21;--line:#34343a;--accent:#7fb0e0;
--exit:#ff8a80;--add:#6fd39a;--review:#f0c060;--hold:#c4c4ca;--wait:#b0b0ee;--trade:#d7a6f0}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1120px;margin:0 auto;padding:24px 16px 48px}h1{margin:0 0 4px;font-size:26px}
h2{font-size:20px;margin:0 0 8px}h3{font-size:16px;margin:18px 0 6px}h4{font-size:14px;margin:12px 0 4px}
a{color:var(--accent)}section{margin:20px 0}.card{background:var(--card);border:1px solid var(--line);
border-radius:10px;padding:16px}.muted{color:var(--muted)}.small{font-size:13px;color:var(--muted)}
.warn{color:var(--exit)}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}
th,td{border-bottom:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:600}.scroll table{min-width:540px}table.kv{width:auto;min-width:0}.summary td:nth-child(n+3){white-space:nowrap}
.badge{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;font-weight:700;
border:1px solid currentColor}.exit{color:var(--exit)}.add{color:var(--add)}.review{color:var(--review)}
.hold{color:var(--hold)}.wait{color:var(--wait)}.trade{color:var(--trade)}.not{color:var(--muted)}
.sev{display:inline-block;min-width:56px;font-size:12px;font-weight:700;text-transform:uppercase}
.sev.high{color:var(--exit)}.sev.medium{color:var(--review)}.sev.low{color:var(--muted)}
details{margin:10px 0}summary{cursor:pointer;color:var(--accent)}ul{padding-left:20px}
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
            if abs(b1 / b0 - 1) >= 0.005:
                out.append(f"{t}: IV {money(b0)} → {money(b1)} ({pct(b1 / b0 - 1, sign=True)}).")
        if p.inputs and c.inputs:
            m0, m1 = p.inputs.primary_method, c.inputs.primary_method
            if p.inputs.business_type != c.inputs.business_type or m0 != m1:
                out.append(f"{t}: method {p.inputs.business_type.value} {m0.value if m0 else 'none'} → "
                           f"{c.inputs.business_type.value} {m1.value if m1 else 'none'}.")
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
    """A plain-text summary: one line per stock. The skill shows it to the user as it is."""
    lines = [f"{'STOCK':<7}{'ACTION':<14}{'PRICE':>10}  {'IV BEAR/BASE/BULL':<28}{'VALUE EXIT':>12}  ADD ZONES"]
    for c in cards:
        label, reason = action(c)
        a, lv = c.analysis, c.levels
        iv = f"{money(a.bear)}/{money(a.base)}/{money(a.bull)}" if a and a.base is not None else "—"
        exit_ = money(lv.value_exit.price) if lv and lv.value_exit else (
            f"stop {money(lv.trade.stop)}" if lv and lv.trade else "—")
        zones = zones_text(lv) if lv and lv.add_zones else "none"
        lines.append(f"{c.ticker:<7}{label:<14}{money(lv.close) if lv else '—':>10}  {iv:<28}{exit_:>12}  {zones}")
        lines.append(f"{'':<7}{reason}")
    return "\n".join(lines)


# --- journal ------------------------------------------------------------------------------


def journal_rows(run: Path, cards: list[Card]) -> list[dict[str, str]]:
    """One journal row per stock: the levels and the action of this run, for a later check of the method."""
    rows = []
    for c in cards:
        a, lv = c.analysis, c.levels
        label, _ = action(c)

        def num(v: float | None) -> str:
            return "" if v is None else f"{v:.4f}"

        rows.append({
            "run": run.name, "ticker": c.ticker, "role": c.role, "as_of": str(lv.as_of) if lv else "",
            "price": num(lv.close if lv else None), "bear": num(a.bear if a else None),
            "base": num(a.base if a else None), "bull": num(a.bull if a else None),
            "price_to_iv": num(a.price_to_value if a else None),
            "value_exit": num(lv.value_exit.price if lv and lv.value_exit else None),
            "mos_price": num(lv.value.mos_price if lv and lv.value else None),
            "add_zones": ";".join(f"{z.zone.bottom:.2f}-{z.zone.top:.2f}" for z in lv.add_zones) if lv else "",
            "mode": lv.mode.value if lv else "", "trade_stop": num(lv.trade.stop if lv and lv.trade else None),
            "action": label, "verdict": c.bear.verdict.value if c.bear else "", "unmatched": str(len(c.unmatched)),
        })
    return rows


def write_journal(path: Path, run: Path, cards: list[Card]) -> None:
    """Replace the rows of this run in the journal, and keep the rows of other runs."""
    old = []
    if path.exists():
        with path.open(newline="") as f:
            old = [r for r in csv.DictReader(f) if r["run"] != run.name]
    rows = sorted(old + journal_rows(run, cards), key=lambda r: (r["run"], r["ticker"]))
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=JOURNAL_FIELDS)
        w.writeheader()
        w.writerows(rows)
