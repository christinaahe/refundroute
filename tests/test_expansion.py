"""Multi-destination comparisons, ranking, suggestions, multi-currency FX, and the price-search throttle.

Destination numbers here are test-only fixtures (conftest.FULL_POLICY), not real policy values.
"""

import json
from decimal import Decimal

from refundroute import prices
from refundroute.approval import approve
from refundroute.calculator import calculate
from refundroute.fx import current_rate
from refundroute.policy import Policy
from refundroute.ranking import rank_items, rank_places
from refundroute.rules import RuleCorpus
from refundroute.schemas import ComparisonProposal
from refundroute.tools import Toolbox
from tests.conftest import _set, make_proposal


def multi(*dests, **overrides):
    p = make_proposal(**overrides)
    p["destinations"] = [dict(d) for d in dests]
    return p


# Prices under the $1,800 flat-rate ceiling, so customs is fully estimated and rows are rankable.
FR = {"country": "fr", "price_local": "1200", "price_provenance": "user", "shop_offers_tax_free": "yes"}
IT = {"country": "it", "price_local": "1100", "price_provenance": "user", "shop_offers_tax_free": "yes"}
JP = {"country": "jp", "price_local": "180000", "price_provenance": "user", "shop_offers_tax_free": "yes"}
GB = {"country": "gb", "price_local": "1000", "price_provenance": "user"}
ES = {"country": "es", "price_local": "1150", "price_provenance": "user"}


def result_for(policy, dest, **overrides):
    p = ComparisonProposal.model_validate(multi(dest, **overrides))
    return calculate(p, policy)


# --- calculator, destination-generic ---


def test_france_unchanged_through_destinations(policy):
    r = result_for(policy, FR)
    assert r.country == "fr" and r.dest_lines[0].low == Decimal("1296.00")  # 1200 × 1.08
    assert r.dest_lines[1].label == "VAT refund (détaxe)"


def test_non_euro_destination_uses_its_currency(policy):
    r = result_for(policy, JP)
    assert r.currency == "JPY"
    assert r.dest_lines[0].low == Decimal("1170.00")  # 180,000 × 0.0065
    assert "¥180,000" in r.dest_lines[0].label
    assert r.refund_status == "estimated"


def test_country_minimum_and_age_rules(policy):
    # Italy (test numbers): at least €50, age 18+.
    assert result_for(policy, IT, age_16_or_over=False).refund_status == "not_eligible"  # age 15 < 18
    small = {**IT, "price_local": "40"}
    r = result_for(policy, small, us_price_usd="60")
    assert r.refund_status == "not_eligible" and "at least €50.00" in r.dest_lines[1].note


def test_age_question_follows_the_destinations(catalog, policy):
    # "Are you N or older?" is asked per minimum age of the countries on the card (FR 16, test-only IT 18).
    def missing(p):
        _, errors, _ = approve(p, policy, catalog)
        return [e for e in errors if "or older?" in e]

    assert missing(multi(FR, age_16_or_over=None)) == ["Please answer at the top of the card: Are you 16 or older?"]
    both = missing(multi(FR, IT, age_16_or_over=None))
    assert len(both) == 2 and "16 or older" in both[0] and "18 or older" in both[1]
    assert missing(multi(ES, age_16_or_over=None)) == []  # no verified minimum age: nothing to ask
    # Old for Italy but not France's question: only the answered ones count.
    r = result_for(policy, IT, age_at_least={16: True, 18: False})
    assert r.refund_status == "not_eligible" and "18 or older" in r.dest_lines[1].note


def test_no_refund_scheme_is_zero_with_citation(policy):
    r = result_for(policy, GB)
    assert r.refund_status == "no_scheme" and r.dest_lines[1].low == 0 and r.dest_lines[1].source_url


def test_unverified_country_refund_not_calculated(policy_raw):
    policy_raw["fx_usd_per_eur"]["verified"] = True
    r = result_for(Policy(policy_raw), ES)
    assert r.refund_status == "not_calculated" and r.savings_high_usd is None  # best case unknown; worst case assumes no refund
    assert any("Spain" in n for n in r.not_included)


def test_stay_in_days_compared_conservatively(policy):
    assert result_for(policy, FR, stay_under_6_months=False).refund_status == "not_eligible"  # 200 days > 6 × 31
    near = ComparisonProposal.model_validate(multi(FR) | {"stay_days": 175})  # between 6 × 28 and 6 × 31
    r = calculate(near, policy)
    assert r.refund_status == "estimated" and r.dest_lines[1].high == 0  # low end of refund (shown as high) is 0
    assert any("close to the limit" in a for a in r.assumptions)


# --- ranking ---


def test_ranking_by_guaranteed_saving(policy):
    results = [result_for(policy, d) for d in (FR, IT, JP, GB, ES)]
    ranking = rank_places(results)
    order = [row.country for row in ranking.ranked]
    lows = [row.savings_low_usd for row in ranking.ranked]
    assert lows == sorted(lows, reverse=True)
    assert "es" not in order and any(row.country == "es" and row.rank is None for row in ranking.unranked)
    assert ranking.ranked[0].rank == 1 and ranking.ranked[0].percent_low is not None


def test_ranking_top_n_and_tie_break(policy):
    results = [result_for(policy, d) for d in (FR, IT, JP)]
    ranking = rank_places(results, top_n=2)
    assert len(ranking.ranked) == 2 and ranking.unranked[0].rank == 3


def test_expensive_items_are_ranked_before_above_band_duty(policy):
    # Above $1,800 the duty depends on tariff classification, so the item is ranked on savings before that duty, flagged.
    r = result_for(policy, {**FR, "price_local": "2500"})
    assert r.customs_status == "partial" and r.savings_low_usd is None
    ranking = rank_places([r])
    row = ranking.ranked[0]
    assert row.before_duty and row.savings_low_usd == r.savings_before_duty_low_usd and row.above_band_usd == r.above_band_usd
    assert "before duty" in ranking.headline


def test_full_and_before_duty_rows_rank_together(policy):
    cheap = result_for(policy, {**FR, "price_local": "1000"})  # under the band: full savings known
    dear = result_for(policy, {**FR, "price_local": "2500"})
    rows = rank_places([cheap, dear]).ranked
    assert [r.before_duty for r in rows] == [False, True]  # the cheaper destination saves more and ranks first


def test_nothing_rankable_headline(policy_raw):
    r = result_for(Policy(policy_raw), ES)
    assert rank_places([r]).ranked == [] and "nothing is ranked" in rank_places([r]).headline


# --- approval: several destinations, per-row listing ticks ---


def test_multi_destination_approval_returns_ranking(catalog, policy):
    outcome, errors, _ = approve(multi(FR, IT, JP), policy, catalog)
    assert errors == [] and outcome["kind"] == "ranking" and len(outcome["result"].ranked) == 3


def test_each_searched_row_needs_its_own_tick(catalog, policy):
    searched = {**IT, "price_basis": "price_search", "price_url": "https://example.test/it", "price_provenance": "price_search"}
    _, errors, details = approve(multi(FR, searched), policy, catalog)
    assert any("Italy" in e and "same item" in e for e in errors)
    outcome, errors, _ = approve(multi(FR, {**searched, "listing_confirmed": True}), policy, catalog)
    assert errors == [] and outcome["kind"] == "ranking"


def test_duplicate_country_rejected(catalog, policy):
    _, errors, _ = approve(multi(FR, FR), policy, catalog)
    assert any("only once" in e for e in errors)


def test_missing_fx_skips_only_that_destination(catalog, policy_raw):
    del policy_raw["fx_usd_per_jpy"]
    outcome, errors, _ = approve(multi(FR, JP), Policy(policy_raw), catalog)
    assert errors == [] and [r.country for r in outcome["result"].ranked] == ["fr"]
    skipped = outcome["result"].unranked[0]
    assert skipped.country == "jp" and "JPY" in skipped.reason and skipped.result is None
    _, errors, _ = approve(multi(JP), Policy(policy_raw), catalog)  # nothing left to calculate
    assert errors and "JPY" in errors[0]


# --- suggestions ---


def test_suggest_uses_only_verified_catalog_prices(catalog):
    # Fixture: chanel-classic-flap-medium has US + FR verified; -large has only US (not suggestible).
    found = catalog.suggest("handbags")
    ids = [i["id"] for i in found["items"]]
    assert "chanel-classic-flap-medium" in ids and "chanel-classic-flap-large" not in ids


def test_propose_suggestions_only_with_suggested_ids(catalog, policy):
    box = Toolbox(catalog, policy, RuleCorpus())
    box.user_text = "I live in NYC. Which handbags have the biggest savings?"
    args = {"category": "handbags", "product_ids": ["chanel-classic-flap-medium"], "us_tax_mode": "location",
            "us_tax_location": "New York City", "provenance": {}}
    out = json.loads(box.run("propose_suggestions", args))
    assert out["status"] == "invalid" and "suggest_items" in out["errors"][0]
    box.run("suggest_items", {"category": "handbags"})
    assert json.loads(box.run("propose_suggestions", args))["status"] == "pending_user_approval"


def test_suggestions_approval_ranks_items_by_best_destination(catalog, policy):
    _set(catalog.get("lv-neverfull-mm"), "it", 1400, "https://example.test/lv-it")  # cheaper than its FR price
    payload = {"category": "handbags", "product_ids": ["chanel-classic-flap-medium", "lv-neverfull-mm", "chanel-classic-flap-large"],
               "us_tax_mode": "location", "us_tax_location": "New York City", "age_at_least": {"16": True, "18": True}, "stay_days": 10, "provenance": {}}
    outcome, errors, _ = approve(payload, policy, catalog)
    assert errors == [] and outcome["kind"] == "suggestions"
    result = outcome["result"]
    assert [s.rank for s in result.ranked] == list(range(1, len(result.ranked) + 1))
    lv = next(s for s in result.ranked if s.product_id == "lv-neverfull-mm")
    assert lv.best.country in ("fr", "it")
    assert any(s.product_id == "chanel-classic-flap-large" and s.best is None for s in result.unranked)


def test_rank_items_headline_mentions_percent(policy):
    r = result_for(policy, FR)
    out = rank_items([("x", "Bag X", [r])], "handbags")
    assert "%" in out.headline and out.ranked[0].best.country == "fr"


# --- multi-currency FX ---


def test_fx_fallback_per_currency(policy):
    assert current_rate(policy, "JPY").usd_per_unit == Decimal("0.0065")
    assert current_rate(policy, "KRW") is None  # no stored KRW rate in the fixture


def test_real_policy_new_fx_fallbacks_unverified(real_policy):
    for cur in ("JPY", "GBP", "KRW", "CHF"):
        assert real_policy.get(f"fx_usd_per_{cur.lower()}") is None  # stored but not yet verified by a person


def test_real_policy_new_countries_have_no_verified_numbers(real_policy):
    for code in ("it", "es", "nl", "jp", "gb", "kr", "ch"):
        c = real_policy.country(code)
        assert c.get("vat_rate") is None and c.flag("refund_available") is None and c.fee_share() is None


# --- price search: many markets, throttle ---


def test_search_many_markets(monkeypatch):
    seen = []

    def fetch(query, market):
        seen.append(market)
        return {"data": {"products": [{"offers": [{"price": 10, "currency": prices.MARKETS[market], "seller": "Shop", "url": f"https://x/{market}"}]}]}}

    out = prices.search_many("Brand", {"us": "q", "it": "q", "jp": "q", "xx": "q"}, fetch)
    assert set(out) == {"us", "it", "jp"} and sorted(seen) == ["it", "jp", "us"]


def test_rate_limiter_waits_for_the_window():
    clock = {"t": 0.0}
    slept = []

    def sleep(s):
        slept.append(s)
        clock["t"] += s

    limiter = prices.RateLimiter(6, 60, clock=lambda: clock["t"], sleep=sleep)
    for _ in range(6):
        assert limiter.acquire() == 0
    waited = limiter.acquire()  # the 7th waits until the first slot frees
    assert waited >= 60 - 0.01 and slept


def test_search_prices_tool_accepts_market_queries(catalog, policy):
    calls = []

    def fetch(query, market):
        calls.append(market)
        return {"data": {"products": []}}

    box = Toolbox(catalog, policy, RuleCorpus(), price_fetch=fetch)
    out = json.loads(box.run("search_prices", {"brand": "Longchamp", "queries": {"us": "a", "it": "b", "kr": "c"}}))
    assert set(calls) == {"us", "it", "kr"} and "how_to_use" in out
