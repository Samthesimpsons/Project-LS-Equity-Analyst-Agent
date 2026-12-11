"""The report UI in a headless browser: filters, search, sort, the detail card, keys, theme, and no-JS fallback.

The page is the mock run of scripts/mock_run.py, which has each action. The expected values come from the cards.
Set up the browser once per clone: uv run poe setup
"""

import re
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import mock_run
import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

from lsea.pipeline import write_report, write_site
from lsea.report import ACTION_ORDER, Card, action, load_run, money, render

OPEN = "#details .card.open"


@dataclass(frozen=True)
class Report:
    url: str
    cards: list[Card]
    site: str  # the folder of the site pages (lsea site): one page per mock review

    def label(self, ticker: str) -> str:
        return action(next(c for c in self.cards if c.ticker == ticker))[0]

    def tickers(self, role: str | None = None) -> list[str]:
        """The tickers of one grid in action order: holdings (role "holding") or added stocks."""
        cards = [c for c in self.cards if role is None or (c.role == "added") == (role == "added")]
        return [c.ticker for c in sorted(cards, key=lambda c: (ACTION_ORDER.index(action(c)[0]), c.ticker))]


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args) -> None:
        pass


@pytest.fixture(scope="module")
def report(tmp_path_factory) -> Iterator[Report]:
    """The mock report over http. Over file://, headless Chromium can lose the theme in local storage.

    Measured: 19 of 400 reloads lost it over file://, 0 of 400 over http, with 8 browsers in parallel.
    """
    root = tmp_path_factory.mktemp("runs")
    run, previous = mock_run.build(root)
    old = load_run(previous)[1]
    snap, cards = load_run(run, previous=old)
    (root / "report.html").write_text(render(run, snap, cards))
    write_report(previous, None)
    write_report(run, previous)
    write_site(root)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    yield Report(url=f"{base}/report.html", cards=cards, site=f"{base}/site/")
    server.shutdown()
    server.server_close()


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def new_page(browser: Browser, url: str, errors: list[str], **context) -> Page:
    page = browser.new_context(**context).new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    return page


@pytest.fixture
def page(browser: Browser, report: Report) -> Iterator[Page]:
    """A fresh context per test (no theme in local storage). A script error fails the test."""
    errors: list[str] = []
    page = new_page(browser, report.url, errors)
    yield page
    page.context.close()
    assert errors == []


def shown(page: Page) -> list[str]:
    return page.eval_on_selector_all(".tile:not([hidden])", "ts => ts.map((t) => t.dataset.ticker)")


def open_card(page: Page, ticker: str) -> None:
    page.click(f'.tile[data-ticker="{ticker}"]')
    expect(page.locator(OPEN)).to_have_id(ticker)


def test_the_page_shows_each_stock_in_action_order_in_its_group(page, report):
    assert shown(page) == report.tickers("holding") + report.tickers("added")
    counts = [str(len(report.tickers("holding"))), str(len(report.tickers("added")))]
    expect(page.locator(".group h2 .count")).to_have_text(counts)
    expect(page.locator(OPEN)).to_have_count(0)


def test_the_action_menu_shows_only_its_stocks(page, report):
    page.select_option("#action", "EXIT")
    exits = [t for t in report.tickers("holding") + report.tickers("added") if report.label(t) == "EXIT"]
    assert shown(page) == exits
    held = [t for t in exits if t in report.tickers("holding")]
    expect(page.locator(".group h2 .count")).to_have_text([str(len(held)), str(len(exits) - len(held))])
    expect(page.locator("#action option:checked")).to_have_text(f"Action: ▼ EXIT ({len(exits)})")
    page.select_option("#action", "")
    assert len(shown(page)) == len(report.cards)


def test_the_search_and_the_menus_are_on_one_row(page):
    boxes = [page.locator(s).bounding_box() for s in ("#q", "#action", "#role", "#clear", "#sort")]
    middles = [b["y"] + b["height"] / 2 for b in boxes]
    assert max(middles) - min(middles) < 4


def test_the_clear_button_resets_the_action_and_show_menus_but_not_the_search(page, report):
    expect(page.locator("#clear")).to_be_disabled()
    page.fill("#q", "corp")
    searched = shown(page)
    page.select_option("#action", "HOLD")
    page.select_option("#role", "holding")
    expect(page.locator("#clear")).to_be_enabled()
    page.click("#clear")
    expect(page.locator("#action")).to_have_value("")
    expect(page.locator("#role")).to_have_value("")
    expect(page.locator("#q")).to_have_value("corp")
    expect(page.locator("#clear")).to_be_disabled()
    assert shown(page) == searched and len(searched) > 1


def test_a_group_with_no_match_shows_the_empty_note(page):
    page.select_option("#action", "EXIT")
    groups = page.locator(".group")
    expect(groups.nth(0).locator(".empty")).to_be_hidden()
    expect(groups.nth(1).locator(".empty")).to_be_visible()  # no added stock is an exit


def test_the_show_menu_shows_the_holdings_or_the_watchlist(page, report):
    page.select_option("#role", "added")
    assert shown(page) == report.tickers("added")
    page.select_option("#role", "holding")
    assert shown(page) == report.tickers("holding")
    page.select_option("#role", "")
    assert len(shown(page)) == len(report.cards)


@pytest.mark.parametrize(
    "query, tickers",
    [("trde", ["TRDE"]), ("Mock Add Zone", ["ADDZ"]), ("NORMALIZED p/e", ["CYCL"]), ("no such stock", [])],
)
def test_the_search_matches_the_ticker_the_name_or_the_method_in_any_case(page, query, tickers):
    page.fill("#q", query)
    assert shown(page) == tickers


def test_slash_moves_the_focus_to_the_search_and_is_text_in_it(page):
    page.keyboard.press("/")
    expect(page.locator("#q")).to_be_focused()
    page.keyboard.type("a/b")
    expect(page.locator("#q")).to_have_value("a/b")


def test_each_sort_orders_the_tiles_of_each_group(page, report):
    holdings = [c for c in report.cards if c.role == "holding"]
    first = ".group:first-of-type .tile"
    order = {"ticker": sorted(c.ticker for c in holdings), "action": report.tickers("holding")}
    expect(page.locator("#sort option")).to_have_text(["Sort: action", "Sort: ticker"])
    for value, tickers in order.items():
        page.select_option("#sort", value)
        assert page.eval_on_selector_all(first, "ts => ts.map((t) => t.dataset.ticker)") == tickers, value


def test_a_tile_click_opens_its_card_and_moves_the_focus_to_close(page):
    """Regression: the panel was still invisible at the start of its transition, so focus() did nothing."""
    open_card(page, "HOLD")
    assert page.evaluate("location.hash") == "#HOLD"
    expect(page.locator("body")).to_have_class("detail-open")
    expect(page.locator("#HOLD [data-close]")).to_be_focused(timeout=1000)


def test_the_first_tab_shows_first_and_a_card_keeps_its_tab(page):
    open_card(page, "CYCL")
    panes = page.locator("#CYCL .pane")
    expect(page.locator('#CYCL [data-tab="value"]')).to_have_attribute("aria-selected", "true")
    expect(panes.filter(has_not=page.locator("[hidden]"))).to_have_count(6)
    expect(page.locator('#CYCL .pane[data-pane="value"]')).to_be_visible()
    expect(page.locator('#CYCL .pane[data-pane="red"]')).to_be_hidden()
    page.click('#CYCL [data-tab="red"]')
    expect(page.locator('#CYCL .pane[data-pane="red"]')).to_be_visible()
    expect(page.locator('#CYCL .pane[data-pane="value"]')).to_be_hidden()
    page.keyboard.press("ArrowRight")
    expect(page.locator(OPEN)).not_to_have_id("CYCL")
    page.keyboard.press("ArrowLeft")
    expect(page.locator(OPEN)).to_have_id("CYCL")
    expect(page.locator('#CYCL [data-tab="red"]')).to_have_attribute("aria-selected", "true")


def test_a_card_without_analysis_has_only_the_data_tab(page):
    open_card(page, "NOPE")
    expect(page.locator("#NOPE [data-tab]")).to_have_count(0)
    expect(page.locator("#NOPE .reason")).to_contain_text("Not analyzed: NOPE: FY2025 forms ['20-F']")


def test_arrow_keys_and_buttons_step_through_the_shown_stocks_and_wrap(page, report):
    page.select_option("#action", "EXIT")
    exits = shown(page)
    open_card(page, exits[0])
    page.keyboard.press("ArrowRight")
    expect(page.locator(OPEN)).to_have_id(exits[1])
    page.click(f"#{exits[1]} [data-step='-1']")
    expect(page.locator(OPEN)).to_have_id(exits[0])
    page.keyboard.press("ArrowLeft")
    expect(page.locator(OPEN)).to_have_id(exits[-1])
    page.click(f"#{exits[-1]} [data-step='1']")
    expect(page.locator(OPEN)).to_have_id(exits[0])


def test_two_quick_arrow_keys_step_two_stocks(page, report):
    """Regression: a step read the open card, which changes only when the hashchange event runs."""
    tickers = report.tickers("holding") + report.tickers("added")
    i = tickers.index("HOLD")
    open_card(page, "HOLD")
    page.evaluate(
        "for (let n = 0; n < 2; n++) document.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft' }))"
    )
    expect(page.locator(OPEN)).to_have_id(tickers[i - 2])


@pytest.mark.parametrize("how", ["Escape", "close button", "scrim"])
def test_a_card_closes_and_the_focus_goes_back_to_its_tile(page, how):
    open_card(page, "HOLD")
    if how == "Escape":
        page.keyboard.press("Escape")
    elif how == "close button":
        page.click("#HOLD [data-close]")
    else:
        page.mouse.click(10, 300)  # the scrim covers the page to the left of the panel
    expect(page.locator(OPEN)).to_have_count(0)
    expect(page.locator("body")).not_to_have_class("detail-open")
    assert page.evaluate("location.hash") == ""
    expect(page.locator('.tile[data-ticker="HOLD"]')).to_be_focused()


@pytest.mark.parametrize("key, start, end", [("ArrowLeft", 0, -1), ("ArrowRight", -1, 0)])
def test_after_steps_the_focus_goes_to_the_visible_tile_of_the_last_card(page, report, key, start, end):
    """The user is at the last card, not at the tile that opened the first card. The tile must not hide under the bar."""
    tickers = report.tickers("holding") + report.tickers("added")
    open_card(page, tickers[start])
    page.keyboard.press(key)  # wraps to the other end of the page
    expect(page.locator(OPEN)).to_have_id(tickers[end])
    page.keyboard.press("Escape")
    tile = page.locator(f'.tile[data-ticker="{tickers[end]}"]')
    expect(tile).to_be_focused()
    expect(tile).to_be_in_viewport(ratio=1)
    toolbar = page.locator(".toolbar").bounding_box()
    box = tile.bounding_box()
    assert toolbar and box and box["y"] >= toolbar["y"] + toolbar["height"]


def test_a_card_opened_from_a_link_gives_the_focus_to_its_tile_on_close(browser, report):
    errors: list[str] = []
    page = new_page(browser, report.url + "#CYCL", errors)
    expect(page.locator(OPEN)).to_have_id("CYCL")
    page.keyboard.press("Escape")
    expect(page.locator('.tile[data-ticker="CYCL"]')).to_be_focused()
    page.context.close()
    assert errors == []


def test_the_back_button_closes_the_card(page):
    open_card(page, "HOLD")
    page.go_back()
    expect(page.locator(OPEN)).to_have_count(0)


def test_keys_without_an_open_card_do_nothing(page, report):
    for key in ("Escape", "ArrowRight", "ArrowLeft"):
        page.keyboard.press(key)
    assert page.evaluate("location.hash") == ""
    expect(page.locator(OPEN)).to_have_count(0)


def test_a_hash_on_load_opens_its_card_and_an_unknown_hash_opens_none(browser, report):
    errors: list[str] = []
    page = new_page(browser, report.url + "#CYCL", errors)
    expect(page.locator(OPEN)).to_have_id("CYCL")
    page.goto(report.url + "#NOSUCH")
    page.reload()
    expect(page.locator(OPEN)).to_have_count(0)
    expect(page.locator("body")).not_to_have_class("detail-open")
    page.context.close()
    assert errors == []


@pytest.mark.parametrize("system, switched", [("light", "dark"), ("dark", "light")])
def test_the_theme_follows_the_system_and_a_click_switches_and_keeps_it(browser, report, system, switched):
    errors: list[str] = []
    page = new_page(browser, report.url, errors, color_scheme=system)
    dark_page = "rgb(13, 17, 23)"

    def is_dark() -> bool:
        return page.evaluate("getComputedStyle(document.body).backgroundColor") == dark_page

    assert is_dark() == (system == "dark")
    page.click("#theme")
    assert is_dark() == (switched == "dark")
    page.reload()
    assert is_dark() == (switched == "dark")
    page.context.close()
    assert errors == []


def test_a_ruler_mark_shows_its_tip_on_hover(page, report):
    hold = next(c for c in report.cards if c.ticker == "HOLD")
    page.hover('.tile[data-ticker="HOLD"] .m.base')
    expect(page.locator("#tip")).to_be_visible()
    expect(page.locator("#tip")).to_have_text(f"Intrinsic value {money(hold.analysis.base)}")
    page.mouse.move(1, 1)
    expect(page.locator("#tip")).to_be_hidden()


def test_without_javascript_each_card_and_pane_shows_and_the_controls_hide(browser, report):
    page = browser.new_context(java_script_enabled=False).new_page()
    page.goto(report.url)
    expect(page.locator(".toolbar")).to_be_hidden()
    expect(page.locator("#details .card")).to_have_count(len(report.cards))
    for card in page.locator("#details .card").all():
        expect(card).to_be_visible()
        expect(card.locator(".tabs")).to_be_hidden()
        expect(card.locator(".nav")).to_be_hidden()
    expect(page.locator("#HOLD .pane")).to_have_count(7)  # value, peers, exit, add, thesis, red team, data
    for pane in page.locator("#HOLD .pane").all():
        expect(pane).to_be_visible()
    page.context.close()


def test_the_page_and_an_open_card_fit_a_phone_screen(browser, report):
    errors: list[str] = []
    page = new_page(browser, report.url, errors, viewport={"width": 375, "height": 740})
    width = "document.documentElement.scrollWidth <= innerWidth"
    assert page.evaluate(width)
    open_card(page, "HOLD")
    expect(page.locator("#details")).to_be_in_viewport(ratio=1)  # after the slide-in transition
    page.context.close()
    assert errors == []


@pytest.mark.parametrize(
    ("panel", "line"),
    [("method", "This buffer is the margin of safety."), ("safety", "Your PC uploads the reports to Vercel.")],
)
def test_a_header_button_opens_its_panel_and_escape_the_close_button_or_a_click_outside_close_it(page, panel, line):
    text = page.get_by_text(line)
    expect(text).to_be_hidden()
    for close in (
        lambda: page.keyboard.press("Escape"),
        lambda: page.click(f"#{panel} [aria-label=Close]"),
        lambda: page.mouse.click(5, 5),
    ):
        page.click(f"#{panel}-btn")
        expect(text).to_be_in_viewport()
        close()
        expect(text).to_be_hidden()


def test_the_site_index_opens_the_newest_review_and_the_date_menu_opens_another_with_the_same_card(browser, report):
    errors: list[str] = []
    today, last = mock_run.TODAY.isoformat(), mock_run.LAST_RUN.isoformat()
    page = new_page(browser, report.site + "index.html#HOLD", errors)
    expect(page).to_have_url(re.compile(rf"/site/{today}\.html#HOLD$"))
    expect(page.locator(OPEN)).to_have_id("HOLD")
    expect(page.locator("#run")).to_have_value(today)
    page.select_option("#run", last)
    expect(page).to_have_url(re.compile(rf"/site/{last}\.html#HOLD$"))
    expect(page.locator(OPEN)).to_have_id("HOLD")
    expect(page.locator("#run")).to_have_value(last)
    expect(page.locator(".run-date")).to_be_hidden()
    page.context.close()
    assert errors == []
