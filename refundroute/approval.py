"""Human-in-the-loop gate: nothing is calculated until the user approves a valid proposal.

The proposal the browser sends back may have been edited, so it is validated again here,
and the eligibility questions only the user can answer must be answered.
"""

from pydantic import ValidationError

from refundroute.calculator import CalculationError, calculate
from refundroute.fx import current_rate
from refundroute.catalog import Catalog
from refundroute.policy import Policy
from refundroute.schemas import ComparisonProposal, ComparisonResult

# Questions only the traveler can answer. The review card cannot be approved with these blank.
REQUIRED_ANSWERS = {
    "age_16_or_over": "Are you 16 or older?",
    "stay_under_6_months": "Is your stay in France under 6 months?",
}


# How each review-card field is named to the user. The schema's own messages are written for
# the model (field names, enum values); people see these instead.
FIELD_PROMPTS = {
    "product_name": "the product name (including size or material, if it has variants)",
    "us_price_usd": "the US price in dollars",
    "fr_price_eur": "the price in France in euros",
    "us_tax_location": "the US city or state where you'd buy it, so I can look up the sales tax",
    "us_tax_rate_percent": "the US sales tax rate as a percent",
    "usd_per_eur": "the exchange rate",
    "other_purchases_usd": "the value of your other purchases",
    "same_store_total_eur": "your same-day total in that shop",
    "quoted_refund_eur": "the refund the shop quoted",
    "us_tax_mode": "how to handle US sales tax",
    "item_category": "the item type",
    "shop_offers_tax_free": "whether the shop offers tax-free sales",
}
NUMBER_FIELDS = {"us_price_usd", "fr_price_eur", "us_tax_rate_percent", "usd_per_eur", "other_purchases_usd", "same_store_total_eur", "quoted_refund_eur"}

# Cross-field rules in ComparisonProposal._consistent, keyed by a phrase of their message.
CONSISTENCY_MESSAGES = {
    "us_tax_location is empty": "Where in the US would you buy it? Enter a city or state under US sales tax, or pick another way to handle tax.",
    "us_tax_rate_percent is empty": "What's the US sales tax rate? Enter it as a percent under US sales tax, or pick another way to handle tax.",
    "same_store_total_eur must include": "Your same-day total in that shop includes this item, so it can't be less than the France price. Please check it.",
    "quoted_refund_eur must be less": "The refund the shop quoted should be less than the France price. Please check it.",
    "price_url is empty": "A price marked as found online needs its listing link. Re-enter the price yourself, or ask in the chat to search again.",
}


def _blank(value) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _friendly(err: dict) -> str:
    """One pydantic error, said the way a person would ask for the missing piece."""
    field = str(err["loc"][0]) if err["loc"] else ""
    if not field:  # a cross-field rule from the model validator
        msg = err["msg"]
        return next((text for key, text in CONSISTENCY_MESSAGES.items() if key in msg), "Something in the details doesn't add up. Please check the fields and try again.")
    what = FIELD_PROMPTS.get(field, field.replace("_", " "))
    kind = err["type"]
    if kind == "missing" or (kind == "string_too_short" and _blank(err.get("input"))):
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


def _user_errors(payload: dict, e: ValidationError | None) -> list[str]:
    """Everything the user still needs to fix, at once.

    Pydantic stops before the cross-field rules when a single field is invalid, so the
    tax and eligibility checks are repeated here on the raw payload to list them together."""
    errors = []
    for field, question in REQUIRED_ANSWERS.items():
        if payload.get(field) is None:
            errors.append(f"Please answer at the top of the card: {question}")
    if e is not None:
        errors += [_friendly(err) for err in e.errors()]
        mode = payload.get("us_tax_mode")
        if mode == "location" and _blank(payload.get("us_tax_location")):
            errors.append(CONSISTENCY_MESSAGES["us_tax_location is empty"])
        if mode == "rate" and _blank(payload.get("us_tax_rate_percent")):
            errors.append(CONSISTENCY_MESSAGES["us_tax_rate_percent is empty"])
    return list(dict.fromkeys(errors))  # dedupe, keep order


def _technical(payload: dict, e: ValidationError | None) -> list[str]:
    """The raw validation messages behind the friendly ones, for the card's "Technical details"."""
    details = [f"{field}: required answer is missing" for field in REQUIRED_ANSWERS if payload.get(field) is None]
    if e is not None:
        details += [f"{'.'.join(str(x) for x in err['loc']) or 'proposal'}: {err['msg']}" for err in e.errors()]
    return details


def approve(payload: dict, policy: Policy, catalog: Catalog) -> tuple[ComparisonResult | None, list[str], list[str]]:
    """Returns (result, [], []) on success, or (None, errors, details): errors in plain language
    for the review card, details as the raw validation messages behind them."""
    try:
        proposal = ComparisonProposal.model_validate(payload)
    except ValidationError as e:
        return None, _user_errors(payload, e), _technical(payload, e)

    errors = _user_errors(payload, None)
    details = _technical(payload, None)
    searched = [side for side in ("us", "fr") if getattr(proposal, f"{side}_price_basis") == "price_search"]
    if searched and proposal.listings_confirmed is not True:
        errors.append("Please open the online listings and confirm they are the same item you want (the checkbox under the prices).")
        details.append(f"listings_confirmed: must be true when {' and '.join(f'{s}_price_basis' for s in searched)} is 'price_search'")
    if proposal.product_id and catalog.get(proposal.product_id) is None:
        errors.append("That product isn't in the RefundRoute catalog anymore. Ask about it again in the chat, or enter the prices yourself.")
        details.append(f"product_id: unknown catalog id '{proposal.product_id}'")
    if errors:
        return None, errors, details

    try:
        # A rate the user typed wins; otherwise fetch the latest (live, or the stored fallback).
        quote = None if proposal.usd_per_eur is not None else current_rate(policy)
        return calculate(proposal, policy, quote), [], []
    except CalculationError as e:
        return None, [str(e)], [f"calculator: {e}"]
