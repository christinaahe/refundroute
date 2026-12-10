import json
from decimal import Decimal

from worldwise.approval import approve
from worldwise.rules import RuleCorpus
from worldwise.tools import TOOLS, Toolbox
from tests.conftest import make_proposal


def toolbox(policy):
    box = Toolbox(policy, RuleCorpus())
    box.user_text = "I live in NYC. It's $3,000 in New York and €2,500 in Paris."  # what make_proposal uses
    return box


# --- rules ---


def test_rules_list_and_read():
    corpus = RuleCorpus()
    files = {f["file"] for f in corpus.list()}
    assert "fr-detaxe-pablo.md" in files
    doc = corpus.read("fr-detaxe-pablo.md")
    assert doc["url"].startswith("https://www.douane.gouv.fr")
    assert "100 euros" in doc["text"]


def test_rules_search_finds_minimum():
    hits = RuleCorpus().search("minimum purchase same store")
    assert hits and hits[0]["file"] == "fr-detaxe-pablo.md"


def test_read_rule_rejects_paths():
    assert RuleCorpus().read("../policy.json") is None


def test_every_rule_file_has_front_matter():
    for f in RuleCorpus().list():
        doc = RuleCorpus().read(f["file"])
        assert doc["url"].startswith("https://") and doc["checked"], f["file"]


# --- tool dispatcher ---


def test_unknown_tool_and_bad_args_do_not_raise(policy):
    box = toolbox(policy)
    assert "Unknown tool" in box.run("nope", {})
    assert "Bad arguments" in box.run("get_sales_tax", {"wrong": 1})


def test_tool_schemas_match_handlers(policy):
    box = toolbox(policy)
    for tool in TOOLS:
        assert hasattr(box, f"_tool_{tool['function']['name']}")


def test_read_rule_tracks_citations(policy):
    box = toolbox(policy)
    box.run("read_rule", {"file": "fr-detaxe-pablo.md"})
    box.run("read_rule", {"file": "fr-detaxe-pablo.md"})
    assert [c["file"] for c in box.files_read] == ["fr-detaxe-pablo.md"]


def test_sales_tax_lookup(policy):
    box = toolbox(policy)
    assert json.loads(box.run("get_sales_tax", {"location": "NYC"}))["rate_percent"] == "8.87500"
    assert json.loads(box.run("get_sales_tax", {"location": "New York"}))["rate_percent"] == "8.87500"  # NYC (default home, 12/10)
    assert json.loads(box.run("get_sales_tax", {"location": "Springfield"}))["rate"] is None  # not on file: ask


def test_valid_proposal_is_held_for_approval(policy):
    box = toolbox(policy)
    out = json.loads(box.run("propose_comparison", make_proposal()))
    assert out["status"] == "pending_user_approval"
    assert box.proposal.us_price_usd == Decimal("3000.00")


def test_price_labelled_catalog_must_still_be_the_users(policy):
    """There is no catalog (removed 2026-12-09): a 'catalog' label is just an unbacked claim."""
    fake = make_proposal(us_price_usd=2240, provenance={"us_price_usd": "catalog"})
    out = json.loads(toolbox(policy).run("propose_comparison", fake))
    assert out["status"] == "invalid" and "not a price the user gave" in out["errors"][0]


def test_no_catalog_tools():
    names = {t["function"]["name"] for t in TOOLS}
    assert not names & {"find_products", "suggest_items", "propose_suggestions"}


def test_invalid_proposal_returns_errors(policy):
    box = toolbox(policy)
    out = json.loads(box.run("propose_comparison", make_proposal(us_tax_mode="rate")))
    assert out["status"] == "invalid" and box.proposal is None


# --- approval gate ---


def test_approval_needs_no_trip_answers(policy):
    result, errors, _ = approve(make_proposal(), policy)  # age and stay aren't asked since 2026-12-08
    assert result is not None and errors == []


def test_approval_revalidates_edits(policy):
    result, errors, _ = approve(make_proposal(fr_price_eur="-5"), policy)
    assert result is None and errors


def test_approval_calculates(policy):
    outcome, errors, _ = approve(make_proposal(), policy)
    assert errors == [] and outcome["kind"] == "comparison" and outcome["result"].us_total_usd == Decimal("3266.25")


def test_unchecked_tax_location_is_rejected(policy):
    out = json.loads(toolbox(policy).run("propose_comparison", make_proposal(us_tax_location="Austin, TX")))
    assert out["status"] == "invalid" and "us_tax_mode='rate'" in out["errors"][0]


def test_model_cannot_drop_sales_tax_on_its_own(policy):
    box = toolbox(policy)
    out = json.loads(box.run("propose_comparison", make_proposal(us_tax_mode="omitted", provenance={"us_tax_mode": "default"})))
    assert out["status"] == "invalid"
    box.user_text += " Leave tax out."
    ok = json.loads(box.run("propose_comparison", make_proposal(us_tax_mode="omitted", provenance={"us_tax_mode": "user"})))
    assert ok["status"] == "pending_user_approval"


def test_failed_tax_lookup_blocks_proposal_until_user_answers(policy):
    box = toolbox(policy)
    box.run("get_sales_tax", {"location": "Springfield"})
    out = json.loads(box.run("propose_comparison", make_proposal(us_tax_mode="omitted", provenance={"us_tax_mode": "user"})))
    assert out["status"] == "invalid" and "ask the user" in out["errors"][0]
    # A rate the user stated is still allowed.
    box.user_text += " My sales tax is 8%."
    ok = json.loads(box.run("propose_comparison", make_proposal(us_tax_mode="rate", us_tax_rate_percent="8")))
    assert ok["status"] == "pending_user_approval"


def test_sales_associate_quote_shown_in_result(policy):
    outcome, errors, _ = approve(make_proposal(fr_price_basis="sales_associate_quote"), policy)
    assert errors == [] and "sales associate" in outcome["result"].dest_lines[0].note


def test_natural_synonyms_are_accepted(policy):
    p = make_proposal(us_price_basis="user", provenance={"us_price_usd": "user_stated", "us_tax_mode": "deduced"})
    out = json.loads(toolbox(policy).run("propose_comparison", p))
    assert out["status"] == "pending_user_approval"


def test_failed_lookup_cleared_only_by_users_own_words(policy):
    box = toolbox(policy)
    box.user_message = "I live in NYC. The bag is $2,200 in Springfield."
    box.run("get_sales_tax", {"location": "Springfield"})  # not on file: fails
    box.run("get_sales_tax", {"location": "NYC"})  # the user's own words: clears
    assert json.loads(box.run("propose_comparison", make_proposal()))["status"] == "pending_user_approval"

    box = toolbox(policy)
    box.user_message = "I live in Springfield."
    box.run("get_sales_tax", {"location": "Springfield"})
    box.run("get_sales_tax", {"location": "New York City"})  # model swaps in another place: stays blocked
    assert json.loads(box.run("propose_comparison", make_proposal()))["status"] == "invalid"


def test_location_state_suffix_is_ignored(policy):
    assert policy.sales_tax("NYC, NY") is not None
    assert policy.sales_tax("Brooklyn, New York") is not None
    assert policy.sales_tax("New York") is not None  # New York alone = NYC (default home, 2026-12-10)
    assert policy.sales_tax("New York, NY") is not None


def test_failed_lookup_cleared_by_any_name_the_user_used(policy):
    box = toolbox(policy)
    box.user_message = "I live in NYC and the blazer is €89.95 in Paris."
    box.run("get_sales_tax", {"location": "New York"})  # the model shortened "NYC": fails
    box.run("get_sales_tax", {"location": "New York City, NY"})  # resolves to the place the user named
    assert json.loads(box.run("propose_comparison", make_proposal()))["status"] == "pending_user_approval"


def test_invented_labels_mapped_by_keyword(policy):
    p = make_proposal(us_price_basis="user_input", provenance={"us_price_usd": "from_user_message", "us_tax_mode": "user_request",
                                                               "us_tax_location": "geo_lookup"})
    out = json.loads(toolbox(policy).run("propose_comparison", p))
    assert out["status"] == "pending_user_approval"


def test_numbers_in():
    from worldwise.tools import numbers_in
    found = numbers_in("It's $2,200 in NYC, €1.550,00 in Paris, or 89.95 or 11 700 or €1.550")
    assert {Decimal("2200"), Decimal("1550.00"), Decimal("89.95"), Decimal("11700"), Decimal("1550")} <= found


def test_price_not_stated_by_user_is_rejected(policy):
    box = toolbox(policy)
    box.user_text = "I live in NYC. Is the blazer cheaper in Paris? It's €2,500 there."  # no US price stated
    out = json.loads(box.run("propose_comparison", make_proposal(us_price_basis="other")))  # $3,000 was never said
    assert out["status"] == "invalid" and "us_price_usd" in out["errors"][0]
    box.user_text += " And $3,000 in New York."
    assert json.loads(box.run("propose_comparison", make_proposal(us_price_basis="other")))["status"] == "pending_user_approval"


def test_proposals_blocked_after_two_rejections(policy):
    box = toolbox(policy)
    bad = make_proposal(us_tax_mode="rate")  # invalid: no rate given
    box.run("propose_comparison", bad)
    box.run("propose_comparison", bad)
    out = json.loads(box.run("propose_comparison", make_proposal()))  # even a valid one is refused now
    assert out["status"] == "blocked" and box.proposal is None


def test_unsupported_destination_blocks_proposal(policy):
    box = toolbox(policy)
    box.user_message = "I'm going to Lisbon. Is the bag cheaper in Portugal? It's €2,500 there and $3,000 here."
    out = json.loads(box.run("propose_comparison", make_proposal()))
    assert out["status"] == "invalid" and "doesn't support" in out["errors"][0]


def test_trip_check_compares_only_the_named_destination(policy):
    box = toolbox(policy)
    box.user_message = box.user_text = "I live in NYC. I'm going to Milan. Is the bag cheaper in Italy? It's €2,500 there and $3,000 here."
    out = json.loads(box.run("propose_comparison", make_proposal()))  # proposes France
    assert out["status"] == "invalid" and "Italy only" in out["errors"][0]
    box = toolbox(policy)
    box.user_text = "I live in NYC. I'm going to Milan. It's €2,500 there and $3,000 here."
    ok = json.loads(box.run("propose_comparison", make_proposal(country="it")))
    assert ok["status"] == "pending_user_approval"


def test_no_destination_named_means_ask(policy):
    box = toolbox(policy)
    box.user_text = box.user_message = "I'm traveling next month. It's $3,000 here and €2,500 there. Cheaper there?"
    out = json.loads(box.run("propose_comparison", make_proposal()))
    assert out["status"] == "invalid" and "hasn't said where" in out["errors"][0]
    box = toolbox(policy)
    box.user_text = "I live in NYC. Where is it cheapest to buy? It's $3,000 here and €2,500 in Paris."
    assert json.loads(box.run("propose_comparison", make_proposal()))["status"] == "pending_user_approval"


def test_unknown_provenance_keys_dropped(policy):
    p = make_proposal(provenance={"us_price_usd": "user", "us_offer_id": "price_search"})
    out = json.loads(toolbox(policy).run("propose_comparison", p))
    assert out["status"] == "pending_user_approval"


def test_multiple_location_suffixes(policy):
    assert policy.sales_tax("New York City, New York, USA") is not None
    assert policy.sales_tax("NYC, NY, United States") is not None
    assert policy.sales_tax("New York, USA") is not None  # New York alone = NYC
    assert policy.sales_tax("Albany, New York") is None


def test_approval_errors_are_plain_language(policy):
    # Several problems at once: missing tax location, bad price.
    result, errors, details = approve(make_proposal(us_tax_mode="location", us_tax_location="", fr_price_eur="abc"), policy)
    assert result is None
    text = " ".join(errors)
    assert "Where in the US would you buy it?" in text
    assert "price in France" in text and "plain number" in text
    assert "us_tax_mode" not in text and "price_local" not in text and "Value error" not in text
    # The raw schema messages are kept alongside, for the card's "Technical details" dropdown.
    assert any(d.startswith("destinations.0.price_local:") for d in details)


def test_tax_rate_must_be_typed_by_user(policy):
    box = toolbox(policy)
    box.user_text = "I live in New York. It's $3,000 here and €2,500 in Paris."
    p = make_proposal(us_tax_mode="rate", us_tax_rate_percent="8.875", us_tax_location=None)
    out = json.loads(box.run("propose_comparison", p))
    assert out["status"] == "invalid" and any("not a rate the user gave" in e for e in out["errors"])
    box.user_text += " My sales tax is 8.875%."
    assert json.loads(box.run("propose_comparison", p))["status"] == "pending_user_approval"


def test_tax_location_must_be_named_by_user(policy):
    box = toolbox(policy)
    box.user_text = "It's $3,000 here and €2,500 in Paris. Which is cheaper?"
    p = make_proposal(us_tax_mode="location", us_tax_location="New York City")
    out = json.loads(box.run("propose_comparison", p))
    assert out["status"] == "invalid" and any("never said" in e for e in out["errors"])
    box.user_text = "I live in NYC. " + box.user_text
    assert json.loads(box.run("propose_comparison", p))["status"] == "pending_user_approval"


def test_user_destination_price_beats_searched_listing(policy):
    box = toolbox(policy)  # user said €2,500 in Paris
    box.offers_seen.append({"offer_id": "fr1", "market": "fr", "price": 2700, "url": "https://x/fr", "title": "Le blazer"})
    p = make_proposal(fr_price_eur="2700", fr_price_basis="price_search", fr_price_url="https://x/fr",
                      provenance={"fr_price_eur": "price_search"})
    out = json.loads(box.run("propose_comparison", p))
    assert out["status"] == "invalid" and any("user gave the price there" in e for e in out["errors"])


def test_amounts_in_currency():
    from worldwise.tools import amounts_in_currency
    text = "It's €89.95 in Paris, 1 550 EUR elsewhere, $99.90 here and 12,000 yen in Tokyo."
    assert amounts_in_currency(text, "EUR") == {Decimal("89.95"), Decimal("1550")}
    assert amounts_in_currency(text, "JPY") == {Decimal("12000")}
    assert amounts_in_currency(text, "THB") == set()


def test_claims_card_detection():
    from worldwise.agent import _claims_card
    assert _claims_card("Please review and approve the comparison card below.")
    assert not _claims_card("Where are you traveling to?")
    assert not _claims_card("What is your sales tax rate?")
    assert not _claims_card("Germany isn't supported for tax-free shopping comparisons yet. Would you like me to compare "
                            "France instead? I need your approval to change the destination.")
    assert _claims_card("Please review and approve this comparison for the Neverfull below.")


def test_tax_omitted_needs_user_to_mention_tax(policy):
    box = toolbox(policy)
    box.user_text = "It's $3,000 here and €2,500 in Paris."
    p = make_proposal(us_tax_mode="omitted", us_tax_location=None, provenance={"us_tax_mode": "user"})
    out = json.loads(box.run("propose_comparison", p))
    assert out["status"] == "invalid" and any("haven't mentioned tax" in e for e in out["errors"])
    box.user_text += " Leave sales tax out."
    assert json.loads(box.run("propose_comparison", p))["status"] == "pending_user_approval"


def test_model_cannot_supply_duty_rate(policy):
    box = toolbox(policy)
    out = json.loads(box.run("propose_comparison", make_proposal(duty_rate_percent="9")))
    assert out["status"] == "invalid" and any("duty_rate_percent" in e for e in out["errors"])
    box.user_text += " The duty rate for this bag is 9%."
    assert json.loads(box.run("propose_comparison", make_proposal(duty_rate_percent="9")))["status"] == "pending_user_approval"


def _cheapest_box(policy):
    box = toolbox(policy)
    box.user_text = "I live in NYC. It's $3,000 in New York and €2,500 in Paris. Where is it cheapest?"
    box.offers_seen.append({"offer_id": "it1", "market": "it", "price": 2400, "url": "https://x/it",
                            "title": "Longchamp Le Pliage One tote", "seller": "Shop", "kind": "retailer", "currency": "EUR"})
    return box


def test_cheapest_places_leaves_out_unusable_countries(policy):
    # One good row (the user's Paris price), one listing for a different model, one with no price at all:
    # the bad rows are left out and named, instead of the whole comparison being rejected.
    box = _cheapest_box(policy)
    box.user_text += " The large one."
    p = make_proposal(product_name="Longchamp Le Pliage Original large tote")
    p["destinations"] += [{"country": "it", "offer_id": "it1"}, {"country": "es"}]
    out = json.loads(box.run("propose_comparison", p))
    assert out["status"] == "pending_user_approval" and sorted(out["left_out"]) == ["es", "it"]
    assert [d.country for d in box.proposal.destinations] == ["fr"]
    assert "different model" in out["note"] and "no price found" in out["note"]


def test_trip_check_still_rejects_a_bad_row(policy):
    # Without cheapest-places intent nothing is dropped silently: the model must fix or ask.
    box = _cheapest_box(policy)
    box.user_text = "I live in NYC. It's $3,000 in New York and €2,500 in Paris. Is it cheaper in Paris or Milan?"
    p = make_proposal(product_name="Longchamp Le Pliage Original large tote")
    p["destinations"] += [{"country": "it", "offer_id": "it1"}]
    assert json.loads(box.run("propose_comparison", p))["status"] == "invalid"


def test_no_card_text_names_the_us_listing_problem():
    from worldwise.agent import NO_CARD_TEXT, no_card_text
    err = ("The us listing 'Longchamp Le Pliage One tote' looks like a different model from 'Longchamp Le Pliage Original "
           "large tote' (listing has one). Pick an offer...")
    text = no_card_text([{"name": "propose_comparison", "result": json.dumps({"status": "invalid", "errors": [err]})}])
    assert "Le Pliage One tote" in text and "US price" in text
    assert no_card_text([]) == NO_CARD_TEXT


def test_model_sold_in_sizes_needs_a_size_from_the_user(policy):
    box = toolbox(policy)
    box.user_message = box.user_text = "I'm in NYC. The Chanel Classic Flap is $3,000 in New York and €2,500 in Paris."
    out = json.loads(box.run("propose_comparison", make_proposal(product_name="Chanel Classic Flap Medium/Large")))
    assert out["status"] == "invalid" and "which size" in out["errors"][0]
    box2 = toolbox(policy)
    box2.user_message = box2.user_text = "I'm in NYC. The medium Chanel Classic Flap is $3,000 in New York and €2,500 in Paris."
    out = json.loads(box2.run("propose_comparison", make_proposal(product_name="Chanel Classic Flap Medium/Large")))
    assert out["status"] == "pending_user_approval", out


def _browse(policy, brand, kind):
    from worldwise import prices, ROOT
    box = Toolbox(policy, RuleCorpus(), price_fetch=prices.fixture_fetch(ROOT / "evals" / "fixtures" / "prices"))
    return box, json.loads(box.run("browse_models", {"brand": brand, "item_type": kind}))


def test_browse_models_lists_distinct_models_from_one_us_search(policy):
    box, out = _browse(policy, "Louis Vuitton", "heels")
    titles = [m["title"] for m in out["models"]]
    assert len(titles) == 3 and all("Pump" in t for t in titles)   # Gala Pump, Gala Slingback Pump, Legacy Slingback Pump
    assert box.price_searches == 1 and all(m["offer_id"] in {o["offer_id"] for o in box.offers_seen} for m in out["models"])
    assert "own store" not in out["note"]                            # all from Louis Vuitton's own store


def test_browse_models_merges_repeats_and_flags_other_sellers(policy):
    _, nike = _browse(policy, "Nike", "sneakers")
    assert 1 <= len(nike["models"]) < 8 and "own store" in nike["note"]  # 8 listings of one shoe, not from Nike
    _, none = _browse(policy, "Uniqlo", "sweater")                       # no recorded listings
    assert none["models"] == [] and "Do not suggest model names" in none["note"]


def test_model_key_ignores_colour_size_and_brand():
    from worldwise.tools import _model_key
    assert _model_key("LOUIS VUITTON Gala Pump Black. Size 41.0", "Louis Vuitton") == _model_key("Gala Pump Silver Size 36", "Louis Vuitton")
    assert _model_key("Gala Pump", "Louis Vuitton") != _model_key("Gala Slingback Pump", "Louis Vuitton")
    assert _model_key("Zara - Trimmed Double-Breasted Blazer - Black - Xs - Woman", "Zara") == ("trimmed", "double", "breasted")


def test_browse_models_refuses_when_the_user_gave_prices(policy):
    from worldwise import prices, ROOT
    box = Toolbox(policy, RuleCorpus(), price_fetch=prices.fixture_fetch(ROOT / "evals" / "fixtures" / "prices"))
    box.user_message = "Hermès Oran sandals are $1,000 here and €850 in Paris. Compare them for me."
    out = json.loads(box.run("browse_models", {"brand": "Hermès", "item_type": "sandals"}))
    assert "error" in out and box.price_searches == 0


def test_add_a_country_searches_it_and_keeps_only_the_same_model(policy):
    from worldwise import prices, ROOT
    box = Toolbox(policy, RuleCorpus(), price_fetch=prices.fixture_fetch(ROOT / "evals" / "fixtures" / "prices"))
    out = box.search_country("Longchamp", "Longchamp Le Pliage Original L handbag", "it")
    assert out["status"] == "ok" and out["listings"]
    titles = [l["title"] for l in out["listings"]]
    assert not any(" One" in t or t.startswith("M ") for t in titles)          # different models / sizes dropped
    assert all(l["offer_id"] in {o["offer_id"] for o in box.offers_seen} for l in out["listings"])
    assert box.search_country("Longchamp", "Le Pliage", "us")["status"] == "error"   # not a destination


def test_card_with_an_added_searched_country_can_be_approved(policy):
    from worldwise import prices, ROOT
    box = Toolbox(policy, RuleCorpus(), price_fetch=prices.fixture_fetch(ROOT / "evals" / "fixtures" / "prices"))
    listing = box.search_country("Longchamp", "Longchamp Le Pliage Original L handbag", "it")["listings"][0]
    p = make_proposal(product_name="Longchamp Le Pliage Original L handbag")
    p["destinations"].append({"country": "it", "price_local": listing["price"], "price_basis": "price_search",
                              "price_url": listing["url"], "price_provenance": "price_search", "price_listing": listing,
                              "listing_confirmed": True})
    res, errors, _ = approve(p, policy)
    assert not errors and res["kind"] == "ranking"


def test_cheapest_places_uses_a_same_model_listing_instead_of_dropping_a_country(policy):
    # The model picked the brand-store listing of a different model in France ("One") and left Italy out; the
    # search found the right model in both, so both are filled in rather than dropped.
    box = toolbox(policy)
    box.user_message = box.user_text = "I live in NYC. Where is the large Le Pliage Original cheapest? It's $3,000 in New York."
    box.offers_seen.extend([
        {"offer_id": "fr1", "market": "fr", "price": 115, "url": "https://lc.fr/one", "title": "Sac Le Pliage One", "kind": "official", "seller": "Longchamp France", "currency": "EUR"},
        {"offer_id": "fr2", "market": "fr", "price": 135, "url": "https://r.fr/orig", "title": "Le Pliage Original Tote Bag L", "kind": "retailer", "seller": "Shop", "currency": "EUR"},
        {"offer_id": "it3", "market": "it", "price": 135, "url": "https://r.it/orig", "title": "Longchamp Le Pliage Original Tote Bag L", "kind": "retailer", "seller": "Spinnaker", "currency": "EUR"},
        {"offer_id": "jp4", "market": "jp", "price": 9000, "url": "https://r.jp/one", "title": "Le Pliage One L", "kind": "retailer", "seller": "JP", "currency": "JPY"},
    ])
    p = make_proposal(product_name="Longchamp Le Pliage Original L tote")
    p["destinations"] = [{"country": "fr", "offer_id": "fr1"}, {"country": "es"}]
    out = json.loads(box.run("propose_comparison", p))
    assert out["status"] == "pending_user_approval", out
    got = {d.country: d.price_url for d in box.proposal.destinations}
    assert got == {"fr": "https://r.fr/orig", "it": "https://r.it/orig"}
    assert "jp" in out["left_out"] and "es" in out["left_out"]


def test_unstated_home_defaults_to_nyc(policy):
    box = toolbox(policy)
    box.user_message = box.user_text = "The bag is $3,000 in the US and €2,500 in Paris. Which is cheaper?"
    p = make_proposal(us_tax_location="New York City, NY", provenance={"us_price_usd": "user", "fr_price_eur": "user", "us_tax_location": "default"})
    assert json.loads(box.run("propose_comparison", p))["status"] == "pending_user_approval"
    # Another place the model assumed is still rejected (only NYC is the default).
    p = make_proposal(us_tax_location="Chicago", provenance={"us_price_usd": "user", "fr_price_eur": "user", "us_tax_location": "default"})
    assert json.loads(box.run("propose_comparison", p))["status"] == "invalid"


def test_rejected_unsupported_country_is_named_in_the_reply():
    # Eval 2026-12-10: the guard rejected Lisbon, the model's reply still talked about a card, and the generic
    # fallback asked the user to "confirm the exact item" instead of saying Portugal isn't covered.
    import json as _json
    from worldwise.agent import no_card_text
    err = ("The user is asking about lisbon, portugal, which Worldwise doesn't support (supported: France, Italy, Spain, "
           "Netherlands, Germany, Japan, South Korea, Thailand). Do not propose; tell the user it isn't supported yet.")
    calls = [{"name": "propose_comparison", "args": {}, "result": _json.dumps({"status": "invalid", "errors": [err]})}]
    text = no_card_text(calls)
    assert "doesn't support Lisbon, Portugal" in text and "Thailand" in text


def test_cheapest_places_with_listed_countries_searches_and_compares_only_those(policy):
    from worldwise import prices, ROOT
    box = Toolbox(policy, RuleCorpus(), price_fetch=prices.fixture_fetch(ROOT / "evals" / "fixtures" / "prices"))
    box.user_message = box.user_text = "I live in NYC. Where is the Le Pliage Original L cheapest: Paris, Milan or Tokyo? It's $3,000 in New York."
    out = json.loads(box.run("search_prices", {"brand": "Longchamp", "queries": {m: "Longchamp Le Pliage Original L" for m in prices.MARKETS}}))
    searched = {m for m in out if m in prices.MARKETS}
    assert searched <= {"us", "fr", "it", "jp"} and "it" in searched
    assert "es" in out["not_searched"]
    # A proposal with an unlisted country keeps only the listed ones.
    p = make_proposal(product_name="Longchamp Le Pliage Original L tote")
    p["destinations"].append({"country": "es", "price_local": "2500", "price_provenance": "user"})
    json.loads(box.run("propose_comparison", p))
    assert box.proposal is None or {d.country for d in box.proposal.destinations} <= {"fr", "it", "jp"}


def test_cheapest_places_without_listed_countries_still_searches_all(policy):
    box = toolbox(policy)
    box.user_message = box.user_text = "I live in NYC. Where in the world is the bag cheapest?"
    assert box._listed_countries() == []
