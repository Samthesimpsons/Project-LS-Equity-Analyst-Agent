"""Tests for lsea.data.fred, lsea.regime, the lsea regime command, and the Fed regime panel. The series are made up."""

import http.client
import io
import json
import urllib.error
from datetime import date, timedelta

import pytest
from test_report import make_run

from lsea import cli, pipeline
from lsea.cli import main
from lsea.data import cache
from lsea.data.cache import DataError
from lsea.data.fred import Series, load_series
from lsea.regime import Regime, balance_change, last_move, regime
from lsea.report import load_run, render

START = date(2026, 1, 1)


def days(values: list[float], step: int = 1) -> list[tuple[date, float]]:
    return [(START + timedelta(days=i * step), v) for i, v in enumerate(values)]


def series(name: str, values: list[tuple[date, float]]) -> Series:
    return Series(
        series=name, url=f"https://fred.stlouisfed.org/series/{name}", accessed=date(2026, 12, 11), values=values
    )


@pytest.mark.parametrize(
    ("values", "move"),
    [
        ([4.33] * 10 + [4.08] * 10, (-0.25, 10)),
        ([4.33] * 10 + [4.08] * 10 + [4.33] * 2, (0.25, 20)),  # a hike 2 days before the end still counts
        ([3.6] * 10 + [3.9] + [3.6] * 10, None),  # a one-day spike moves neither median
        ([3.6, 3.62, 3.58, 3.61] * 5, None),
    ],
)
def test_the_last_policy_move_needs_a_step_that_holds(values, move):
    found = last_move(days(values))
    if move is None:
        assert found is None
    else:
        assert found == (pytest.approx(move[0]), START + timedelta(days=move[1]))


def test_the_balance_change_is_over_13_weeks_or_none_without_that_history():
    weekly = days([100.0 + i for i in range(20)], step=7)
    assert balance_change(weekly) == pytest.approx(119 / 106 - 1)  # 13 weeks before week 19 is week 6
    assert balance_change(weekly[:13]) is None


@pytest.mark.parametrize(
    ("rate", "balance", "quadrants", "directions"),
    [
        ([4.0] * 10 + [3.75] * 10, [100.0] * 10 + [103.0] * 10, ["Q1"], ("falling", "increasing")),
        ([3.5] * 10 + [3.75] * 10, [100.0] * 10 + [103.0] * 10, ["Q2"], ("rising", "increasing")),
        ([4.0] * 10 + [3.75] * 10, [103.0] * 10 + [100.0] * 10, ["Q3"], ("falling", "decreasing")),
        ([3.5] * 10 + [3.75] * 10, [103.0] * 10 + [100.0] * 10, ["Q4"], ("rising", "decreasing")),
        ([3.5] * 10 + [3.75] * 10, [100.0] * 10 + [100.4] * 10, ["Q2", "Q4"], ("rising", "flat")),
        ([3.75] * 20, [100.0] * 10, ["Q1", "Q2", "Q3", "Q4"], ("flat", "flat")),
    ],
)
def test_the_quadrant_follows_the_rate_and_balance_directions(rate, balance, quadrants, directions):
    r = regime(series("DFF", days(rate)), series("WALCL", days(balance, step=7)))
    assert r.quadrants == quadrants and (r.rate_direction, r.balance_direction) == directions
    assert (r.rate, r.balance) == (rate[-1], balance[-1])
    assert [s.url for s in r.sources] == [
        "https://fred.stlouisfed.org/series/DFF",
        "https://fred.stlouisfed.org/series/WALCL",
    ]


class FakeFred:
    """Stands in for urllib.request.urlopen. It serves a CSV body, or raises an error."""

    def __init__(self, body: str = "", error: Exception | None = None):
        self.body, self.error, self.urls = body, error, []

    def __call__(self, url, timeout=None):
        self.urls.append(url)
        if self.error:
            raise self.error
        return io.BytesIO(self.body.encode())


@pytest.fixture
def fred(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")

    def serve(body: str = "", error: Exception | None = None) -> FakeFred:
        fake = FakeFred(body, error)
        monkeypatch.setattr("urllib.request.urlopen", fake)
        return fake

    return serve


def test_load_series_reads_the_csv_skips_missing_values_and_uses_the_cache(fred):
    fake = fred("observation_date,DFF\n2026-12-08,3.89\n2026-12-09,.\n2026-12-10,\n2026-12-11,3.88\n")
    s = load_series("DFF")
    assert s.values == [(date(2026, 12, 8), 3.89), (date(2026, 12, 11), 3.88)]
    assert s.url == "https://fred.stlouisfed.org/series/DFF"
    assert fake.urls[0].startswith("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF&cosd=")
    load_series("DFF")
    assert len(fake.urls) == 1


@pytest.mark.parametrize(
    ("body", "error", "message"),
    [
        ("<html>Error</html>", None, "the answer is not the CSV of DFF"),
        ("", None, "the answer is not the CSV of DFF"),
        ("observation_date,DFF\n2026-12-09,.\n", None, "FRED has no values for DFF"),
        ("", urllib.error.HTTPError("u", 503, "busy", {}, None), "HTTP 503"),  # ty: ignore[invalid-argument-type]
        ("", urllib.error.URLError("no route"), "no route"),
        ("", TimeoutError("timed out"), "TimeoutError: timed out"),
        ("", http.client.IncompleteRead(b""), "IncompleteRead"),
    ],
)
def test_load_series_raises_a_data_error_for_a_bad_answer(fred, body, error, message):
    fred(body, error)
    with pytest.raises(DataError, match=message):
        load_series("DFF")


def test_the_pipeline_and_the_cli_use_dff_and_walcl(monkeypatch, capsys):
    loaded = []

    def load(name: str, refresh: bool = False) -> Series:
        loaded.append((name, refresh))
        return series(name, days([3.75] * 20 if name == "DFF" else [100.0] * 20, step=1 if name == "DFF" else 7))

    monkeypatch.setattr(pipeline, "load_series", load)
    assert pipeline.fed_regime(refresh=True).quadrants == ["Q1", "Q2", "Q3", "Q4"]
    assert loaded == [("DFF", True), ("WALCL", True)]
    monkeypatch.setattr(cli, "fed_regime", lambda refresh=False: pipeline.fed_regime(refresh))
    assert main(["regime"]) == 0
    assert json.loads(capsys.readouterr().out)["rate"] == 3.75


def panel(run) -> str:
    page = render(run, *load_run(run))
    return page.split('<aside class="regime">')[1].split("</aside>")[0] if "regime" in page else ""


def test_the_report_shows_the_fed_panel_only_with_regime_json(tmp_path):
    run = make_run(tmp_path)
    assert '<aside class="regime">' not in render(run, *load_run(run))
    r = regime(
        series("DFF", days([3.5] * 10 + [3.75] * 10)), series("WALCL", days([103.0] * 10 + [100.0] * 10, step=7))
    )
    (run / "regime.json").write_text(r.model_dump_json())
    html = panel(run)
    assert "<h2>Fed regime</h2> <b>Q4</b>: policy rate 3.75% on 2026-01-20, rising (last move +0.25 points" in html
    assert "Fed balance sheet $0.00 trillion, decreasing (-2.91% in 13 weeks)." in html
    assert "<td>At most 20%, or stay out</td>" in html and "Information only. No action in this report uses it." in html
    assert "fits more than one quadrant" not in html
    flat = Regime.model_validate(
        r.model_dump()
        | {"last_move": None, "last_move_date": None, "rate_direction": "flat", "balance_change": None}
        | {"balance_direction": "flat", "quadrants": ["Q1", "Q2", "Q3", "Q4"]}
    )
    (run / "regime.json").write_text(flat.model_dump_json())
    html = panel(run)
    assert "<b>Q1 or Q2 or Q3 or Q4</b>" in html and "flat (no move in the data)" in html
    assert "flat (no change)" in html and "fits more than one quadrant" in html
