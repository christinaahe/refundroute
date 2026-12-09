import json
from decimal import Decimal

from refundroute.approval import approve
from refundroute.rules import RuleCorpus
from refundroute.tools import TOOLS, Toolbox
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
    assert json.loads(box.run("get_sales_tax", {"location": "New York"}))["rate"] is None  # city or state? ask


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
    box.run("get_sales_tax", {"location": "New York"})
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
    box.user_message = "I live in NYC. The bag is $2,200 in New York."
    box.run("get_sales_tax", {"location": "New York"})  # ambiguous: fails
    box.run("get_sales_tax", {"location": "NYC"})  # the user's own words: clears
    assert json.loads(box.run("propose_comparison", make_proposal()))["status"] == "pending_user_approval"

    box = toolbox(policy)
    box.user_message = "I live in New York."
    box.run("get_sales_tax", {"location": "New York"})
    box.run("get_sales_tax", {"location": "New York City"})  # model's reinterpretation: stays blocked
    assert json.loads(box.run("propose_comparison", make_proposal()))["status"] == "invalid"


def test_location_state_suffix_is_ignored(policy):
    assert policy.sales_tax("NYC, NY") is not None
    assert policy.sales_tax("Brooklyn, New York") is not None
    assert policy.sales_tax("New York") is None  # still ambiguous: city or state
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
    from refundroute.tools import numbers_in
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
    box.user_message = "I'm going to Berlin. Is the bag cheaper in Germany? It's €2,500 there and $3,000 here."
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
    assert policy.sales_tax("New York, USA") is None  # bare New York stays ambiguous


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
    from refundroute.tools import amounts_in_currency
    text = "It's €89.95 in Paris, 1 550 EUR elsewhere, $99.90 here and 12,000 yen in Tokyo."
    assert amounts_in_currency(text, "EUR") == {Decimal("89.95"), Decimal("1550")}
    assert amounts_in_currency(text, "JPY") == {Decimal("12000")}
    assert amounts_in_currency(text, "THB") == set()


def test_claims_card_detection():
    from refundroute.agent import _claims_card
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
