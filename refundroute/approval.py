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


def approve(payload: dict, policy: Policy, catalog: Catalog) -> tuple[ComparisonResult | None, list[str]]:
    """Returns (result, []) on success, or (None, errors) for the review card to show."""
    try:
        proposal = ComparisonProposal.model_validate(payload)
    except ValidationError as e:
        return None, [f"{'.'.join(str(x) for x in err['loc']) or 'proposal'}: {err['msg']}" for err in e.errors()]

    errors = [f"Please answer: {question}" for field, question in REQUIRED_ANSWERS.items() if getattr(proposal, field) is None]
    searched = [side for side in ("us", "fr") if getattr(proposal, f"{side}_price_basis") == "price_search"]
    if searched and proposal.listings_confirmed is not True:
        errors.append("Please open the online listings and confirm they are the same item you want (the checkbox under the prices).")
    if proposal.product_id and catalog.get(proposal.product_id) is None:
        errors.append(f"Unknown product id '{proposal.product_id}'.")
    if errors:
        return None, errors

    try:
        # A rate the user typed wins; otherwise fetch the latest (live, or the stored fallback).
        quote = None if proposal.usd_per_eur is not None else current_rate(policy)
        return calculate(proposal, policy, quote), []
    except CalculationError as e:
        return None, [str(e)]
