"""Order comparison results by midpoint saving (CLAUDE.md §5, Ranking). Pure; no arithmetic beyond ordering, midpoints and percentages.

A row is rankable only if both ends of its savings range are known. Rankable rows are ordered by
the midpoint of the range (the number the page shows; decided 2026-12-09, Gaby), then the low end,
then country code, so the order is stable. Rows with anything "not calculated" are listed after, never ranked on a guess.

One exception (decided 2026-12-07): the US duty on value above the flat-rate band depends on the item's
tariff code, which Worldwise does not classify. A row whose only unknown is that duty is ranked on its
savings *before* that duty, and flagged (before_duty) so the UI labels it. That duty only adds cost, at the
same rate in every destination, so it can change the order only between near-ties.
"""

from decimal import ROUND_HALF_UP, Decimal

from worldwise.calculator import EVEN_USD, _verdict, midpoint, round_nice
from worldwise.schemas import ComparisonResult, RankedRow, RankingResult, Verdict

TOP_PLACES = 5


def _percent(saving: Decimal | None, base: Decimal) -> Decimal | None:
    if saving is None or not base:
        return None
    return (saving / base * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _reason(r: ComparisonResult) -> str:
    return "; ".join(r.not_included) or "part of the cost is not calculated"


def _sort_key(row: RankedRow):
    return (-row.savings_mid_usd, -row.savings_low_usd, row.country)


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
        savings_mid_usd=midpoint(low, high),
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
        where = f"in {best.country_name}"
        if best.savings_mid_usd <= -EVEN_USD:
            verdict = Verdict(tone="more", text="Cheapest at home in the US",
                              range_text=f"The best place abroad, {best.country_name}, costs about ${round_nice(-best.savings_mid_usd):,.0f} more")
        else:
            verdict = _verdict(best.savings_low_usd, best.savings_high_usd, where=where)
        headline = f"Cheapest of {len(rankable)} places compared: {best.country_name}, vs ${first.us_total_usd:,.2f} in the US."
    else:
        verdict = Verdict(tone="unknown", text="Not enough information to rank")
        headline = "No destination could be fully estimated, so nothing is ranked. See what's missing for each below."
    if any(row.before_duty for row in shown):
        headline += BEFORE_DUTY_NOTE
    return RankingResult(product_name=first.product_name, us_total_usd=first.us_total_usd, headline=headline, verdict=verdict,
                         top_n=top_n, ranked=shown, unranked=rest + unranked)  # rows past the top N keep their rank number
