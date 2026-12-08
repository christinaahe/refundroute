"""Deterministic price math. The model never does arithmetic (CLAUDE.md §5).

One call compares one item in one destination with the US. Every line item is rounded to
cents, and totals are sums of rounded line items, so the numbers a user sees always add up.
Destination numbers come from policy.json -> countries.<code>; an unverified number is never
used (the line says "not calculated").
"""

from decimal import ROUND_HALF_UP, Decimal

from refundroute.fx import FxQuote
from refundroute.fx import fallback as fx_fallback
from refundroute.policy import CountryPolicy, Policy, Sourced
from refundroute.schemas import (
    ChecklistStage,
    Citation,
    ComparisonProposal,
    ComparisonResult,
    DestinationQuote,
    EligibilityCheck,
    LineItem,
    Verdict,
)

CENT = Decimal("0.01")
ZERO = Decimal("0")
DAYS_PER_MONTH_MIN, DAYS_PER_MONTH_MAX = 28, 31  # a stay in days is compared with a limit in months conservatively

CBP_RETURN_URL = "https://www.cbp.gov/travel/us-citizens/know-before-you-go/what-expect-when-you-return"
HTS_URL = "https://hts.usitc.gov/"  # the official Harmonized Tariff Schedule (item-specific duty rates)
SYMBOLS = {"EUR": "€", "GBP": "£", "JPY": "¥", "KRW": "₩", "CHF": "CHF "}
NO_DECIMALS = {"JPY", "KRW"}


class CalculationError(ValueError):
    """The approved proposal cannot be calculated (e.g. no exchange rate)."""


def money(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def usd(amount: Decimal) -> str:
    return f"${money(amount):,.2f}"


def local(amount: Decimal, currency: str) -> str:
    symbol = SYMBOLS.get(currency, currency + " ")
    if currency in NO_DECIMALS:
        return f"{symbol}{amount.quantize(Decimal('1'), rounding=ROUND_HALF_UP):,}"
    return f"{symbol}{money(amount):,.2f}"


def eur(amount: Decimal) -> str:
    return local(amount, "EUR")


def pct(share: Decimal) -> str:
    """0.08875 -> '8.875%'."""
    text = f"{(share * 100).normalize():f}"
    return f"{text}%"


def span(low: Decimal | None, high: Decimal | None) -> str:
    if low is None and high is None:
        return "unknown"
    if low is None:
        return f"up to {usd(high)}"
    if high is None:
        return f"at least {usd(low)}"
    return usd(low) if money(low) == money(high) else f"{usd(low)}–{usd(high)}"


def flat_rate_duty(value: Decimal, exemption: Decimal, band: Decimal, rate: Decimal) -> Decimal:
    """Duty at the flat rate on value above the exemption, up to the band (19 CFR 148.101–102)."""
    return min(max(ZERO, value - exemption), band) * rate


def calculate(p: ComparisonProposal, policy: Policy, fx_quote: FxQuote | None = None, destination: DestinationQuote | None = None) -> ComparisonResult:
    """Compare p's item in one destination (default: the first) with the US.

    fx_quote: the rate to use for that destination's currency (live or fallback). Omitted, the stored
    policy rate is used, which keeps tests reproducible."""
    d = destination or p.destinations[0]
    cp = policy.country(d.country)
    cur = cp.currency
    citations: dict[str, Citation] = {}

    def cite(s: Sourced) -> str:
        citations.setdefault(s.source, Citation(title=s.source_title, url=s.source, checked=s.checked))
        return s.source

    not_included: list[str] = []
    assumptions: list[str] = []

    # --- Exchange rate ---
    quote = fx_quote if fx_quote is not None else fx_fallback(policy, cur)
    if d.usd_per_unit is not None:
        fx = d.usd_per_unit
        assumptions.append(f"Exchange rate you entered: 1 {cur} = {fx} USD.")
    elif quote is not None:
        fx = quote.usd_per_unit
        citations.setdefault(quote.source, Citation(title=quote.source_title, url=quote.source, checked=quote.as_of))
        where = "latest ECB reference rate" if quote.live else "stored ECB reference rate; the live rate was unavailable"
        assumptions.append(
            f"Exchange rate: 1 {cur} = {fx} USD ({where}, {quote.as_of}). This is a mid-market reference rate: what you actually pay "
            "depends on your card's conversion rate and any foreign transaction fee (often up to 3%), which are not included. "
            f"If the shop offers to charge you in dollars, paying in {cur} is usually cheaper."
        )
    else:
        raise CalculationError(f"No checked exchange rate is on file for {cur}. Enter the {cur}→USD rate.")

    # --- US side ---
    us_lines = [LineItem(label="US list price", low=money(p.us_price_usd), high=money(p.us_price_usd), kind=_us_kind(p),
                         note=_basis_note(p.us_price_basis, p.us_price_listing), source_url=p.us_price_url if p.us_price_basis == "price_search" else None)]
    us_tax = ZERO
    if p.us_tax_mode == "included":
        assumptions.append("The US price already includes sales tax.")
    elif p.us_tax_mode == "omitted":
        not_included.append("US sales tax (you chose to leave it out)")
    elif p.us_tax_mode == "rate":
        us_tax = money(p.us_price_usd * p.us_tax_rate_percent / 100)
        us_lines.append(LineItem(label=f"Sales tax ({p.us_tax_rate_percent}%, your rate)", low=us_tax, high=us_tax, kind="user"))
    else:
        found = policy.sales_tax(p.us_tax_location or "")
        exemption = policy.clothing_exemption(p.us_tax_location or "")
        if found and p.item_category == "clothing_footwear" and exemption and p.us_price_usd < exemption.value:
            label, _ = found
            us_lines.append(LineItem(
                label=f"Sales tax ({label}): exempt", low=ZERO, high=ZERO, kind="sourced", source_url=cite(exemption),
                note=f"Clothing and footwear under {usd(exemption.value)} per item or pair are exempt from sales tax here.",
            ))
        elif found:
            label, rate = found
            us_tax = money(p.us_price_usd * rate.value)
            note = ""
            if p.item_category == "clothing_footwear" and exemption:
                note = f"Clothing and footwear are exempt only under {usd(exemption.value)}; this item is above that."
            us_lines.append(LineItem(label=f"Sales tax ({label}, {pct(rate.value)})", low=us_tax, high=us_tax, kind="sourced", source_url=cite(rate), note=note))
        else:
            us_lines.append(LineItem(label=f"Sales tax ({p.us_tax_location})", low=None, high=None, kind="not_calculated", note="No checked rate on file for this location."))
            not_included.append(f"US sales tax for {p.us_tax_location} (no checked rate on file; enter the rate to include it)")
    us_total = money(p.us_price_usd) + us_tax

    # --- Destination: price ---
    tax_word = "VAT" if d.country in ("fr", "it", "es", "nl", "gb", "ch", "kr") else "consumption tax"
    dest_price_usd = money(d.price_local * fx)
    dest_lines = [
        LineItem(
            label=f"{cp.name} list price ({local(d.price_local, cur)}, {tax_word} included)",
            low=dest_price_usd,
            high=dest_price_usd,
            kind=_dest_kind(d),
            note=_basis_note(d.price_basis, d.price_listing),
            source_url=d.price_url if d.price_basis == "price_search" else None,
        )
    ]
    assumptions.append(f"The {cp.name} list price already includes {tax_word}; it is not added again.")

    # --- Destination: tax refund ---
    refund_low, refund_high, refund_status, refund_line = _refund(p, d, cp, fx, cite, assumptions, tax_word)
    dest_lines.append(refund_line)
    if refund_status == "not_calculated":
        not_included.append(f"{tax_word} refund ({cp.name}'s refund rules or tax rate are not verified yet)")

    # --- US customs on return ---
    customs_low, customs_high, customs_status, customs_lines, above_band = _customs(
        p, policy, d.price_local * fx, cite, assumptions, cp.name, tax_word)
    dest_lines.extend(customs_lines)
    flat_ceiling = _flat_ceiling(policy)
    if customs_status == "not_calculated":
        not_included.append("US customs duty (the exemption or duty rate is not verified yet)")
    elif customs_status == "partial":
        not_included.append(f"US duty on the {usd(above_band)} of value above {usd(flat_ceiling)} (its rate depends on the item's "
                            "tariff code; enter the rate on the review card to include it)")

    # --- Totals (sums of rounded lines) ---
    net_high = None if customs_high is None else dest_price_usd - refund_low + customs_high
    net_low = None if refund_high is None else dest_price_usd - refund_high + customs_low
    savings_low = None if net_high is None else us_total - net_high
    savings_high = None if net_low is None else us_total - net_low
    # Before the above-band duty: the same, with customs = the flat-rate part only (known whenever customs is "partial").
    if customs_status == "partial":
        before_low = us_total - (dest_price_usd - refund_low + customs_low)
        before_high = None if refund_high is None else us_total - (dest_price_usd - refund_high + customs_low)
    else:
        before_low, before_high = savings_low, savings_high
    if customs_status == "partial" and refund_high is not None:
        headline = _headline_before_duty(cp.name, us_total, dest_price_usd - refund_high + customs_low,
                                         dest_price_usd - refund_low + customs_low, above_band, flat_ceiling)
    else:
        headline = _headline(cp.name, tax_word, us_total, net_low, net_high, dest_price_usd + customs_low)

    timeline = _timeline(refund_status, cp, policy)
    return ComparisonResult(
        product_name=p.product_name,
        country=d.country,
        country_name=cp.name,
        currency=cur,
        headline=headline,
        verdict=_verdict(savings_low, savings_high, where=f"in {cp.name}"),
        eligibility=_eligibility(p, d, cp, tax_word),
        timeline=timeline,
        us_total_usd=us_total,
        dest_net_low_usd=net_low,
        dest_net_high_usd=net_high,
        savings_low_usd=savings_low,
        savings_high_usd=savings_high,
        refund_status=refund_status,
        customs_status=customs_status,
        above_band_usd=above_band,
        savings_before_duty_low_usd=before_low,
        savings_before_duty_high_usd=before_high,
        us_lines=us_lines,
        dest_lines=dest_lines,
        not_included=not_included,
        assumptions=assumptions,
        checklist=[f"{stage.title}: {item}" for stage in timeline for item in stage.items],
        citations=list(citations.values()),
    )


BASIS_NOTES = {
    "catalog": "From RefundRoute's catalog (official brand site, checked date on file).",
    "brand_website": "From the brand's website (entered by you).",
    "sales_associate_quote": "Quoted by a sales associate (entered by you).",
    "other": "Entered by you.",
}


def _basis_note(basis: str | None, listing: dict | None) -> str:
    if basis == "price_search":
        listing = listing or {}
        store = "the brand's own store" if listing.get("kind") == "official" else "a retailer"
        found = f", found {listing['found_at']}" if listing.get("found_at") else ""
        return f"Online listing from {listing.get('seller') or 'a seller'} ({store}{found}). Prices change: open the link to check it's the same item."
    return BASIS_NOTES.get(basis, "")


def _us_kind(p: ComparisonProposal) -> str:
    if p.us_price_basis == "price_search":
        return "found_online"
    return "sourced" if p.provenance.get("us_price_usd") == "catalog" or p.us_price_basis == "catalog" else "user"


def _dest_kind(d: DestinationQuote) -> str:
    if d.price_basis == "price_search":
        return "found_online"
    return "sourced" if d.price_provenance == "catalog" or d.price_basis == "catalog" else "user"


def _refund(p: ComparisonProposal, d: DestinationQuote, cp: CountryPolicy, fx, cite, assumptions, tax_word):
    """Returns (low_usd, high_usd or None, status, line). low is always known (a refund is never negative)."""
    cur = cp.currency
    label = "VAT refund (détaxe)" if cp.code == "fr" else f"{tax_word} refund"
    available = cp.flag("refund_available")
    minimum = cp.min_purchase()
    min_age = cp.get("min_age")
    max_stay = cp.get("max_stay_months")
    rule_url = cp.refund_rule_url

    if available is not None and available[0] is False:
        line = LineItem(label=label, low=ZERO, high=ZERO, kind="sourced", source_url=cite(available[1]),
                        note=f"{cp.name} has no tourist {tax_word} refund for goods bought in shops, so the price you pay is final.")
        return ZERO, ZERO, "no_scheme", line

    age_ok = p.age_at_least.get(int(min_age.value)) if min_age else None
    reasons = []
    if min_age and age_ok is False:
        cite(min_age)
        reasons.append(f"travelers must be {min_age.value} or older")
    if max_stay and p.stay_days is not None and p.stay_days > max_stay.value * DAYS_PER_MONTH_MAX:
        cite(max_stay)
        reasons.append(f"the stay in {cp.name} must be under {max_stay.value} months")
    if d.shop_offers_tax_free == "no":
        reasons.append("the shop does not offer tax-free sales")
    store_total = d.same_store_total_local or d.price_local
    if minimum:
        amount, comparison, scope = minimum
        too_low = store_total <= amount.value if comparison == "over" else store_total < amount.value
        if too_low:
            cite(amount)
            need = "over" if comparison == "over" else "at least"
            reasons.append(f"the {scope} total ({local(store_total, cur)}) must be {need} {local(amount.value, cur)}")
    if reasons:
        line = LineItem(label=label, low=ZERO, high=ZERO, kind="sourced", note="Not eligible: " + "; ".join(reasons) + ".", source_url=rule_url)
        return ZERO, ZERO, "not_eligible", line

    if available is None and d.quoted_refund_local is None:
        line = LineItem(label=label, low=None, high=None, kind="not_calculated",
                        note=f"{cp.name}'s tourist refund rules are not verified yet, so the refund is not estimated. Enter the refund the shop quotes to include it.")
        return ZERO, None, "not_calculated", line

    unconfirmed = []
    if min_age and age_ok is None:
        unconfirmed.append(f"age {min_age.value} or over")
    elif not min_age:
        unconfirmed.append("the minimum age rule")
    if max_stay and p.stay_days is None:
        unconfirmed.append(f"stay under {max_stay.value} months")
    elif max_stay and p.stay_days is not None and p.stay_days >= max_stay.value * DAYS_PER_MONTH_MIN:
        unconfirmed.append(f"stay under {max_stay.value} months (your stay is close to the limit)")
    elif not max_stay:
        unconfirmed.append("the maximum stay rule")
    if d.shop_offers_tax_free == "unknown":
        unconfirmed.append("the shop offers tax-free sales")
    if minimum is None:
        unconfirmed.append("the minimum purchase rule")
    uncertain = bool(unconfirmed)
    if uncertain:
        assumptions.append(f"Not confirmed for {cp.name}: " + ", ".join(unconfirmed) + ". The low end of the refund assumes you get nothing back.")

    if d.quoted_refund_local is not None:
        amount = money(d.quoted_refund_local * fx)
        low = ZERO if uncertain else amount
        note = f"Refund the shop quoted: {local(d.quoted_refund_local, cur)}."
        return low, amount, "user_quoted", LineItem(label=label, low=-amount, high=-low, kind="user", note=note)

    rate = cp.get("vat_rate")
    if rate is None:
        line = LineItem(label=label, low=None, high=None, kind="not_calculated",
                        note=f"{cp.name}'s {tax_word} rate is not verified yet, so the refund is not estimated. Enter the refund the shop quotes to include it.")
        return ZERO, None, "not_calculated", line

    cite(rate)
    tax_local = d.price_local * rate.value / (1 + rate.value)
    tax_usd = money(tax_local * fx)
    fees = cp.fee_share()
    if fees:
        fee_low, fee_high = fees
        cite(fee_low)
        high = money(tax_local * (1 - fee_low.value) * fx)
        low = ZERO if uncertain else money(tax_local * (1 - fee_high.value) * fx)
        fees_text = f"{pct(fee_low.value)}–{pct(fee_high.value)}"
        if fee_low.basis == "assumption":
            note = (
                f"{tax_word} in the price is {local(tax_local, cur)} ({pct(rate.value)}). Assumes the shop or refund operator keeps {fees_text} of it: "
                "operators don't publish their fees, so this is an estimate. Ask the shop what it will refund."
            )
            assumptions.append(
                f"Refund fees in {cp.name} are an assumption ({fees_text} of the {tax_word} kept by the shop or operator). Operators don't publish fees; "
                "if the shop quotes a refund, enter it on the review card."
            )
            kind = "assumption"
        else:
            note = f"{tax_word} in the price is {local(tax_local, cur)} ({pct(rate.value)}); shops and refund operators keep {fees_text} of it."
            kind = "calculated"
        return low, high, "estimated", LineItem(label=label, low=-high, high=-low, kind=kind, note=note, source_url=rate.source)

    note = (f"{tax_word} in the price is {local(tax_local, cur)} ({pct(rate.value)}). Shops and refund operators keep a fee that is not on file, "
            f"so the refund is shown from nothing up to the full {tax_word}. Ask the shop what it will refund.")
    assumptions.append(f"Refund range in {cp.name} runs from no refund to the full {tax_word} with no fees; the real payout is in between.")
    return ZERO, tax_usd, "bounded", LineItem(label=label, low=-tax_usd, high=ZERO, kind="calculated", note=note, source_url=rate.source)


def _flat_ceiling(policy: Policy) -> Decimal | None:
    exemption = policy.get("us_returning_resident_exemption_usd")
    band = policy.get("us_flat_duty_band_usd")
    return exemption.value + band.value if exemption and band else None


def _customs(p, policy, item_value_usd, cite, assumptions, country_name, tax_word):
    """Returns (low_usd, high_usd or None, status, lines, above_band_usd or None) for the duty this item adds."""
    label = "US customs duty on return"
    exemption = policy.get("us_returning_resident_exemption_usd")
    band = policy.get("us_flat_duty_band_usd")
    rate = policy.get("us_flat_duty_rate")
    if not (exemption and band and rate):
        line = LineItem(label=label, low=None, high=None, kind="not_calculated", note="Exemption or duty rate not verified.", source_url=CBP_RETURN_URL)
        return ZERO, None, "not_calculated", [line], None

    for s in (exemption, band, rate):
        cite(s)
    other = p.other_purchases_usd
    total = other + item_value_usd
    added = money(
        flat_rate_duty(total, exemption.value, band.value, rate.value)
        - flat_rate_duty(other, exemption.value, band.value, rate.value)
    )
    ceiling = exemption.value + band.value
    above_band = max(ZERO, total - ceiling) - max(ZERO, other - ceiling)

    assumptions.append(
        f"Customs value is the {country_name} retail price including {tax_word} (19 CFR 148.101 \"fair retail value\"), even if the {tax_word} is refunded."
    )
    assumptions.append(
        f"Duty shown is what this item adds on top of {usd(other)} of other purchases. CBP applies the "
        f"{usd(exemption.value)} exemption to the highest-duty items first, so the real split may differ."
    )

    if total > exemption.value:
        assumptions.append(
            "Duty uses the 3% flat rate from 19 CFR 148.102. A 2026 tariff excluded travelers' personal baggage, but we have not "
            "confirmed how tariffs in force after July 24, 2026 treat it. Check CBP before relying on the duty estimate."
        )

    if above_band > 0:
        above_band = money(above_band)
        flat_note = f"{usd(exemption.value)} exemption, then {pct(rate.value)} on the next {usd(band.value)}."
        flat_line = LineItem(label=label + " (flat-rate part)", low=added, high=added, kind="calculated", note=flat_note, source_url=rate.source)
        above_label = f"US duty on the {usd(above_band)} above {usd(ceiling)}"
        if p.duty_rate_percent is not None:
            extra = money(above_band * p.duty_rate_percent / 100)
            assumptions.append(f"Duty above {usd(ceiling)} uses the rate you entered ({p.duty_rate_percent}%); RefundRoute does not check tariff codes.")
            above_line = LineItem(label=f"{above_label} ({p.duty_rate_percent}%, your rate)", low=extra, high=extra, kind="user",
                                  note="Value above the flat-rate band is dutied at the item's own tariff (HTS) rate. You entered this rate.")
            return added + extra, added + extra, "user_rate", [flat_line, above_line], above_band
        above_line = LineItem(label=above_label, low=None, high=None, kind="not_calculated", source_url=HTS_URL,
                              note="Value above the flat-rate band is dutied at the item's own tariff (HTS) rate, which depends on "
                                   "its material and construction. Not estimated; enter the rate on the review card if you know it.")
        return added, None, "partial", [flat_line, above_line], above_band
    if added == 0:
        note = f"Covered by the {usd(exemption.value)} personal exemption (with your other purchases)."
        return ZERO, ZERO, "none_due", [LineItem(label=label, low=ZERO, high=ZERO, kind="calculated", note=note, source_url=exemption.source)], None
    note = f"{usd(exemption.value)} exemption, then a flat {pct(rate.value)} on the next {usd(band.value)}."
    return added, added, "estimated", [LineItem(label=label, low=added, high=added, kind="calculated", note=note, source_url=rate.source)], None


def _headline_before_duty(name: str, us_total: Decimal, low: Decimal, high: Decimal, above_band: Decimal, ceiling: Decimal) -> str:
    """Headline when everything is known except the duty above the flat-rate band (which only adds to the destination cost)."""
    us = f"{usd(us_total)} in the US"
    cost = f"{name} costs about {span(low, high)} before that duty, vs {us}"
    if low > us_total:
        return f"The US is cheaper by at least {usd(low - us_total)}. {name} costs at least {usd(low)} even before US duty on the {usd(above_band)} above {usd(ceiling)}, vs {us}."
    duty = (f"before US duty on the {usd(above_band)} above {usd(ceiling)} (that duty depends on the item's tariff code and "
            "isn't included)")
    if high < us_total:
        return f"{name} is cheaper by {span(us_total - high, us_total - low)} {duty}. {cost}."
    return f"It could go either way {duty}. {cost}."


def _headline(name: str, tax_word: str, us_total: Decimal, low: Decimal | None, high: Decimal | None, before_refund: Decimal) -> str:
    us = f"{usd(us_total)} in the US"
    if low is None and high is None:
        # Neither bound is known: report the one solid number, the destination cost before any refund.
        return (
            f"Before any {tax_word} refund, {name} costs at least {usd(before_refund)} (price plus the duty we can estimate), vs {us}. "
            "The refund and part of the duty are not calculated, so the final comparison is open."
        )
    if low is not None and high is not None:
        cost = f"{name} costs about {span(low, high)} after refund and customs, vs {us}"
        if high < us_total:
            return f"{name} is cheaper by {span(us_total - high, us_total - low)}. {cost}."
        if low > us_total:
            return f"The US is cheaper by {span(low - us_total, high - us_total)}. {cost}."
        return f"It could go either way. {cost}."
    if high is None:  # only a floor on the destination cost
        if low > us_total:
            return f"The US is cheaper by at least {usd(low - us_total)}. {name} costs at least {usd(low)} after refund and customs, vs {us}."
        return f"{name} could save you up to {usd(us_total - low)}, but its full cost is unknown (at least {usd(low)}, vs {us})."
    # only a ceiling on the destination cost
    if high < us_total:
        return f"{name} is cheaper by at least {usd(us_total - high)}. {name} costs at most {usd(high)} after customs, vs {us}."
    return f"It could go either way. {name} costs up to {usd(high)} before any {tax_word} refund, vs {us}."


def round_down_nice(amount: Decimal) -> Decimal:
    """Round down to two significant figures, for a headline people can take in at a glance:
    906.40 -> 900, 948 -> 940, 1234 -> 1200, 57 -> 57. Never rounds up, so "over $X" stays true."""
    whole = int(amount)
    if whole < 100:
        return Decimal(whole)
    step = 10 ** (len(str(whole)) - 2)
    return Decimal(whole // step * step)


# Below this, a difference isn't worth a trip's worth of paperwork; the verdict calls it even.
EVEN_USD = Decimal("10")


def _verdict(savings_low: Decimal | None, savings_high: Decimal | None, where: str) -> Verdict:
    """The guaranteed part of the saving (or extra cost), rounded down. The exact range stays in the headline."""

    def over(amount: Decimal) -> str:
        nice = round_down_nice(amount)
        return f"over ${nice:,.0f}" if nice < money(amount) else f"${nice:,.0f}"

    if savings_low is not None and savings_low >= EVEN_USD:
        return Verdict(tone="save", text=f"Save {over(savings_low)} {where}")
    if savings_high is not None and savings_high <= -EVEN_USD:
        return Verdict(tone="more", text=f"Costs {over(-savings_high)} more {where}")
    if savings_low is not None and savings_high is not None:
        if savings_low > -EVEN_USD and savings_high < EVEN_USD:
            return Verdict(tone="even", text=f"About the same price {where}")
        return Verdict(tone="even", text=f"Could go either way {where}")
    if savings_high is not None and savings_high >= EVEN_USD:
        return Verdict(tone="unknown", text=f"Could save up to ${round_down_nice(savings_high):,.0f} {where}")
    return Verdict(tone="unknown", text="Not enough information to compare yet")


def _eligibility(p: ComparisonProposal, d: DestinationQuote, cp: CountryPolicy, tax_word: str) -> list[EligibilityCheck]:
    """The destination's refund conditions, one per row. Mirrors the checks in _refund (tested to agree)."""
    available = cp.flag("refund_available")
    if available is not None and available[0] is False:
        return [EligibilityCheck(label=f"{cp.name} has a tourist {tax_word} refund", status="fail",
                                 note=f"{cp.name} has no tourist {tax_word} refund for goods bought in shops.")]

    def yes_no(answer: bool | None) -> str:
        return "unknown" if answer is None else ("pass" if answer else "fail")

    checks = [EligibilityCheck(label="You live outside the destination (US resident)", status="pass", note="RefundRoute covers US residents only.")]
    if available is None:
        checks.append(EligibilityCheck(label=f"{cp.name} has a tourist {tax_word} refund", status="unknown", note="Its refund rules are not verified yet."))
    min_age = cp.get("min_age")
    if min_age:
        checks.append(EligibilityCheck(label=f"You're {min_age.value} or older", status=yes_no(p.age_at_least.get(int(min_age.value)))))
    else:
        checks.append(EligibilityCheck(label="You meet the minimum age", status="unknown", note="The minimum age is not verified yet."))
    max_stay = cp.get("max_stay_months")
    if max_stay:
        label = f"Your stay in {cp.name} is under {max_stay.value} months"
        if p.stay_days is None:
            checks.append(EligibilityCheck(label=label, status="unknown"))
        elif p.stay_days > max_stay.value * DAYS_PER_MONTH_MAX:
            checks.append(EligibilityCheck(label=label, status="fail", note=f"{p.stay_days} days."))
        elif p.stay_days >= max_stay.value * DAYS_PER_MONTH_MIN:
            checks.append(EligibilityCheck(label=label, status="unknown", note=f"{p.stay_days} days is close to the limit."))
        else:
            checks.append(EligibilityCheck(label=label, status="pass", note=f"{p.stay_days} days."))
    else:
        checks.append(EligibilityCheck(label="Your stay is short enough", status="unknown", note="The maximum stay is not verified yet."))
    minimum = cp.min_purchase()
    store_total = d.same_store_total_local or d.price_local
    what = "your total in that shop" if d.same_store_total_local else "this item alone"
    if minimum:
        amount, comparison, scope = minimum
        too_low = store_total <= amount.value if comparison == "over" else store_total < amount.value
        need = "Over" if comparison == "over" else "At least"
        checks.append(EligibilityCheck(label=f"{need} {local(amount.value, cp.currency)} spent ({scope})", status="fail" if too_low else "pass",
                                       note=f"{local(store_total, cp.currency)}: {what}."))
    else:
        checks.append(EligibilityCheck(label="Minimum purchase in one shop", status="unknown", note="The minimum is not verified yet."))
    checks.append(EligibilityCheck(
        label=f"The shop offers tax-free sales",
        status={"yes": "pass", "no": "fail"}.get(d.shop_offers_tax_free, "unknown"),
        note="Assumed. Not every shop takes part, so ask before you buy." if d.shop_offers_tax_free != "no" else "",
    ))
    return checks


def _timeline(refund_status: str, cp: CountryPolicy, policy: Policy) -> list[ChecklistStage]:
    """The to-do list in travel order. The destination steps are dropped when the refund doesn't apply."""
    exemption = policy.get("us_returning_resident_exemption_usd")
    stages = []
    if refund_status not in ("not_eligible", "no_scheme"):
        if cp.code == "fr":
            minimum = cp.min_purchase()
            shop = [
                "Ask the shop before buying whether it offers tax-free (détaxe) sales, show your passport, and get the tax-free sales slip (bordereau) with the PABLO barcode, signed by you and the seller.",
                (f"The same-shop, same-day total must be over {eur(minimum[0].value)}. " if minimum else "There is a minimum same-shop, same-day total. ")
                + "Purchases in different shops can't be combined.",
            ]
            leaving = [
                "Before checking your bags, scan the slip at the PABLO kiosk near the customs desk, and keep the item with you in case customs asks to see it.",
                "Deadline: validate the slip before the end of the third month after the month you bought the item.",
            ]
        else:
            shop = ["Ask before buying whether the shop offers tax-free shopping for tourists and what you need to show (usually your passport) and keep."]
            leaving = ["Follow the shop's instructions for validating the tax-free purchase before you check your bags, and keep the item with you in case customs asks to see it."]
        stages += [ChecklistStage(stage="shop", title="In the shop", items=shop),
                   ChecklistStage(stage="leaving", title=f"Leaving {cp.name}", items=leaving)]
    stages.append(ChecklistStage(stage="arriving_us", title="Arriving in the US", items=[
        "Declare everything you bought (Form 6059B or Mobile Passport Control) and keep receipts together in your carry-on.",
        (f"The {usd(exemption.value)} duty-free exemption" if exemption else "The duty-free exemption")
        + " requires at least 48 hours abroad, items that travel with you, and no exemption used in the past 30 days.",
    ]))
    return stages
