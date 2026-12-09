# Official sources for Worldwise's destinations

Compiled 2026-12-08 by Claude, for the team to check. It covers only the app's eight destinations: **France, Italy, Spain, Netherlands, Germany, Japan, South Korea, Thailand**. The UK and Switzerland were dropped on 2026-12-08 (no sourced numbers) and replaced by Germany and Thailand; countries outside the app's scope were removed from this file. The full GoodVAT CSV (34 countries) is kept unchanged in this folder as `vat-refund-by-country.csv`.

The CSV (GoodVAT's `vat-refund-by-country.csv`, no longer kept in the repo; it is in git history) is from a commercial refund guide: a useful starting point, but not an official source, so no number from it can be marked `verified` in `policy.json` until a person checks it on the official page below (CLAUDE.md rule 7). Section 5 tracks each destination's status in `policy.json`; section 6 is the to-do list.

Each row says where to open the official number and how far I got:

- ✅ I opened the official page and it states the number.
- 🔎 Official page found, but it blocks automated fetches (CAPTCHA/403) or is a scan I couldn't read, so the number comes from a search snippet. **Open it in your browser.**
- ⚠️ The official source **differs from the CSV**.
- ❓ No official (government) source found; only operators, airports or guides.

Columns that need no source: `tax_share_of_price` is computed (rate / (1 + rate)), and `typical_refund_share_of_price` = tax share × operator share.
`typical_operator_share` / `operator_fee`: refund operators don't publish fees. **Team decision (Christina, 2026-12-08): every destination uses France's 25–40% fee range as a labeled assumption, except Thailand**, which publishes an official refund table (§3).

---

## 1. EU standard VAT rates (France, Italy, Spain, Netherlands, Germany)

[Your Europe: VAT rules and rates](https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm) (European Commission; "last checked 13/07/2026"). ✅ All match the CSV: **FR 20%, IT 22%, ES 21%, NL 21%, DE 19%**.

## 2. EU minimum spend for the tourist refund

| Country | CSV | Official figure | Official source | Status |
|---|---|---|---|---|
| France | €100.01, same store same day | Over €100 incl. VAT, same store, same day | [Douane: PABLO](https://www.douane.gouv.fr/en/fiche/tax-exemption-france-tourists-pablo) (updated 04/06/2026) | ✅ (verified in `policy.json` 2026-12-06). Note: [another douane page](https://www.douane.gouv.fr/demarche/acheter-des-marchandises-en-detaxe) allows the same chain over **up to 3 days** |
| Germany | €50.01 **net** | "The total value of the delivery including VAT must exceed 50 euros." Per invoice / shop / day: not stated. Goods must leave in personal baggage within 3 months. Refund paid by the retailer after customs stamps the export; a refund service may deduct an unstated fee | [Zoll: Tax-free shopping](https://zoll.de/EN/Private-individuals/Travel/Leaving-Germany/Tax-free-shopping/tax-free-shopping.html) (no update date shown; read in full 2026-12-08) | ⚠️ ✅ basis differs (gross, not net) |
| Italy | €70.01 | "Il valore dei beni acquistati, per ogni fattura, sia superiore ai 70 euro (fino al 31/01/2024 il valore era 154,94 euro)": over €70 **per invoice**. Whether VAT is included isn't stated. Goods must leave the EU by the end of the third month after the invoice; OTELLO validates e-invoices; refund paid by the shop or an intermediary, who deducts a fee | [ADM: VAT refund](https://www.adm.gov.it/portale/en/rimborso-iva) (found by Christina, read 2026-12-08) | ✅ |
| Netherlands | €50 | **€50 per shop on the same day** (Schiphol, read by Christina 2026-12-08). The 2025 decree reportedly says at least €50 incl. VAT per invoice | [Schiphol: Tax refund](https://www.schiphol.nl/en/at-schiphol/services/tax-refund/) (airport operator, not government; blocks automated fetches) · [Staatscourant 2025-42286 (PDF)](https://zoek.officielebekendmakingen.nl/stcrt-2025-42286.pdf) (couldn't read) | ✅ by Christina (airport page); the government decree is still unread |
| Spain | €0 | No minimum (removed in 2018) | [AEAT traveller refunds](https://sede.agenciatributaria.gob.es/Sede/viajeros-trabajadores-desplazados-fronterizos/devoluciones-iva-compras-viajeros/informacion-general-sobre-devolucion-iva-viajeros.html) (updated 24/11/2026; no minimum stated) · [BOE 2018 amendment](https://boe.es/boe/dias/2018/07/14/pdfs/BOE-A-2018-9855.pdf) | ✅ |

## 3. Outside the EU (Japan, South Korea, Thailand)

| Country | Number | CSV | Official | Source | Status |
|---|---|---|---|---|---|
| Japan | Consumption tax | 10% | 10% standard (8% reduced for food) | [National Tax Agency](https://www.nta.go.jp/english/taxes/consumption_tax/01.htm) | ✅ |
| Japan | Minimum | ¥5,000 net, same store same day | ¥5,000 or more **excluding tax**, per day at the same store | [Japan Tourism Agency: refund method](https://www.mlit.go.jp/kankocho/tax-free/page01_000001_00028.html) | ✅ **Mechanism changed 1 Nov 2026**: pay the full price, refund after export |
| South Korea | VAT | 10% | "VAT deduction equivalent to 10 percent of the purchase price" | [NTS: Tax News (2015.08)](https://www.nts.go.kr/english/na/ntt/selectNttInfo.do?nttSn=78077&mi=10788) (found by Christina) | ✅ weak: a 2015 Q&A for companies, not a rate page |
| South Korea | Minimum | ₩15,000 | ₩15,000 or more per receipt, incl. VAT | [Korea Tourism Organization (VisitKorea)](https://english.visitkorea.or.kr/svc/contents/infoBscView.do?vcontsId=140736) (updated 19 Oct 2026) | ✅ (government tourism agency, not the tax service) |
| Thailand | VAT | 7% | "Currently, the rate is 7 percent." | [Revenue Department: VAT](https://www.rd.go.th/english/6043.html) (updated 23.11.2020) | ✅ |
| Thailand | Minimum | THB 2,000 gross, same store same day | "Goods must be at least 2,000 baht including VAT and must be purchased from each supplier at the amount of at least 2,000 baht per day." Goods must leave with the traveller within 60 days. For non-Thai nationals leaving from an international airport | [RD: conditions](https://vrtmap.rd.go.th/gps/en/Conditions.aspx) · [how to claim](https://vrtmap.rd.go.th/gps/en/HowToClaimVRT.aspx) (read in full 2026-12-08) | ✅ The 5,000 / 20,000-baht departure total in guides is **not on any official page**; the only total there is 2,000 baht per claim |
| Thailand | Refund | not in CSV | **Official tiered refund table** ("VAT REFUND TABLE (THAILAND)", effective September 2013): a fixed refund per purchase band, e.g. ฿2,000–2,499.99 → ฿80, ฿100,000–103,999.99 → ฿5,980, ฿196,000–199,999.99 → ฿12,000; from ฿200,000 the refund is 6.1% of the purchase value. The fee is built in | [Fee page](https://vrtmap.rd.go.th/gps/en/NewFee.aspx) (PDF scans); table image supplied by Christina, transcribed into `policy.json` → `countries.th.refund_schedule` (79 tiers) | ✅ needs a person to compare the transcribed tiers |

## 4. Summary

- **VAT rates:** confirmed for all eight (South Korea's only by a 2015 tax-service page).
- **Minimum spend:** confirmed for all eight; the Netherlands' by the airport operator's page (the government decree is unread). Germany's CSV basis is wrong (gross, not net).
- **Refund fee:** 25–40% team assumption everywhere except Thailand, which has an official refund table.
- **Rules that matter for the calculator (handled 2026-12-08):**
  - Italy (per invoice), South Korea (per receipt) and Germany (per delivery) apply the minimum per receipt. **Team decision:** Worldwise assumes everything bought in one shop is on one receipt, and the result lists that assumption.
  - Japan measures its minimum **before tax** (`measured: excl_tax`): the calculator compares the price minus the tax in it.
  - Thailand: the refund comes from the official table instead of a fee range.
- **Proposed CSV corrections for our countries:** Germany `minimum_basis` net → **gross**; France note: add "or same chain over up to 3 days (douane démarche page)"; Japan: mechanism is refund after export since 1 Nov 2026.

## 5. Status in `policy.json` (as of 2026-12-08)

Germany and Thailand replaced the UK and Switzerland because their numbers have official sources and PricesAPI returns local listings for both (one "Longchamp Le Pliage" search each on 2026-12-08: Germany 8 EUR offers; Thailand 8 THB offers incl. longchamp.co.th).

| Code | Country | `policy.json` status (2026-12-08) | Still open |
|---|---|---|---|
| fr | France | ✅ verified 2026-12-06 (Christina) | – |
| it | Italy | ✅ verified 2026-12-08 (Christina): VAT 22% ([Agenzia delle Entrate](https://www.agenziaentrate.gov.it/portale/web/english/nse/services/vat-mini-one-stop-shop/faq/vat-rates)); refund after export; over €70 per invoice ([ADM](https://www.adm.gov.it/portale/en/rimborso-iva)) | – |
| es | Spain | ✅ verified 2026-12-08 (Christina): VAT 21% ([AEAT 2026 rates PDF](https://sede.agenciatributaria.gob.es/static_files/Sede/Tema/IVA/IVA_reperc/Tipos_IVA_2026.pdf)); refund after export; no minimum | – |
| nl | Netherlands | ✅ verified 2026-12-08 (Christina): VAT 21% ([government.nl](https://www.government.nl/themes/taxes-benefits-and-allowances/vat/vat-rates-and-exemptions)); at least €50 same shop same day (Schiphol) | optional: the government decree |
| de | Germany | ✅ verified 2026-12-08 (Christina): VAT 19% ([German Missions in the US](https://www.germany.info/us-en/service/09-taxes/vat-refund-906296)); over €50 incl. VAT per delivery (Zoll) | – |
| jp | Japan | ✅ verified 2026-12-08 (Christina): VAT 10%; at least ¥5,000 **before tax** same shop same day | – |
| kr | South Korea | ✅ verified 2026-12-08 (Christina): VAT 10%; at least ₩15,000 per receipt. Refund mechanism left empty (not used in the calculation) | – |
| th | Thailand | filled, **not verified**: official refund table (79 tiers, applied per receipt; doesn't need the 7% rate); at least ฿2,000 same shop same day; new: at least **฿5,000 per claim** (from Christina; no official link yet, and the RD Reasons page says 2,000 baht) | Christina confirms the table, the ฿2,000 and refund-exists entries, and gives a link for ฿5,000 |

The fee ranges are already approved (team assumption, `verified: true`). Thailand's entries are still `verified: false`, so it shows "not calculated" until they're confirmed.

Minimum age and maximum stay are empty for every new destination (no official page found states them); since 2026-12-08 they aren't checked for any country (the result tells the traveler to check them). Germany and Thailand instead set an export deadline (3 months, 60 days), which the calculator doesn't model. The THB fallback exchange rate (`fx_usd_per_thb`, 0.029533 on 2026-12-08) is also unverified.

## 6. Still needs verification (checklist)

**Still to verify (Thailand only):**
- [ ] The 79-tier refund table (`refund_schedule`) against the table image; refund exists; refund after export; at least ฿2,000 per shop per day.
- [ ] The ฿5,000 minimum per claim (`min_claim_total_local`): an official link. The Revenue Department's [Reasons page](https://vrtmap.rd.go.th/gps/en/Reasons.aspx) says claims under **2,000** baht are rejected.
- [ ] Optional: the fallback exchange rates (`fx_usd_per_jpy`, `_krw`, `_thb`). Used only if the live rate service is down.

**Optional, for stronger sources:**
- [ ] Netherlands: the government decree (Staatscourant 2025-42286 PDF); it may say "per invoice" rather than Schiphol's "per shop, same day" (the calculator treats them the same, given the one-receipt assumption).
- [ ] South Korea: a current NTS page stating the 10% VAT rate; the refund mechanism (immediate refund in store vs at departure).


**Decided (2026-12-08, Christina):**
- [x] Operator fee: 25–40% (France's range) for every destination except Thailand, which uses its official refund table.
- [x] Per-receipt minimums: assume everything from one shop is on one receipt; listed in each result's assumptions.
- [x] Japan's before-tax minimum: the calculator converts (`measured: excl_tax`).
- [x] Minimum age and maximum stay: not checked for any country; each result tells the traveler to check them.
- [x] Italy, Spain, Netherlands, Germany, Japan, South Korea: verified by Christina (2026-12-08).
- [x] Thailand: the official refund table replaces a fee estimate and is applied per receipt; a claim under ฿5,000 total (all shops) gets nothing, so a single shop under that shows the refund's low end as 0.
