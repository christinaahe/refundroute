from datetime import datetime, timezone
import json
from decimal import Decimal
from pathlib import Path

import pytest

from worldwise import ROOT, prices
from worldwise.rules import RuleCorpus
from worldwise.tools import Toolbox
from tests.conftest import make_proposal

FIXTURES = ROOT / "evals" / "fixtures" / "prices"


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(prices, "_cache", {})
    monkeypatch.setattr(prices, "_daily", {})


def raw(name):
    return json.loads((FIXTURES / name).read_text())


def test_classify():
    assert prices.classify({"seller": "Louis Vuitton", "seller_url": "https://fr.louisvuitton.com"}, "Louis Vuitton") == "official"
    assert prices.classify({"seller": "ZARA France", "seller_url": "https://www.zara.com"}, "Zara") == "official"
    assert prices.classify({"seller": "Fashionphile", "product_title": "LV Neverfull"}, "Louis Vuitton") == "resale"
    assert prices.classify({"seller": "Walmart", "product_title": "Pre-owned Louis Vuitton Neverfull"}, "Louis Vuitton") == "resale"
    assert prices.classify({"seller": "Nordstrom", "seller_url": "https://www.nordstrom.com"}, "Longchamp") == "retailer"


def test_clean_drops_resale_and_puts_official_first():
    r = prices.clean(raw("louisvuitton-fr.json"), "Louis Vuitton", "fr")
    assert r["offers"][0]["kind"] == "official" and r["offers"][0]["price"] == 1550
    assert r["resale_hidden"] > 0
    assert all(o["kind"] != "resale" for o in r["offers"]) and all(o["currency"] == "EUR" for o in r["offers"])


def test_classify_secondhand_dealers_and_rentals():
    # Seen in a Chanel Classic Flap search: dealers whose titles don't say "pre-owned", and a rental.
    assert prices.classify({"seller": "Madison Avenue Couture", "product_title": "Chanel Small Flap Bag"}, "Chanel") == "resale"
    assert prices.classify({"seller": "Les Folies d'Eugenie", "product_title": "Chanel - Sac timeless 27"}, "Chanel") == "resale"
    assert prices.classify({"seller": "Vivrelle", "product_title": "Chanel Mini Flap Bag - Couture Tier"}, "Chanel") == "rental"
    assert prices.classify({"seller": "Shop", "product_title": "Chanel Flap Bag - Monthly Rental"}, "Chanel") == "rental"
    assert prices.classify({"seller": "Nordstrom", "product_title": "Longchamp Le Pliage Original"}, "Longchamp") == "retailer"


def offer(seller, price, title="Le Pliage Original Tote"):
    return {"seller": seller, "price": price, "currency": "USD", "product_title": title, "url": f"https://{seller}.example/{price}"}


def test_clean_drops_rentals_bad_and_outlier_prices():
    raw_resp = {"data": {"products": [{"title": "Le Pliage", "offers": [
        offer("Nordstrom", 165), offer("Bloomingdale's", 170), offer("Saks", 175),
        offer("Boutique Patina", 7875561725037684000),  # data error seen live
        offer("Cheap Listing", 12),                       # far below the median
        offer("Bad", 0), offer("Missing", None),
        offer("Vivrelle", 239, "Le Pliage - Monthly Rental"),
    ]}]}}
    r = prices.clean(raw_resp, "Longchamp", "us")
    assert sorted(o["price"] for o in r["offers"]) == [165, 170, 175]
    assert r["outlier_prices_hidden"] == 2 and r["rental_hidden"] == 1


def test_outlier_filter_keeps_official_store_and_needs_enough_offers():
    raw_resp = {"data": {"products": [{"title": "Le Pliage", "offers": [
        offer("Nordstrom", 1000), offer("Saks", 1000), offer("Bloomingdale's", 1000),
        {**offer("Longchamp", 150), "seller_url": "https://www.longchamp.com"},
    ]}]}}
    r = prices.clean(raw_resp, "Longchamp", "us")
    assert any(o["kind"] == "official" and o["price"] == 150 for o in r["offers"])
    two = {"data": {"products": [{"title": "x", "offers": [offer("A", 100), offer("B", 10000)]}]}}
    assert prices.clean(two, "Longchamp", "us")["outlier_prices_hidden"] == 0  # too few offers to judge


def test_cache_avoids_second_call():
    calls = []
    def fetch(q, m):
        calls.append(m)
        return raw("zara-us.json")
    prices.search_market("Zara blazer", "Zara", "us", fetch)
    again = prices.search_market("zara blazer ", "Zara", "us", fetch)
    assert calls == ["us"] and again["cached"] is True


def test_daily_cap(monkeypatch):
    monkeypatch.setattr(prices, "DAILY_CAP", 1)
    fetch = lambda q, m: raw("zara-us.json")
    prices.search_market("a", "Zara", "us", fetch)
    with pytest.raises(prices.PriceSearchUnavailable):
        prices.search_market("b", "Zara", "us", fetch)


def test_search_both_reports_errors_per_market():
    def fetch(q, m):
        if m == "fr":
            raise prices.PriceSearchUnavailable("down")
        return raw("zara-us.json")
    r = prices.search_both("Zara", "zara blazer", "zara blazer", fetch)
    assert r["us"]["offers"] and r["fr"]["error"] == "down"


def test_fixture_fetch_matches_brand():
    fetch = prices.fixture_fetch(FIXTURES)
    assert fetch("Longchamp sac Le Pliage", "fr")["data"]["products"]
    assert fetch("Uniqlo sweater", "fr")["data"]["products"] == []


# --- tool guard ---


def box(policy):
    b = Toolbox(policy, RuleCorpus(), price_fetch=prices.fixture_fetch(FIXTURES))
    b.user_text = "I live in NYC. It's €2,500 in Paris."  # the French price make_proposal uses; the US price comes from search
    return b


def zara_us_offer(b):
    b.run("search_prices", {"brand": "Zara", "query_us": "Zara straight fit blazer shoulder pads", "query_fr": "Zara blazer droit"})
    return next(o for o in b.offers_seen if o["market"] == "us" and o["kind"] == "official" and "Straight-Fit" in o["title"])


def test_searched_price_accepted_and_listing_attached(policy):
    b = box(policy)
    offer = zara_us_offer(b)
    p = make_proposal(product_name="Zara straight-fit blazer with shoulder pads, mid-green", us_price_usd=str(offer["price"]), us_price_basis="price_search", us_price_url=offer["url"],
                      provenance={"us_price_usd": "price_search", "fr_price_eur": "user"})
    out = json.loads(b.run("propose_comparison", p))
    assert out["status"] == "pending_user_approval"
    assert b.proposal.us_price_listing["seller"] == offer["seller"]


def test_invented_searched_price_rejected(policy):
    b = box(policy)
    offer = zara_us_offer(b)
    wrong_price = make_proposal(us_price_usd="49.99", us_price_basis="price_search", us_price_url=offer["url"])
    assert json.loads(b.run("propose_comparison", wrong_price))["status"] == "invalid"
    wrong_url = make_proposal(product_name="Zara straight-fit blazer with shoulder pads, mid-green", us_price_usd=str(offer["price"]), us_price_basis="price_search", us_price_url="https://example.test/fake")
    assert json.loads(b.run("propose_comparison", wrong_url))["status"] == "invalid"


def test_price_search_limit_per_turn(policy):
    b = box(policy)
    args = {"brand": "Zara", "query_us": "Zara blazer", "query_fr": "Zara blazer"}
    b.run("search_prices", args)
    b.run("search_prices", {**args, "query_us": "Zara blazer women"})
    assert "limit" in json.loads(b.run("search_prices", {**args, "query_us": "Zara jacket"}))["error"]


def test_searched_price_shown_in_result(policy):
    from worldwise.approval import approve
    b = box(policy)
    offer = zara_us_offer(b)
    p = make_proposal(product_name="Zara straight-fit blazer with shoulder pads, mid-green", us_price_usd=str(offer["price"]), us_price_basis="price_search", us_price_url=offer["url"],
                      provenance={"us_price_usd": "price_search"})
    b.run("propose_comparison", p)
    outcome, errors, _ = approve({**b.proposal.model_dump(mode="json"), "us_listing_confirmed": True}, policy)
    assert errors == []
    us_price = outcome["result"].us_lines[0]
    assert us_price.kind == "found_online" and us_price.source_url == offer["url"] and "Zara" in us_price.note


def test_variant_mismatch():
    from worldwise.tools import variant_mismatch
    assert variant_mismatch("Longchamp Le Pliage Original L Tote", "Longchamp Sac de voyage S Le Pliage One Bordeaux")
    assert variant_mismatch("Nike Air Force 1 '07 Men's White", "Chaussure Nike Air Force 1 '07 LV8 pour homme - Blanc")
    assert not variant_mismatch("Nike Air Force 1 '07 Men's White", "Nike Air Force 1 Low '07 Men's Classic Shoes")
    assert not variant_mismatch("Zara straight-fit blazer with shoulder pads, mid-green", "Zara - Straight-Fit Blazer With Shoulder Pads - Mid-Green - XS")
    assert not variant_mismatch("Longchamp Le Pliage One tote", "Longchamp Large Le Pliage One Nylon Shoulder Tote, one size")
    assert variant_mismatch("Louis Vuitton Neverfull MM", "LOUIS VUITTON Neverfull MM Mon Monogram Personnalisable Monogram")
    assert variant_mismatch("Louis Vuitton Neverfull MM", "Louis Vuitton Neverfull GM Monogram")


def test_listing_that_only_omits_a_model_word_is_a_warning_not_a_mismatch():
    from worldwise.tools import variant_mismatch, variant_unconfirmed
    product = "Longchamp Le Pliage Original Large Tote"
    # Shops often shorten titles: not rejected, but flagged for the user to check.
    assert not variant_mismatch(product, "Longchamp Le Pliage Large Tote Bag")
    assert "'original'" in variant_unconfirmed(product, "Longchamp Le Pliage Large Tote Bag")
    assert not variant_unconfirmed(product, "Le Pliage Original L Tote bag")
    # A listing naming a different model is still rejected.
    assert variant_mismatch(product, "Longchamp Le Pliage One Tote")


def test_mismatched_listing_rejected(policy):
    b = box(policy)
    b.user_text += " $185 in NYC, size L."  # a size first: no search for a sized model without one
    b.run("search_prices", {"brand": "Longchamp", "query_us": "Longchamp Le Pliage tote", "query_fr": "Longchamp Le Pliage sac"})
    fr = next(o for o in b.offers_seen if o["market"] == "fr")
    p = make_proposal(product_name="Longchamp Le Pliage Original L tote", us_price_usd="185",
                      fr_price_eur=str(fr["price"]), fr_price_basis="price_search", fr_price_url=fr["url"])
    out = json.loads(b.run("propose_comparison", p))
    assert out["status"] == "invalid" and "different model" in out["errors"][0]


def test_approval_requires_listing_confirmation(policy):
    from worldwise.approval import approve
    b = box(policy)
    offer = zara_us_offer(b)
    p = make_proposal(product_name="Zara straight-fit blazer with shoulder pads", us_price_usd=str(offer["price"]),
                      us_price_basis="price_search", us_price_url=offer["url"])
    b.run("propose_comparison", p)
    payload = b.proposal.model_dump(mode="json")
    result, errors, _ = approve(payload, policy)
    assert result is None and any("same item" in e for e in errors)
    result, errors, _ = approve({**payload, "us_listing_confirmed": True}, policy)
    assert errors == []


def test_offer_id_fills_price_link_and_labels(policy):
    b = box(policy)
    offer = zara_us_offer(b)
    fields = make_proposal(product_name="Zara straight-fit blazer with shoulder pads")
    fields.pop("us_price_usd")
    out = json.loads(b.run("propose_comparison", {**fields, "us_offer_id": offer["offer_id"]}))
    assert out["status"] == "pending_user_approval"
    p = b.proposal
    assert p.us_price_usd == Decimal(str(offer["price"])) and p.us_price_basis == "price_search" and p.us_price_url == offer["url"]


def test_unknown_or_wrong_market_offer_id_rejected(policy):
    b = box(policy)
    zara_us_offer(b)
    fr_id = next(o["offer_id"] for o in b.offers_seen if o["market"] == "fr")
    fields = make_proposal()
    fields.pop("us_price_usd")
    assert json.loads(b.run("propose_comparison", {**fields, "us_offer_id": "us999"}))["status"] == "invalid"
    assert json.loads(b.run("propose_comparison", {**fields, "us_offer_id": fr_id}))["status"] == "invalid"


def test_letter_sizes_compared_only_when_the_item_names_one():
    from worldwise.tools import variant_mismatch
    large = "Longchamp Le Pliage Original large tote"
    assert variant_mismatch(large, "Handtas M Le Pliage Green Longchamp")          # M is not Large
    assert variant_mismatch(large, "Longchamp - Women - Small Le Pliage")
    assert not variant_mismatch(large, "Longchamp Le Pliage Original Tote Bag L")  # large = L
    assert not variant_mismatch(large, "Longchamp Women's Le Pliage Tote")          # "Women's" is not size S
    # An item with no size named: a listing's size option is not a different model.
    assert not variant_mismatch("Zara straight-fit blazer", "Zara - Straight-Fit Blazer - Mid-Green - XS")


def test_fixture_with_keyword_is_used_only_for_matching_queries():
    fetch = prices.fixture_fetch(FIXTURES)
    heels = fetch("Louis Vuitton women's heels", "us")["data"]["products"]
    bags = fetch("Louis Vuitton Neverfull MM", "us")["data"]["products"]
    assert any("Pump" in (p.get("title") or p.get("product_title") or "") for p in heels)
    assert heels != bags


def test_browse_fixture_does_not_capture_specific_searches():
    fetch = prices.fixture_fetch(FIXTURES)
    browse = fetch("Zara blazer", "us")["data"]["products"]
    specific = fetch("Zara straight-fit blazer with shoulder pads mid-green", "us")["data"]["products"]
    assert browse != specific


def test_quoted_size_is_not_taken_for_a_contraction():
    from worldwise.tools import variant_mismatch, _markers
    assert "m" in _markers("LONGCHAMP Sac porté épaule 'M Le Pliage Original'")
    assert variant_mismatch("Longchamp Le Pliage Original L handbag", "LONGCHAMP Sac porté épaule 'M Le Pliage Original'")
    assert "m" not in _markers("I'm in NYC") and "s" not in _markers("Women's tote")


def test_listing_without_the_product_code_or_model_name_is_another_model():
    # Live 2026-12-10: the US MU A53S paired with Miu Miu's own 'Ciel' sunglasses in Paris.
    from worldwise.tools import listing_mismatch
    ciel = {"title": "MiuMiu Lunettes De Soleil Ciel, Femme, Verres Tamarind", "brand": "Miu Miu",
            "url": "https://www.miumiu.com/fr/fr/p/lunettes-de-soleil-ciel/SMUC01_E16K_FE20V_C_053"}
    assert listing_mismatch("Miu Miu MU A53S Sunglasses", ciel)
    assert listing_mismatch("Miu Miu Glimpse sunglasses", ciel)
    assert not listing_mismatch("Miu Miu MU A53S Sunglasses", {"title": "Miu Miu Sunglasses MUA53S ZVN60O Pale Gold 49MM", "brand": "Miu Miu"})
    assert not listing_mismatch("Miu Miu Glimpse sunglasses", {"title": "Miu Miu Glimpse Sunglasses, Woman", "brand": "Miu Miu"})
    # Shortened titles and non-Latin titles still pass (the review card's tick is the check there).
    assert not listing_mismatch("Longchamp Le Pliage Original L handbag", {"title": "Longchamp Le Pliage Large Tote Bag", "brand": "Longchamp"})
    assert not listing_mismatch("Longchamp Le Pliage Original L handbag", {"title": "ロンシャン ル・プリアージュ L", "brand": "Longchamp"})


def test_browse_refused_when_the_user_named_a_model():
    from worldwise.tools import named_model_words
    assert named_model_words("are the miu miu glimpse sunglasses cheaper there?", "Miu Miu", "sunglasses") == ["glimpse"]
    assert named_model_words("I want Louis Vuitton heels", "Louis Vuitton", "heels") == []
    assert named_model_words("a black leather Zara blazer", "Zara", "blazer") == []
    assert named_model_words("I want some Nike women's sneakers", "Nike", "sneakers") == []
    # A model name folded into item_type still counts.
    msg = "i live in nyc and im going to paris. are the miu miu logo sunglasses cheaper in paris?"
    assert named_model_words(msg, "Miu Miu", "logo sunglasses") == ["logo"]
    assert named_model_words(msg, "Miu Miu", "sunglasses") == ["logo"]


def test_no_search_before_the_size_of_a_sized_model_is_known(policy):
    # Live 2026-12-10 (grader task 1): searching 'Neverfull' before asking the size surfaced a €1,550 listing,
    # which the model then attached to the €1,550 the user typed next turn.
    b = Toolbox(policy, RuleCorpus(), price_fetch=prices.fixture_fetch(FIXTURES))
    b.user_text = "How much is the Louis Vuitton Neverfull in Paris vs New York City?"
    out = json.loads(b.run("search_prices", {"brand": "Louis Vuitton", "queries": {"us": "Louis Vuitton Neverfull", "fr": "Louis Vuitton Neverfull"}}))
    assert "sizes" in out["error"] and b.price_searches == 0
    b.user_text += " The MM."
    out = json.loads(b.run("search_prices", {"brand": "Louis Vuitton", "queries": {"us": "Louis Vuitton Neverfull MM", "fr": "Louis Vuitton Neverfull MM"}}))
    assert "error" not in out and b.price_searches == 1


def test_a_listing_at_the_price_the_user_typed_stays_the_users_price(policy):
    b = box(policy)
    offer = zara_us_offer(b)
    fr = next(o for o in b.offers_seen if o["market"] == "fr")
    b.user_text = f"I live in NYC. It's ${offer['price']} here and €{fr['price']} in Paris."
    p = make_proposal(product_name="Zara straight-fit blazer with shoulder pads, mid-green", us_offer_id=offer["offer_id"],
                      provenance={"us_price_usd": "price_search"})
    p["destinations"][0] = {"country": "fr", "offer_id": fr["offer_id"], "price_provenance": "price_search"}
    out = json.loads(b.run("propose_comparison", p))
    assert out["status"] == "pending_user_approval", out
    assert b.proposal.provenance["us_price_usd"] == "user" and b.proposal.us_price_basis != "price_search"
    d = b.proposal.destinations[0]
    assert d.price_provenance == "user" and d.price_basis != "price_search" and d.price_local == Decimal(str(fr["price"]))


def test_other_le_pliage_lines_and_aggregators_are_not_the_original():
    from worldwise.tools import variant_mismatch
    original = "Longchamp Le Pliage Original L handbag"
    for title in ["Longchamp LE Pliage Energy Handbag L", "メッシュバッグ L Le Pliage Filet", "Le Pliage Club Tote L", "Le Pliage Xtra L",
                  "Le Pliage Neo L tote", "Le Pliage Cuir L"]:
        assert variant_mismatch(original, title), title
    assert not variant_mismatch(original, "Longchamp Le Pliage Original Tote Bag L")
    assert prices.classify({"seller": "Lyst.com FR", "product_title": "Longchamp Le Pliage Original L"}, "Longchamp") == "resale"


def test_a_pouch_or_wallet_is_not_the_handbag():
    from worldwise.tools import variant_mismatch
    bag = "Longchamp Le Pliage Original L handbag"
    assert variant_mismatch(bag, "LONGCHAMP Pochette 'Le Pliage Original'")
    assert variant_mismatch(bag, "Longchamp Le Pliage Original wallet")
    assert not variant_mismatch("Longchamp Le Pliage Original pouch", "LONGCHAMP Pochette 'Le Pliage Original'")


def test_model_words_are_required_only_for_us_listings_and_match_on_stems():
    from worldwise.tools import listing_mismatch
    blazer = "Zara oversized double-breasted blazer"
    es = {"title": "Zara - Blazer Cruzada Oversize - M - Negro - Mujer", "brand": "Zara", "market": "es"}
    assert not listing_mismatch(blazer, es)                                   # Spanish title, Spanish market
    assert not listing_mismatch(blazer, {**es, "title": "Zara Oversize Blazer", "market": "us"})  # stem: oversize ~ oversized
    assert listing_mismatch("Miu Miu Glimpse sunglasses", {"title": "Miu Miu Ciel sunglasses", "brand": "Miu Miu", "market": "us"})


def test_no_daily_cap_by_default(monkeypatch):
    monkeypatch.setattr(prices, "DAILY_CAP", None)
    monkeypatch.setattr(prices, "_daily", {datetime.now(timezone.utc).date().isoformat(): 10_000})
    fetch = prices.fixture_fetch(FIXTURES)
    assert prices.search_market("Longchamp Le Pliage uncached query", "Longchamp", "fr", fetch)["offers"] is not None
