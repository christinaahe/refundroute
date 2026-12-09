from decimal import Decimal

import pytest

from worldwise.calculator import CalculationError, calculate, flat_rate_duty
from worldwise.policy import Policy
from worldwise.schemas import ComparisonProposal
from tests.conftest import make_proposal


def calc(policy, **overrides):
    return calculate(ComparisonProposal.model_validate(make_proposal(**overrides)), policy)


def line(lines, prefix):
    return next(item for item in lines if item.label.startswith(prefix))


def test_us_total_adds_checked_sales_tax(policy):
    r = calc(policy)
    assert r.us_total_usd == Decimal("3266.25")  # 3000 × 1.08875
    assert line(r.us_lines, "Sales tax").kind == "sourced"


def test_france_price_converted_vat_not_added(policy):
    r = calc(policy)
    assert line(r.dest_lines, "France list price").low == Decimal("2700.00")  # 2500 × 1.08


def test_refund_range_from_verified_fees(policy):
    r = calc(policy)
    refund = line(r.dest_lines, "VAT refund")
    # VAT in €2,500 at 20% = €416.67; keep 60–75% of it; × 1.08
    assert (refund.low, refund.high) == (Decimal("-337.50"), Decimal("-270.00"))
    assert r.refund_status == "estimated"


def test_refund_bounded_when_fees_unverified(policy_raw):
    policy_raw["countries"]["fr"]["fee_share"]["verified"] = False
    r = calc(Policy(policy_raw))
    refund = line(r.dest_lines, "VAT refund")
    assert r.refund_status == "bounded"
    assert (refund.low, refund.high) == (Decimal("-450.00"), Decimal("0"))  # full VAT €416.67 × 1.08


def test_refund_not_calculated_when_vat_rate_unverified(policy_raw):
    policy_raw["countries"]["fr"]["vat_rate"]["verified"] = False
    r = calc(Policy(policy_raw))
    assert r.refund_status == "not_calculated"
    assert r.dest_net_low_usd is None  # unknown, not zero
    assert any("VAT refund" in x for x in r.not_included)


def test_quoted_refund_overrides_estimate(policy):
    r = calc(policy, quoted_refund_eur="300")
    assert r.refund_status == "user_quoted"
    assert line(r.dest_lines, "VAT refund").low == Decimal("-324.00")


@pytest.mark.parametrize(
    "overrides, reason",
    [
        ({"fr_price_eur": "100.00", "us_price_usd": "120"}, "must be over €100.00"),
        ({"shop_offers_tax_free": "no"}, "does not offer tax-free"),
    ],
)
def test_ineligible_refund_is_zero_with_reason(policy, overrides, reason):
    r = calc(policy, **overrides)
    assert r.refund_status == "not_eligible"
    refund = line(r.dest_lines, "VAT refund")
    assert refund.low == refund.high == 0
    assert reason in refund.note


def test_same_store_total_can_make_small_item_eligible(policy):
    r = calc(policy, fr_price_eur="80.00", us_price_usd="90", same_store_total_eur="150.00")
    assert r.refund_status == "estimated"


def test_unknown_shop_participation_puts_floor_at_zero(policy):
    r = calc(policy, shop_offers_tax_free="unknown")
    assert line(r.dest_lines, "VAT refund").high == 0
    assert any("Not confirmed" in a for a in r.assumptions)


def test_customs_within_flat_band(policy):
    r = calc(policy, fr_price_eur="1200.00")  # $1,296 → (1296 − 800) × 3%
    customs = line(r.dest_lines, "US customs")
    assert r.customs_status == "estimated"
    assert customs.low == customs.high == Decimal("14.88")


def test_customs_none_due_under_exemption(policy):
    r = calc(policy, fr_price_eur="500.00")
    assert r.customs_status == "none_due"


def test_customs_is_marginal_to_other_purchases(policy):
    r = calc(policy, fr_price_eur="500.00", other_purchases_usd="900")  # duty(1440) − duty(900) = 19.20 − 3.00
    assert line(r.dest_lines, "US customs").low == Decimal("16.20")


def test_customs_above_band_is_partial_and_open_ended(policy):
    r = calc(policy)  # $2,700: 900 above the $1,800 ceiling
    flat = line(r.dest_lines, "US customs duty on return (flat-rate part)")
    above = line(r.dest_lines, "US duty on the $900.00 above $1,800.00")
    assert r.customs_status == "partial" and r.above_band_usd == Decimal("900.00")
    assert flat.low == flat.high == Decimal("30.00")
    assert above.kind == "not_calculated" and above.low is None and above.high is None
    assert r.dest_net_high_usd is None and r.savings_low_usd is None  # the full cost stays unknown
    assert r.dest_net_low_usd == Decimal("2392.50")  # 2700 − 337.50 + 30
    assert r.savings_before_duty_high_usd == Decimal("873.75")
    assert "before US duty on the $900.00 above $1,800.00" in r.headline
    assert any("$900.00 of value above $1,800.00" in n for n in r.not_included)


def test_user_duty_rate_completes_the_estimate(policy):
    r = calc(policy, duty_rate_percent="10")  # $900 above the band at 10% = $90
    above = line(r.dest_lines, "US duty on the $900.00 above $1,800.00 (10%, your rate)")
    assert r.customs_status == "user_rate" and above.kind == "user" and above.low == above.high == Decimal("90.00")
    assert r.dest_net_low_usd == Decimal("2482.50")  # 2700 − 337.50 + 30 + 90
    assert r.dest_net_high_usd is not None and r.savings_low_usd is not None
    assert r.savings_before_duty_low_usd == r.savings_low_usd  # nothing left out
    assert any("rate you entered" in a for a in r.assumptions)


def test_customs_not_calculated_when_unverified(policy_raw):
    policy_raw["us_flat_duty_rate"]["verified"] = False
    r = calc(Policy(policy_raw), fr_price_eur="1200.00")
    assert r.customs_status == "not_calculated"
    assert r.dest_net_high_usd is None


def test_full_headline_when_everything_known(policy):
    r = calc(policy, fr_price_eur="1200.00", us_price_usd="1500")
    # US 1500 × 1.08875 = 1633.13; FR 1296 − (129.60..162.00) + 14.88
    assert r.us_total_usd == Decimal("1633.13")
    assert (r.dest_net_low_usd, r.dest_net_high_usd) == (Decimal("1148.88"), Decimal("1181.28"))
    assert (r.savings_low_usd, r.savings_high_usd) == (Decimal("451.85"), Decimal("484.25"))
    assert r.headline.startswith("France is cheaper by $451.85–$484.25")


def test_us_cheaper_headline(policy):
    r = calc(policy, fr_price_eur="1200.00", us_price_usd="900", us_tax_mode="included")
    assert r.headline.startswith("The US is cheaper")


def test_unknown_tax_location_is_not_calculated(policy):
    r = calc(policy, us_tax_location="Boise, ID")
    assert r.us_total_usd == Decimal("3000.00")
    assert line(r.us_lines, "Sales tax").kind == "not_calculated"
    assert any("Boise" in x for x in r.not_included)


def test_user_rate_and_omitted_tax(policy):
    assert calc(policy, us_tax_mode="rate", us_tax_rate_percent="10").us_total_usd == Decimal("3300.00")
    omitted = calc(policy, us_tax_mode="omitted")
    assert omitted.us_total_usd == Decimal("3000.00")
    assert any("sales tax" in x for x in omitted.not_included)


def test_user_fx_override(policy):
    r = calc(policy, usd_per_eur="1.20")
    assert line(r.dest_lines, "France list price").low == Decimal("3000.00")


def test_no_fx_is_an_error(policy_raw):
    policy_raw["fx_usd_per_eur"]["verified"] = False
    with pytest.raises(CalculationError):
        calc(Policy(policy_raw))


def test_flat_rate_duty_function():
    args = (Decimal("800"), Decimal("1000"), Decimal("0.03"))
    assert flat_rate_duty(Decimal("700"), *args) == 0
    assert flat_rate_duty(Decimal("1300"), *args) == Decimal("15.00")
    assert flat_rate_duty(Decimal("5000"), *args) == Decimal("30.00")


def test_citations_only_for_sources_used(policy):
    urls = {c.url for c in calc(policy, us_tax_mode="omitted").citations}
    assert "https://example.test/0.08875" not in urls
    assert "https://example.test/0.20" in urls


def test_real_policy_runs_and_marks_unverified_vat(real_policy):
    """With the committed policy.json: the VAT rate is unverified, so no refund estimate."""
    r = calc(real_policy)
    assert r.refund_status in {"not_calculated", "bounded", "estimated"}
    if not real_policy.country("fr").get("vat_rate"):
        assert r.refund_status == "not_calculated"


def test_headline_when_both_bounds_unknown(policy_raw):
    policy_raw["countries"]["fr"]["vat_rate"]["verified"] = False
    r = calc(Policy(policy_raw))  # refund unknown, customs partial
    assert (r.dest_net_low_usd, r.dest_net_high_usd) == (None, None)
    assert "at least $2,730.00" in r.headline  # 2700 + 30 duty


def test_assumed_fees_are_labeled_as_assumption(policy_raw):
    policy_raw["countries"]["fr"]["fee_share"]["basis"] = "assumption"
    r = calc(Policy(policy_raw))
    refund = line(r.dest_lines, "VAT refund")
    assert refund.kind == "assumption"
    assert (refund.low, refund.high) == (Decimal("-337.50"), Decimal("-270.00"))  # same math, different label
    assert any("Refund fees in France are an assumption" in a for a in r.assumptions)


def test_tariff_caveat_only_when_duty_is_owed(policy):
    caveat = "tariffs in force after July 24, 2026"
    assert any(caveat in a for a in calc(policy, fr_price_eur="1200.00").assumptions)
    assert not any(caveat in a for a in calc(policy, fr_price_eur="500.00").assumptions)


def test_nyc_clothing_under_110_is_exempt(policy):
    r = calc(policy, us_price_usd="95", fr_price_eur="80.00", item_category="clothing_footwear")
    assert r.us_total_usd == Decimal("95.00")
    assert "exempt" in line(r.us_lines, "Sales tax").label


def test_nyc_clothing_at_110_is_taxed(policy):
    r = calc(policy, us_price_usd="110", fr_price_eur="90.00", item_category="clothing_footwear")  # "less than $110" only
    assert r.us_total_usd == Decimal("119.76")  # 110 × 1.08875 = 119.7625


def test_cheap_handbag_is_taxed(policy):
    r = calc(policy, us_price_usd="95", fr_price_eur="80.00", item_category="other")
    assert r.us_total_usd == Decimal("103.43")  # 95 × 1.08875 = 103.43125


# --- At-a-glance fields for the result page: verdict, eligibility rows, checklist stages ---

from worldwise.calculator import _verdict, round_down_nice, round_nice  # noqa: E402


@pytest.mark.parametrize("amount, nice", [("906.40", 900), ("948", 940), ("1234.56", 1200), ("57.30", 57), ("100", 100), ("12999", 12000)])
def test_round_down_nice_never_rounds_up(amount, nice):
    assert round_down_nice(Decimal(amount)) == nice


@pytest.mark.parametrize("amount, nice", [("467.05", 470), ("1234", 1200), ("1250", 1300), ("57.30", 57), ("99.6", 100), ("925", 930)])
def test_round_nice(amount, nice):
    assert round_nice(Decimal(amount)) == nice


def test_verdict_shows_midpoint_with_range_below(policy):
    r = calc(policy, fr_price_eur="1200.00", us_price_usd="1500")  # saves $451.85–$484.25, midpoint $468.05
    assert (r.verdict.tone, r.verdict.text) == ("save", "Save about $470 in France")
    assert r.verdict.range_text == "Estimated range: save $452 to $484"


@pytest.mark.parametrize("low, high, tone, text, rng", [
    ("900", "950", "save", "Save about $930 in Paris", "Estimated range: save $900 to $950"),
    ("900", "900", "save", "Save about $900 in Paris", ""),  # exact: no range line
    ("-300", "-120.50", "more", "Costs about $210 more in Paris", "Estimated range: $121 to $300 more"),
    ("-40", "60", "save", "Save about $10 in Paris", "Estimated range: $40 more to $60 saved"),
    ("-5", "8", "even", "About the same price in Paris", "Estimated range: $5 more to $8 saved"),
    ("200", None, "save", "Save at least $200 in Paris", ""),
    (None, "873.75", "unknown", "Could save up to $870 in Paris", ""),
    (None, None, "unknown", "Not enough information to compare yet", ""),
])
def test_verdict_cases(low, high, tone, text, rng):
    v = _verdict(None if low is None else Decimal(low), None if high is None else Decimal(high), where="in Paris")
    assert (v.tone, v.text, v.range_text) == (tone, text, rng)


@pytest.mark.parametrize("overrides", [
    {"fr_price_eur": "100.00", "us_price_usd": "120"},
    {"shop_offers_tax_free": "no"},
])
def test_eligibility_rows_agree_with_refund(policy, overrides):
    r = calc(policy, **overrides)
    assert r.refund_status == "not_eligible"
    assert sum(c.status == "fail" for c in r.eligibility) == 1


def test_eligibility_rows_when_eligible_or_unknown(policy):
    assert all(c.status == "pass" for c in calc(policy).eligibility)
    unknown = calc(policy, shop_offers_tax_free="unknown").eligibility
    assert [c.status for c in unknown].count("unknown") == 1
    small = calc(policy, fr_price_eur="80.00", us_price_usd="90", same_store_total_eur="150.00").eligibility
    assert next(c for c in small if "spent" in c.label).note.startswith("€150.00: your total in that shop")


def test_timeline_stages_in_travel_order(policy):
    r = calc(policy)
    assert [s.stage for s in r.timeline] == ["shop", "leaving", "arriving_us"]
    assert "PABLO" in r.timeline[0].items[0] and "third month" in r.timeline[1].items[0]  # from fr-detaxe-pablo.md
    us = " ".join(r.timeline[2].items)
    assert "6059B" in us and "$800.00" in us and "48+ hours" in us and "$1,800.00" in us
    ineligible = calc(policy, shop_offers_tax_free="no")
    assert [s.stage for s in ineligible.timeline] == ["arriving_us"]


def test_age_and_stay_are_not_checked_only_noted(policy):
    # Decided 2026-12-08: no age/stay questions or gates; the result tells the traveler to check them.
    r = calc(policy)
    assert r.refund_status == "estimated" and line(r.dest_lines, "VAT refund").high < 0  # low end not zeroed
    assert not any("older" in c.label or "stay" in c.label.lower() for c in r.eligibility)
    assert any("doesn't check the traveler rules" in a and "16 or older" in a for a in r.assumptions)


def test_shop_assumed_to_offer_tax_free_sales(policy):
    values = make_proposal()
    values["destinations"][0].pop("shop_offers_tax_free")
    r = calculate(ComparisonProposal.model_validate(values), policy)
    assert r.refund_status == "estimated" and line(r.dest_lines, "VAT refund").high < 0  # a refund, not a 0-floor range
    shop = next(c for c in r.eligibility if "tax-free" in c.label)
    assert shop.status == "pass" and shop.note.startswith("Assumed")


def test_eligibility_rows_for_other_countries(policy):
    no_refund = calc(policy, country="th", fr_price_eur="30000", usd_per_eur="0.03")
    assert [c.status for c in no_refund.eligibility] == ["fail"] and no_refund.verdict.text.endswith("in Thailand")
    spain = calc(policy, country="es", fr_price_eur="1000")
    assert any(c.status == "unknown" and "not verified" in c.note for c in spain.eligibility)
    assert [s.title for s in spain.timeline] == ["In the shop", "Leaving Spain", "Arriving in the US"]
    assert "DER" in spain.timeline[0].items[0]


def test_every_destination_has_sourced_checklist_steps():
    # Each destination's steps name the rule file they come from; that file must exist.
    import pathlib, re
    from worldwise.calculator import DESTINATION_STEPS
    src = pathlib.Path("worldwise/calculator.py").read_text()
    assert set(DESTINATION_STEPS) == {"fr", "it", "es", "nl", "de", "jp", "kr", "th"}
    for code in DESTINATION_STEPS:
        name = re.search(rf'"{code}": \(\[.*?# ({code}-[\w-]+\.md)', src, re.S).group(1)
        assert pathlib.Path("data/rules", name).exists(), name
