"""Human-in-the-loop gate: nothing is calculated until the user approves a valid proposal.

The proposal the browser sends back may have been edited, so it is validated again here,
and the eligibility questions only the user can answer must be answered. One approval runs
the calculator for every included destination (or suggested item) and ranks the results.
"""

from pydantic import ValidationError

from refundroute.calculator import CalculationError, calculate
from refundroute.catalog import Catalog, market_price, verified_destinations
from refundroute.fx import current_rate
from refundroute.policy import Policy
from refundroute.ranking import rank_items, rank_places, skipped_row
from refundroute.schemas import ComparisonProposal, DestinationQuote, SuggestionProposal

# Questions only the traveler can answer. The review card cannot be approved with these blank.
# Plus one "Are you N or older?" per minimum age N of the countries compared (see age_thresholds).
REQUIRED_ANSWERS = {
    "stay_days": "How many days will you stay abroad?",
}

# How each review-card field is named to the user. The schema's own messages are written for
# the model (field names, enum values); people see these instead.
FIELD_PROMPTS = {
    "product_name": "the product name (including size or material, if it has variants)",
    "us_price_usd": "the US price in dollars",
    "price_local": "the price in {country}",
    "us_tax_location": "the US city or state where you'd buy it, so I can look up the sales tax",
    "us_tax_rate_percent": "the US sales tax rate as a percent",
    "usd_per_unit": "the exchange rate for {country}",
    "other_purchases_usd": "the value of your other purchases",
    "duty_rate_percent": "the US duty rate for this item, as a percent (or leave it blank)",
    "same_store_total_local": "your total in that shop in {country}",
    "quoted_refund_local": "the refund the shop in {country} quoted",
    "us_tax_mode": "how to handle US sales tax",
    "item_category": "the item type",
    "shop_offers_tax_free": "whether the shop in {country} offers tax-free sales",
    "stay_days": "how many days you'll stay abroad",
    "destinations": "at least one country to compare",
    "product_ids": "at least one item",
    "category": "the category",
}
NUMBER_FIELDS = {"us_price_usd", "price_local", "us_tax_rate_percent", "usd_per_unit", "other_purchases_usd", "duty_rate_percent",
                 "same_store_total_local", "quoted_refund_local", "stay_days"}

# Cross-field rules in the schemas' model validators, keyed by a phrase of their message.
CONSISTENCY_MESSAGES = {
    "us_tax_location is empty": "Where in the US would you buy it? Enter a city or state under US sales tax, or pick another way to handle tax.",
    "us_tax_rate_percent is empty": "What's the US sales tax rate? Enter it as a percent under US sales tax, or pick another way to handle tax.",
    "same_store_total_local must include": "Your total in a shop includes this item, so it can't be less than that country's price. Please check it.",
    "quoted_refund_local must be less": "A refund the shop quoted should be less than that country's price. Please check it.",
    "price_url is empty": "A price marked as found online needs its listing link. Re-enter the price yourself, or ask in the chat to search again.",
    "only once": "Each country (or item) can appear only once. Remove the duplicate.",
}


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _country_for(loc: tuple, payload: dict, policy: Policy) -> str:
    if len(loc) >= 2 and loc[0] == "destinations" and isinstance(loc[1], int):
        try:
            code = payload["destinations"][loc[1]]["country"]
            return policy.country(code).name
        except (KeyError, IndexError, TypeError):
            return f"destination {loc[1] + 1}"
    return "that country"


def _friendly(err: dict, payload: dict, policy: Policy) -> str:
    """One pydantic error, said the way a person would ask for the missing piece."""
    loc = tuple(err["loc"])
    field = next((str(x) for x in reversed(loc) if isinstance(x, str)), "")
    if not field or (len(loc) == 2 and loc[0] == "destinations" and isinstance(loc[1], int)):  # a cross-field rule
        msg = err["msg"]
        return next((text for key, text in CONSISTENCY_MESSAGES.items() if key in msg), "Something in the details doesn't add up. Please check the fields and try again.")
    what = FIELD_PROMPTS.get(field, field.replace("_", " ")).format(country=_country_for(loc, payload, policy))
    kind = err["type"]
    if kind in ("missing", "too_short") or (kind == "string_too_short" and _blank(err.get("input"))):
        return f"Please enter {what}."
    if field in NUMBER_FIELDS:
        if kind in ("greater_than", "greater_than_equal"):
            return f"Please enter {what} as a number above zero." if kind == "greater_than" else f"{what[0].upper() + what[1:]} can't be negative."
        if kind in ("less_than_equal", "less_than"):
            return f"{what[0].upper() + what[1:]} looks too large. Please check it."
        return f"Please enter {what} as a plain number, like 1250 (no currency signs)."
    if kind.startswith("string_too"):
        return f"Please shorten {what}." if "long" in kind else f"Please give a bit more detail for {what}."
    return f"Please check {what}."


def _technical(errors: list[dict]) -> list[str]:
    return [f"{'.'.join(str(x) for x in err['loc']) or 'proposal'}: {err['msg']}" for err in errors]


def age_question(age: int) -> str:
    return f"Are you {age} or older?"


def age_thresholds(policy: Policy, codes) -> list[int]:
    """The distinct verified minimum ages among these countries: the card asks one yes/no question per age."""
    ages = set()
    for code in codes:
        if code in policy.countries and (m := policy.country(code).get("min_age")):
            ages.add(int(m.value))
    return sorted(ages)


def _countries_in(payload: dict, catalog: Catalog) -> list[str]:
    """Countries this (possibly invalid) payload would be calculated for."""
    if "product_ids" in payload or "category" in payload:
        products = [catalog.get(i) for i in payload.get("product_ids") or [] if isinstance(i, str)]
        return sorted({c for p in products if p for c in verified_destinations(p)})
    dests = payload.get("destinations")
    return [d.get("country") for d in dests if isinstance(d, dict)] if isinstance(dests, list) else []


def _required(payload: dict, policy: Policy, catalog: Catalog) -> tuple[list[str], list[str]]:
    friendly = [f"Please answer at the top of the card: {q}" for f, q in REQUIRED_ANSWERS.items() if payload.get(f) is None]
    technical = [f"{f}: required answer is missing" for f in REQUIRED_ANSWERS if payload.get(f) is None]
    answers = payload.get("age_at_least") if isinstance(payload.get("age_at_least"), dict) else {}
    for age in age_thresholds(policy, _countries_in(payload, catalog)):
        if not isinstance(answers.get(str(age), answers.get(age)), bool):
            friendly.append(f"Please answer at the top of the card: {age_question(age)}")
            technical.append(f"age_at_least.{age}: required answer is missing")
    return friendly, technical


def _invalid(payload: dict, e: ValidationError, policy: Policy, catalog: Catalog) -> tuple[list[str], list[str]]:
    """Everything the user still needs to fix, at once.

    Pydantic stops before the cross-field rules when a single field is invalid, so the tax and
    eligibility checks are repeated here on the raw payload to list them together."""
    errors, details = _required(payload, policy, catalog)
    errors += [_friendly(err, payload, policy) for err in e.errors()]
    mode = payload.get("us_tax_mode")
    if mode == "location" and _blank(payload.get("us_tax_location")):
        errors.append(CONSISTENCY_MESSAGES["us_tax_location is empty"])
    if mode == "rate" and _blank(payload.get("us_tax_rate_percent")):
        errors.append(CONSISTENCY_MESSAGES["us_tax_rate_percent is empty"])
    return list(dict.fromkeys(errors)), details + _technical(e.errors())


def _rates(policy: Policy, destinations: list[DestinationQuote]) -> tuple[dict, list[str]]:
    """The FX quote per currency needed (None where the user typed their own rate), and any currency with no rate at all."""
    quotes, missing = {}, []
    for d in destinations:
        cur = policy.country(d.country).currency
        if d.usd_per_unit is not None or cur in quotes:
            continue
        quotes[cur] = current_rate(policy, cur)
        if quotes[cur] is None:
            missing.append(cur)
    return quotes, missing


def _results(p: ComparisonProposal, policy: Policy):
    """(results, skipped rows). A destination whose currency has no exchange rate at all is skipped with the reason,
    instead of blocking the others; if every destination is skipped, that is an error."""
    quotes, missing = _rates(policy, p.destinations)
    results, skipped = [], []
    for d in p.destinations:
        cp = policy.country(d.country)
        if d.usd_per_unit is None and cp.currency in missing:
            skipped.append(skipped_row(d.country, cp.name, f"no checked {cp.currency}→USD exchange rate right now; enter your own rate on the card to include {cp.name}"))
            continue
        results.append(calculate(p, policy, quotes.get(cp.currency), d))
    if not results:
        raise CalculationError(f"No checked exchange rate is on file for {', '.join(missing)}. Enter your own rate for that country, or remove it.")
    return results, skipped


def approve(payload: dict, policy: Policy, catalog: Catalog) -> tuple[dict | None, list[str], list[str]]:
    """Returns ({"kind": ..., "result": ...}, [], []) on success, or (None, errors, details): errors in plain
    language for the review card, details as the raw validation messages behind them.

    kind: "comparison" (one destination), "ranking" (several destinations), "suggestions"."""
    if "product_ids" in payload or "category" in payload:
        return _approve_suggestions(payload, policy, catalog)
    try:
        proposal = ComparisonProposal.model_validate(payload)
    except ValidationError as e:
        errors, details = _invalid(payload, e, policy, catalog)
        return None, errors, details

    errors, details = _required(payload, policy, catalog)
    searched = []
    if proposal.us_price_basis == "price_search":
        searched.append(("us", proposal.us_listing_confirmed))
    searched += [(d.country, d.listing_confirmed) for d in proposal.destinations if d.price_basis == "price_search"]
    unconfirmed = [code for code, ok in searched if ok is not True]
    if unconfirmed:
        names = ", ".join("the US" if c == "us" else policy.country(c).name for c in unconfirmed)
        errors.append(f"Please open the online listings for {names} and confirm each is the same item you want (the tick on each row), or remove that row.")
        details.append(f"listing_confirmed: must be true for searched prices ({', '.join(unconfirmed)})")
    if proposal.product_id and catalog.get(proposal.product_id) is None:
        errors.append("That product isn't in the RefundRoute catalog anymore. Ask about it again in the chat, or enter the prices yourself.")
        details.append(f"product_id: unknown catalog id '{proposal.product_id}'")
    if errors:
        return None, errors, details

    try:
        results, skipped = _results(proposal, policy)
    except CalculationError as e:
        return None, [str(e)], [f"calculator: {e}"]
    if len(proposal.destinations) == 1:
        return {"kind": "comparison", "result": results[0]}, [], []
    return {"kind": "ranking", "result": rank_places(results, skipped=skipped)}, [], []


def _approve_suggestions(payload: dict, policy: Policy, catalog: Catalog):
    try:
        proposal = SuggestionProposal.model_validate(payload)
    except ValidationError as e:
        errors, details = _invalid(payload, e, policy, catalog)
        return None, errors, details
    errors, details = _required(payload, policy, catalog)
    unknown = [i for i in proposal.product_ids if catalog.get(i) is None]
    if unknown:
        errors.append("Some suggested items aren't in the catalog anymore. Ask for suggestions again in the chat.")
        details.append(f"product_ids: unknown catalog ids {unknown}")
    if errors:
        return None, errors, details

    per_item = []
    try:
        for pid in proposal.product_ids:
            product = catalog.get(pid)
            us_price = market_price(product, "us")
            dests = [
                DestinationQuote(country=c, price_local=market_price(product, c), price_basis="catalog", price_provenance="catalog")
                for c in verified_destinations(product)
            ]
            name = f"{product['brand']} {product['name']}, {product['variant']}"
            if us_price is None or not dests:
                per_item.append((pid, name, []))
                continue
            item = ComparisonProposal(
                # One duty rate can't fit several different items, so suggestions never use one (ranked before that duty).
                **proposal.model_dump(exclude={"category", "product_ids", "provenance", "uncertainties", "item_category", "duty_rate_percent"}),
                product_name=name, product_id=pid, us_price_usd=us_price, us_price_basis="catalog",
                item_category=product.get("category", "other"), destinations=dests,
                provenance={**proposal.provenance, "us_price_usd": "catalog"},
            )
            per_item.append((pid, name, _results(item, policy)[0]))
    except CalculationError as e:
        return None, [str(e)], [f"calculator: {e}"]
    return {"kind": "suggestions", "result": rank_items(per_item, proposal.category)}, [], []
