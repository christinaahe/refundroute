import io
import json
from datetime import date
from decimal import Decimal

import worldwise.fx as fx
from worldwise.policy import Policy

REAL_FETCH = fx.fetch_live  # captured before the autouse fixture replaces it


def fake_api(monkeypatch, payload=None, error=None):
    def urlopen(url, timeout):
        if error:
            raise error
        return io.BytesIO(json.dumps(payload).encode())

    monkeypatch.setattr(fx.urllib.request, "urlopen", urlopen)


def test_live_rate_parsed(monkeypatch):
    fake_api(monkeypatch, {"date": "2026-12-04", "base": "EUR", "quote": "USD", "rate": 1.0801})
    quote = REAL_FETCH(today=date(2026, 12, 6))
    assert quote.usd_per_unit == Decimal("1.0801") and quote.as_of == "2026-12-04" and quote.live


def test_outage_returns_none(monkeypatch):
    fake_api(monkeypatch, error=OSError("down"))
    assert REAL_FETCH(today=date(2026, 12, 6)) is None


def test_implausible_or_stale_rate_rejected(monkeypatch):
    fake_api(monkeypatch, {"date": "2026-12-04", "rate": 108.01})
    assert REAL_FETCH(today=date(2026, 12, 6)) is None
    fake_api(monkeypatch, {"date": "2026-10-01", "rate": 1.08})
    assert REAL_FETCH(today=date(2026, 12, 6)) is None


def test_current_rate_falls_back_to_stored(policy):
    quote = fx.current_rate(policy)  # live fetch disabled by the autouse fixture
    assert quote.usd_per_unit == Decimal("1.08") and quote.live is False


def test_fallback_none_when_stored_rate_unverified(policy_raw):
    policy_raw["fx_usd_per_eur"]["verified"] = False
    assert fx.current_rate(Policy(policy_raw)) is None


def test_live_quote_used_and_labeled_in_result(policy):
    from worldwise.calculator import calculate
    from worldwise.schemas import ComparisonProposal
    from tests.conftest import make_proposal

    live = fx.FxQuote(Decimal("1.20"), "2026-12-04", fx.FRANKFURTER_URL, "ECB reference rate via Frankfurter (2026-12-04)", live=True)
    r = calculate(ComparisonProposal.model_validate(make_proposal()), policy, live)
    assert r.dest_lines[0].low == Decimal("3000.00")  # 2500 × 1.20
    assert any("latest ECB reference rate" in a for a in r.assumptions)
    assert any(c.url == fx.FRANKFURTER_URL for c in r.citations)


def test_one_failed_request_is_retried(monkeypatch, policy):
    calls = []
    live = fx.FxQuote(Decimal("0.00076"), "2026-12-10", fx.FRANKFURTER_URL, "ECB", live=True, currency="KRW")
    monkeypatch.setattr(fx, "fetch_live", lambda currency="EUR", today=None: calls.append(1) or (live if len(calls) > 1 else None))
    assert fx.current_rate(policy, "KRW") is live and len(calls) == 2


def test_recent_live_rate_kept_when_refresh_fails(monkeypatch, policy):
    live = fx.FxQuote(Decimal("0.00076"), "2026-12-10", fx.FRANKFURTER_URL, "ECB", live=True, currency="KRW")
    now = fx.time.monotonic()
    monkeypatch.setattr(fx, "_cache", {"KRW": (now - 2 * fx.CACHE_SECONDS, live)})  # expired, but under a day old
    assert fx.current_rate(policy, "KRW") is live
    monkeypatch.setattr(fx, "_cache", {"KRW": (now - fx.STALE_OK_SECONDS - 1, live)})
    assert fx.current_rate(policy, "KRW") is None  # too old, and the fixture has no stored KRW rate
