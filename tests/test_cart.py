from decimal import Decimal

from refundroute.cart import analyze
from refundroute.schemas import CartRequest
from tests.conftest import make_proposal


def item(brand="Brand", store="Shop A", **overrides):
    # Exchange rate 1:1 and tax left out, so the numbers are easy to follow.
    values = {"usd_per_eur": "1", "us_tax_mode": "omitted", "us_tax_location": None, "shop_offers_tax_free": "yes"} | overrides
    return {"proposal": make_proposal(**values), "brand": brand, "store": store}


def cart(policy, catalog, *items, **trip):
    request = CartRequest.model_validate({"items": list(items), "age_at_least": {16: True}, "stay_days": 10} | trip)
    result, errors = analyze(request, policy, catalog, None)
    assert errors == [], errors
    return result


def test_same_shop_items_count_together_toward_minimum(policy, catalog):
    a = dict(product_name="Scarf", us_price_usd="100", fr_price_eur="60")
    b = dict(product_name="Belt", us_price_usd="100", fr_price_eur="60")
    together = cart(policy, catalog, item(**a), item(**b))
    assert together.stores[0].meets_minimum is True and together.stores[0].planned_total_eur == Decimal("120")
    assert all(r.refund_low_usd > 0 for r in together.items)

    apart = cart(policy, catalog, item(**a), item(store="Shop B", **b))
    assert [s.meets_minimum for s in apart.stores] == [False, False]
    assert all(r.refund_low_usd == 0 for r in apart.items)
    shop = apart.stores[0]
    assert shop.short_by_eur == Decimal("40.01") and shop.refund_if_qualified_low_usd > 0
    assert "short of the €100.00 minimum" in shop.note


def test_shop_names_match_ignoring_case_and_spacing(policy, catalog):
    r = cart(policy, catalog, item(store="Zara  Rivoli", product_name="Scarf", us_price_usd="100", fr_price_eur="60"),
             item(store="zara rivoli", product_name="Belt", us_price_usd="100", fr_price_eur="60"))
    assert len(r.stores) == 1 and r.stores[0].meets_minimum is True


def test_customs_exemption_is_shared_across_the_trip(policy, catalog):
    # Each €600 item is under $800 alone, but together they are $1,200: 3% of $400 = $12.
    r = cart(policy, catalog, item(product_name="Coat", us_price_usd="900", fr_price_eur="600"),
             item(store="Shop B", product_name="Boots", us_price_usd="900", fr_price_eur="600"))
    assert r.customs.value_usd == Decimal("1200.00") and r.customs.duty_low_usd == Decimal("12.00")
    assert sum(i.duty_low_usd for i in r.items) == Decimal("12.00")  # shares add up


def test_other_purchases_use_up_the_exemption(policy, catalog):
    r = cart(policy, catalog, item(product_name="Coat", us_price_usd="900", fr_price_eur="600"), other_purchases_usd="500")
    assert r.customs.duty_low_usd == Decimal("9.00")  # (1100 − 800) × 3%


def test_plan_moves_items_that_are_cheaper_at_home(policy, catalog):
    r = cart(policy, catalog, item(product_name="Bag", us_price_usd="2000", fr_price_eur="1500"),
             item(store="Shop B", product_name="Tee", us_price_usd="50", fr_price_eur="500"))
    bag, tee = r.items
    assert bag.buy_in_france and not tee.buy_in_france
    assert "Cheaper at home" in tee.reason
    assert r.verdict.tone == "save" and r.verdict.text.endswith("by shopping in Paris")
    assert r.plan_us_total_usd == Decimal("2000") and r.customs.value_usd == Decimal("1500.00")  # the tee adds no duty


def test_plan_keeps_an_item_that_gets_its_shop_over_the_minimum(policy, catalog):
    # Alone, the €20 keyring is cheaper at home ($18). But it takes the shop to €110, which unlocks
    # the refund on the €90 wallet, so buying both in Paris is the better plan.
    wallet = item(product_name="Wallet", us_price_usd="95", fr_price_eur="90")
    keyring = item(product_name="Keyring", us_price_usd="18", fr_price_eur="20")
    r = cart(policy, catalog, wallet, keyring)
    assert all(i.buy_in_france for i in r.items)
    assert r.stores[0].meets_minimum is True
    alone = cart(policy, catalog, item(product_name="Keyring", us_price_usd="18", fr_price_eur="20"))
    assert not alone.items[0].buy_in_france


def test_same_shop_spending_outside_the_cart_counts(policy, catalog):
    r = cart(policy, catalog, item(product_name="Scarf", us_price_usd="100", fr_price_eur="60", same_store_total_eur="150"))
    assert r.stores[0].planned_total_eur == Decimal("150") and r.stores[0].meets_minimum is True


def test_brands_are_ranked_by_saving(policy, catalog):
    r = cart(policy, catalog, item(brand="Big", product_name="Bag", us_price_usd="3000", fr_price_eur="2500"),
             item(brand="Small", store="Shop B", product_name="Belt", us_price_usd="400", fr_price_eur="300"))
    assert [b.brand for b in r.brands] == ["Big", "Small"]


def test_everything_cheaper_at_home(policy, catalog):
    r = cart(policy, catalog, item(product_name="Tee", us_price_usd="50", fr_price_eur="500"))
    assert (r.verdict.tone, r.verdict.text) == ("more", "Buy everything at home")
    assert r.stores[0].note == "The plan buys nothing here."


def test_cart_requires_trip_answers_and_valid_items(policy, catalog):
    request = CartRequest.model_validate({"items": [item(product_name="Bag"), {**item(), "proposal": {"product_name": "Broken"}}]})
    result, errors = analyze(request, policy, catalog, None)
    assert result is None
    assert any("16 or older" in e for e in errors) and any("Broken" in e for e in errors)


def test_cart_is_france_only(policy, catalog):
    request = CartRequest.model_validate({"items": [item(product_name="Bag", country="jp", fr_price_eur="300000")],
                                          "age_at_least": {16: True}, "stay_days": 10})
    result, errors = analyze(request, policy, catalog, None)
    assert result is None and any("France only" in e for e in errors)


def test_cart_uses_only_the_france_destination(policy, catalog):
    p = make_proposal(product_name="Bag", us_price_usd="2000", usd_per_eur="1", us_tax_mode="omitted", us_tax_location=None)
    p["destinations"] = [{"country": "jp", "price_local": "300000"}, p["destinations"][0] | {"price_local": "1500"}]
    r = cart(policy, catalog, {"proposal": p, "brand": "B", "store": "S"})
    assert r.items[0].fr_price_eur == Decimal("1500")


def test_big_trip_shows_savings_before_duty_above_the_band(policy, catalog):
    # $2,500 + $1,500 = $4,000 of goods: duty above $1,800 depends on tariff rates, so it isn't estimated,
    # but each item still gets a saving range (before that duty) and the verdict says so.
    r = cart(policy, catalog, item(product_name="Bag", us_price_usd="3500", fr_price_eur="2500"),
             item(store="Shop B", product_name="Coat", us_price_usd="2100", fr_price_eur="1500"))
    assert r.customs.status == "partial" and r.customs.above_band_usd == Decimal("2200.00")
    assert all(i.savings_low_usd is not None for i in r.items)
    assert r.verdict.tone == "save" and r.verdict.text.endswith("before extra duty")
    assert "Duty on the $2,200.00 above $1,800.00 is not included." in r.headline
