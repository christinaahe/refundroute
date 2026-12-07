"""Order comparison results by guaranteed saving (CLAUDE.md §5, Ranking). Pure; no arithmetic beyond ordering and percentages.

A row is rankable only if both ends of its savings range are known. Rankable rows are ordered by
the low end (the saving you can count on), then the high end, then country code, so the order is
stable. Rows with anything "not calculated" are listed after, never ranked on a guess.

One exception (decided 2026-12-07): the US duty on value above the flat-rate band depends on the item's
tariff code, which RefundRoute does not classify. A row whose only unknown is that duty is ranked on its
savings *before* that duty, and flagged (before_duty) so the UI labels it. That duty only adds cost, at the
same rate in every destination, so it can change the order only between near-ties.
"""

from decimal import ROUND_HALF_UP, Decimal

from refundroute.schemas import ComparisonResult, RankedRow, RankingResult, SuggestionResult, SuggestionRow

TOP_PLACES = 5
TOP_SUGGESTIONS = 3


def _percent(saving: Decimal | None, base: Decimal) -> Decimal | None:
    if saving is None or not base:
        return None
    return (saving / base * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _reason(r: ComparisonResult) -> str:
    return "; ".join(r.not_included) or "part of the cost is not calculated"


def _sort_key(row: RankedRow):
    return (-row.savings_low_usd, -row.savings_high_usd, row.country)


def to_row(r: ComparisonResult) -> RankedRow:
    low, high, before = r.savings_low_usd, r.savings_high_usd, False
    if (low is None or high is None) and r.customs_status == "partial":
        low, high, before = r.savings_before_duty_low_usd, r.savings_before_duty_high_usd, True
    rankable = low is not None and high is not None
    return RankedRow(
        rank=None,
        country=r.country,
        country_name=r.country_name,
        savings_low_usd=low,
        savings_high_usd=high,
        percent_low=_percent(low, r.us_total_usd),
        percent_high=_percent(high, r.us_total_usd),
        reason="" if rankable else _reason(r),
        before_duty=before and rankable,
        above_band_usd=r.above_band_usd,
        result=r,
    )


BEFORE_DUTY_NOTE = (" Rows marked \u201cbefore duty\u201d leave out US duty on value above the flat-rate band, which depends "
                    "on the item's tariff code.")


def skipped_row(country: str, country_name: str, reason: str) -> RankedRow:
    return RankedRow(rank=None, country=country, country_name=country_name, savings_low_usd=None, savings_high_usd=None,
                     percent_low=None, percent_high=None, reason=reason, result=None)


def rank_places(results: list[ComparisonResult], top_n: int = TOP_PLACES, skipped: list[RankedRow] | None = None) -> RankingResult:
    rows = [to_row(r) for r in results] + list(skipped or [])
    rankable = sorted((row for row in rows if not row.reason), key=_sort_key)
    unranked = sorted((row for row in rows if row.reason), key=lambda row: row.country)
    for i, row in enumerate(rankable, 1):
        row.rank = i
    shown, rest = rankable[:top_n], rankable[top_n:]
    first = results[0]  # callers pass at least one calculated result
    if shown:
        best = shown[0]
        if best.savings_low_usd > 0:
            headline = f"Cheapest: {best.country_name}, saving at least ${best.savings_low_usd:,.2f} vs the US (${first.us_total_usd:,.2f})."
        elif best.savings_high_usd > 0:
            headline = f"No destination is surely cheaper; {best.country_name} could save up to ${best.savings_high_usd:,.2f} vs the US (${first.us_total_usd:,.2f})."
        else:
            headline = f"The US (${first.us_total_usd:,.2f}) is cheaper than every destination we could fully estimate."
    else:
        headline = "No destination could be fully estimated, so nothing is ranked. See what's missing for each below."
    if any(row.before_duty for row in shown):
        headline += BEFORE_DUTY_NOTE
    return RankingResult(product_name=first.product_name, us_total_usd=first.us_total_usd, headline=headline,
                         top_n=top_n, ranked=shown, unranked=rest + unranked)  # rows past the top N keep their rank number


def rank_items(per_item: list[tuple[str, str, list[ComparisonResult]]], category: str, top_n: int = TOP_SUGGESTIONS) -> SuggestionResult:
    """per_item: (product_id, product_name, results across destinations). Each item is ranked by its best destination."""
    ranked, unranked = [], []
    for product_id, name, results in per_item:
        rows = sorted((r for r in (to_row(x) for x in results) if not r.reason), key=_sort_key)
        if rows:
            ranked.append(SuggestionRow(rank=None, product_id=product_id, product_name=name, best=rows[0]))
        else:
            why = "; ".join(sorted({to_row(x).reason for x in results})) or "no destination price on file"
            unranked.append(SuggestionRow(rank=None, product_id=product_id, product_name=name, best=None, reason=why))
    ranked.sort(key=lambda s: _sort_key(s.best))
    for i, s in enumerate(ranked, 1):
        s.rank = i
    shown = ranked[:top_n]
    label = category.replace("_", " ")
    if shown:
        b = shown[0]
        headline = (f"Biggest saving in {label}: {b.product_name} in {b.best.country_name}, at least "
                    f"${b.best.savings_low_usd:,.2f} ({b.best.percent_low}%) cheaper than in the US.")
        if b.best.before_duty:
            headline = headline.replace(" cheaper than in the US.", " cheaper than in the US, before US duty above the flat-rate band.")
        if any(s.best.before_duty for s in shown):
            headline += BEFORE_DUTY_NOTE
        if len(shown) < top_n:
            headline += f" Only {len(shown)} item{'s' if len(shown) != 1 else ''} in this category could be fully estimated."
    else:
        headline = f"No {label} item could be fully estimated yet. See what's missing below."
    return SuggestionResult(category=category, headline=headline, top_n=top_n, ranked=shown, unranked=ranked[top_n:] + unranked)
