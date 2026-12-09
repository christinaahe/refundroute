"""Multi-destination comparisons, ranking, multi-currency FX, and the price-search throttle.

Destination numbers here are test-only fixtures (conftest.FULL_POLICY), not real policy values.
"""

import json
from decimal import Decimal

from worldwise import prices
from worldwise.approval import approve
from worldwise.calculator import calculate
from worldwise.fx import current_rate
from worldwise.policy import Policy
from worldwise.ranking import rank_places
from worldwise.rules import RuleCorpus
from worldwise.schemas import ComparisonProposal
from worldwise.tools import Toolbox
from tests.conftest import make_proposal


def multi(*dests, **overrides):
    p = make_proposal(**overrides)
    p["destinations"] = [dict(d) for d in dests]
    return p


# Prices under the $1,800 flat-rate ceiling, so customs is fully estimated and rows are rankable.
FR = {"country": "fr", "price_local": "1200", "price_provenance": "user", "shop_offers_tax_free": "yes"}
IT = {"country": "it", "price_local": "1100", "price_provenance": "user", "shop_offers_tax_free": "yes"}
JP = {"country": "jp", "price_local": "180000", "price_provenance": "user", "shop_offers_tax_free": "yes"}
TH = {"country": "th", "price_local": "30000", "price_provenance": "user"}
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


def test_country_minimum(policy):
    # Italy (test numbers): at least €50.
    small = {**IT, "price_local": "40"}
    r = result_for(policy, small, us_price_usd="60")
    assert r.refund_status == "not_eligible" and "at least €50.00" in r.dest_lines[1].note


def test_no_refund_scheme_is_zero_with_citation(policy):
    r = result_for(policy, TH)
    assert r.refund_status == "no_scheme" and r.dest_lines[1].low == 0 and r.dest_lines[1].source_url


def test_unverified_country_refund_not_calculated(policy_raw):
    policy_raw["fx_usd_per_eur"]["verified"] = True
    r = result_for(Policy(policy_raw), ES)
    assert r.refund_status == "not_calculated" and r.savings_high_usd is None  # best case unknown; worst case assumes no refund
    assert any("Spain" in n for n in r.not_included)


def test_refund_table_gives_the_tier_amount(policy_raw):
    from tests.conftest import _country
    policy_raw["countries"]["th"] = _country("Thailand", "THB", ["thailand"], vat="0.07", minimum="2000", comparison="at_least")
    policy_raw["countries"]["th"]["refund_schedule"] = {
        "tiers": [{"from": "2000", "refund": "80"}, {"from": "100000", "refund": "5980"}, {"from": "104000", "refund": "6240"}],
        "above_from": "200000", "above_share_of_price": "0.061",
        "source": "https://example.test/table", "checked": "2026-12-08", "verified": True,
    }
    policy = Policy(policy_raw)
    cp = policy.country("th")
    assert cp.refund_for(Decimal("1999")).value == 0
    assert cp.refund_for(Decimal("103999.99")).value == Decimal("5980")
    assert cp.refund_for(Decimal("104000")).value == Decimal("6240")
    assert cp.refund_for(Decimal("250000")).value == Decimal("15250.000")  # 6.1% of the price
    r = result_for(policy, {"country": "th", "price_local": "100000", "price_provenance": "user"})
    refund = r.dest_lines[1]
    assert r.refund_status == "estimated" and refund.kind == "sourced"
    assert refund.low == refund.high == Decimal("-179.40")  # ฿5,980 × 0.03
    policy_raw["countries"]["th"]["refund_schedule"]["verified"] = False  # unverified table: falls back to the bounded range
    assert result_for(Policy(policy_raw), {"country": "th", "price_local": "100000", "price_provenance": "user"}).refund_status == "bounded"


def test_minimum_measured_before_tax(policy_raw):
    policy_raw["countries"]["jp"]["min_purchase_local"]["measured"] = "excl_tax"  # ¥5,000 before the 10% tax
    policy = Policy(policy_raw)
    jp = lambda price: {"country": "jp", "price_local": price, "price_provenance": "user"}
    below = result_for(policy, jp("5400"))  # ¥4,909 before tax
    assert below.refund_status == "not_eligible" and "before tax" in below.dest_lines[1].note
    assert result_for(policy, jp("5500")).refund_status != "not_eligible"  # exactly ¥5,000 before tax


def test_per_receipt_minimum_lists_the_one_receipt_assumption(policy_raw):
    policy_raw["countries"]["it"]["min_purchase_local"]["scope"] = "per invoice"
    r = result_for(Policy(policy_raw), IT)
    assert any("single receipt" in a for a in r.assumptions)
    assert not any("single receipt" in a for a in result_for(Policy(policy_raw), FR).assumptions)  # France: per shop, per day


def test_refund_table_per_receipt_and_claim_minimum(policy_raw):
    from tests.conftest import _country
    th = _country("Thailand", "THB", ["thailand"], minimum="2000", comparison="at_least")  # no verified VAT rate: the table doesn't need it
    th["refund_schedule"] = {"tiers": [{"from": "2000", "refund": "80"}, {"from": "10000", "refund": "500"}],
                             "source": "https://example.test/table", "checked": "2026-12-08", "verified": True}
    th["min_claim_total_local"] = {"value": "5000", "source": "https://example.test/claim", "checked": "2026-12-08", "verified": True}
    policy_raw["countries"]["th"] = th
    policy = Policy(policy_raw)
    # ฿4,000 item on a ฿10,000 receipt: the receipt's ฿500 refund, 40% of it for this item.
    r = result_for(policy, {"country": "th", "price_local": "4000", "same_store_total_local": "10000", "price_provenance": "user"})
    assert r.refund_status == "estimated" and r.dest_lines[1].low == r.dest_lines[1].high == Decimal("-6.00")  # ฿200 × 0.03
    # A ฿3,000 shop total is under the ฿5,000 claim minimum: other shops may make it up, so the low end is 0.
    small = result_for(policy, {"country": "th", "price_local": "3000", "price_provenance": "user"})
    assert small.dest_lines[1].high == 0 and small.dest_lines[1].low < 0
    assert any("5,000" in a for a in small.assumptions)


# --- ranking ---


def test_ranking_by_midpoint_saving(policy):
    results = [result_for(policy, d) for d in (FR, IT, JP, TH, ES)]
    ranking = rank_places(results)
    order = [row.country for row in ranking.ranked]
    mids = [row.savings_mid_usd for row in ranking.ranked]
    assert mids == sorted(mids, reverse=True)
    assert all(row.savings_mid_usd == (row.savings_low_usd + row.savings_high_usd) / 2 for row in ranking.ranked)
    best = ranking.ranked[0]
    assert ranking.verdict.tone == "save" and ranking.verdict.text.endswith(f"in {best.country_name}")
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
    ranking = rank_places([r])
    assert ranking.ranked == [] and "nothing is ranked" in ranking.headline and ranking.verdict.tone == "unknown"


# --- approval: several destinations, per-row listing ticks ---


def test_multi_destination_approval_returns_ranking(policy):
    outcome, errors, _ = approve(multi(FR, IT, JP), policy)
    assert errors == [] and outcome["kind"] == "ranking" and len(outcome["result"].ranked) == 3


def test_each_searched_row_needs_its_own_tick(policy):
    searched = {**IT, "price_basis": "price_search", "price_url": "https://example.test/it", "price_provenance": "price_search"}
    _, errors, details = approve(multi(FR, searched), policy)
    assert any("Italy" in e and "same item" in e for e in errors)
    outcome, errors, _ = approve(multi(FR, {**searched, "listing_confirmed": True}), policy)
    assert errors == [] and outcome["kind"] == "ranking"


def test_duplicate_country_rejected(policy):
    _, errors, _ = approve(multi(FR, FR), policy)
    assert any("only once" in e for e in errors)


def test_missing_fx_skips_only_that_destination(policy_raw):
    del policy_raw["fx_usd_per_jpy"]
    outcome, errors, _ = approve(multi(FR, JP), Policy(policy_raw))
    assert errors == [] and [r.country for r in outcome["result"].ranked] == ["fr"]
    skipped = outcome["result"].unranked[0]
    assert skipped.country == "jp" and "JPY" in skipped.reason and skipped.result is None
    _, errors, _ = approve(multi(JP), Policy(policy_raw))  # nothing left to calculate
    assert errors and "JPY" in errors[0]


def test_fx_fallback_per_currency(policy):
    assert current_rate(policy, "JPY").usd_per_unit == Decimal("0.0065")
    assert current_rate(policy, "KRW") is None  # no stored KRW rate in the fixture


def test_real_policy_new_fx_fallbacks_unverified(real_policy):
    for cur in ("JPY", "KRW", "THB"):
        assert real_policy.get(f"fx_usd_per_{cur.lower()}") is None  # stored but not yet verified by a person


def test_real_policy_verification_state(real_policy):
    # Christina verified these on 2026-12-08; Thailand is still waiting for her check.
    for code in ("it", "es", "nl", "de", "jp", "kr"):
        c = real_policy.country(code)
        assert c.get("vat_rate") and c.flag("refund_available") and c.min_purchase()
        fees = c.fee_share()  # team decision 2026-12-08: France's 25-40% everywhere else, labeled as an assumption
        assert fees[0].basis == "assumption" and (fees[0].value, fees[1].value) == (Decimal("0.25"), Decimal("0.40"))
    th = real_policy.country("th")
    assert th.fee_share() is None  # Thailand uses its official refund table instead
    assert th.refund_for(Decimal("100000")) is None and th.min_claim_total() is None  # not yet verified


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


def test_search_prices_tool_accepts_market_queries(policy):
    calls = []

    def fetch(query, market):
        calls.append(market)
        return {"data": {"products": []}}

    box = Toolbox(policy, RuleCorpus(), price_fetch=fetch)
    out = json.loads(box.run("search_prices", {"brand": "Longchamp", "queries": {"us": "a", "it": "b", "kr": "c"}}))
    assert set(calls) == {"us", "it", "kr"} and "how_to_use" in out


def test_empty_markets_get_one_retry_hint(policy):
    box = Toolbox(policy, RuleCorpus(), price_fetch=lambda q, m: {"data": {"products": []}})
    first = json.loads(box.run("search_prices", {"brand": "Longchamp", "queries": {"us": "a", "it": "b"}}))
    assert first["no_offers_in"] == ["it", "us"] and "own words" in first["retry"]
    second = json.loads(box.run("search_prices", {"brand": "Longchamp", "queries": {"us": "a"}}))
    assert "retry" not in second  # the per-turn limit is reached: no third search is suggested

