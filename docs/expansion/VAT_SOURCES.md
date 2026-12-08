# Official sources for `vat-refund-by-country.csv`

Compiled 2026-12-08 by Claude, for the team to check. The CSV (in this folder) is from GoodVAT, a commercial refund guide: a useful starting point, but not an official source, so no number from it can be marked `verified` in `policy.json` until a person checks it on the official page below (CLAUDE.md rule 7). Sections 5 and 6 are the to-do lists.

Each row says where to open the official number and how far I got:

- ✅ I opened the official page and it states the number.
- 🔎 Official page found, but it blocks automated fetches (CAPTCHA/403), so the number comes from a search snippet of that page. **Open it in your browser.**
- ⚠️ The official source **differs from the CSV**.
- ❓ No official (government) source found; only operators, airports or guides.

Columns that need no source: `tax_share_of_price` is computed (rate / (1 + rate)), and `typical_refund_share_of_price` = tax share × operator share.
`typical_operator_share` / `operator_fee`: refund operators don't publish fees, so there is **no official source** anywhere except the UAE (government-set, below) and Australia (government scheme, no operator). For the others, treat it as a team assumption, as with France's 25–40% (CLAUDE.md rule 7).

---

## 1. EU standard VAT rates: one page for all 27

[Your Europe: VAT rules and rates](https://europa.eu/youreurope/business/taxation/vat/vat-rules-rates/index_en.htm) (European Commission; "last checked 13/07/2026"). ✅ **All 27 CSV rates match this table**: AT 20, BE 21, BG 20, HR 25, CY 19, CZ 21, DK 25, EE 24, FI 25.5, FR 20, DE 19, EL 24, HU 27, IE 23, IT 22, LV 21, LT 21, LU 17, MT 18, NL 21, PL 23, PT 23, RO 21, SK 23, SI 22, ES 21, SE 25.

## 2. EU minimum spend for the tourist refund (set by each country)

| Country | CSV | Official figure | Official source | Status |
|---|---|---|---|---|
| Austria | €75.01 gross, per receipt | Invoice total over €75 (per search snippet of the BMF page) | [BMF](https://www.bmf.gv.at/zoll/reise/umsatzsteuerrueckerstattung/umsatzsteuerrueckerstattung.html) (returned 404 to my fetch; may have moved, so search bmf.gv.at for "Umsatzsteuerrückerstattung") | 🔎 |
| Belgium | €50 | **Over €125 incl. VAT per invoice** | [FPS Finance](https://finance.belgium.be/en/customs_excises/private-individuals/travelling/vat-refund-export-goods) (CAPTCHA to bots) | ⚠️ 🔎 CSV seems to use a business-refund threshold |
| Bulgaria | €125 | Not found | No official NRA page found; guides say anything from BGN 50 to BGN 250 | ❓ |
| Croatia | €100 | Over €100.00 incl. VAT | [Porezna uprava](https://porezna-uprava.gov.hr/hr/porez-na-doda-nu-vrijednost/4579) (updated 15 May 2026) | ✅ |
| Cyprus | €50 | Not confirmed; a 2023 news report says the ministry **raised** the minimum | [Customs: Retail export scheme](https://www.mof.gov.cy/mof/customs/customs.nsf/All/19A8FF7C7EB2750FC22572C8003770EE) (timed out for me) | ❓ |
| Czechia | CZK 2,001 | 2,000 CZK ("minimum value of purchases") | [Czech consulate, New York (Foreign Ministry)](https://mzv.gov.cz/consulate.newyork/en/visa_and_consular_information/travelling_to_the_czech_republic/tax_free_shopping_in_the_czech_republic.html) (updated 06.02.2025) | ✅ (Customs' own page not found) |
| Denmark | DKK 300 | More than DKK 300 | [Danish Customs Agency](https://toldst.dk/en-us/individuals/vat-refunds) | ✅ |
| Estonia | €38 | Over €38 incl. VAT, per receipt | [EMTA](https://emta.ee/en/private-client/consignments-travel-moving/travel/tax-free) (updated 05.01.2024) | ✅ |
| Finland | €40 | At least €40 incl. VAT (several items can count) | [Vero guidance](https://vero.fi/en/detailed-guidance/guidance/48464/tax-free-sales-to-travellers-in--finland/) | 🔎 |
| France | €100.01, same store same day | Over €100 incl. VAT, same store, same day | [Douane: PABLO](https://www.douane.gouv.fr/en/fiche/tax-exemption-france-tourists-pablo) (updated 04/06/2026) | ✅ Note: [another douane page](https://www.douane.gouv.fr/demarche/acheter-des-marchandises-en-detaxe) allows the same chain over **up to 3 days** |
| Germany | €50.01 **net** | Total value **incl. VAT** over €50 | [Zoll: Tax-free shopping](https://zoll.de/EN/Private-individuals/Travel/Leaving-Germany/Tax-free-shopping/tax-free-shopping.html) | ⚠️ basis differs (gross, not net) |
| Greece | €50 | Over €50 incl. VAT | [AADE traveller FAQ, July 2026 (PDF)](https://www.aade.gr/sites/default/files/2026-07/FAQs_plirofories_ateleies_taxidioton.pdf) (403 to bots) | 🔎 |
| Hungary | HUF 74,000 | **Over €175 (68,000 HUF in 2026)** | [NAV: VAT refunds for foreign travellers](https://nav.gov.hu/en/intormation_on_customs_matters/travel-guides---faq/english/vat-refunds-for-foreign-travellers) | ⚠️ ✅ |
| Ireland | €30, set by operator | **Export voucher not less than €75** | [Revenue: Retail Export Scheme](https://www.revenue.ie/en/vat/retail-export-scheme/on-what-purchases-can-you-reclaim-VAT.aspx) (published 03 Feb 2026) | ⚠️ ✅ |
| Italy | €70.01 | €70 incl. VAT per invoice since 1 Feb 2024 (Law 213/2023, art. 1(77); was €154.94) | ADM (customs) page not found; only tax-press articles | ❓ check the law on normattiva.it or adm.gov.it. Note the new single validation model from July 2026 |
| Latvia | €40 | Not stated on the official page | [VID: tax-free receipts](https://www.vid.gov.lv/en/recovery-value-added-tax-tax-free-receipts) (no minimum given); guides say €25 or €44 | ❓ |
| Lithuania | €55 | Possibly **lowered to €40** (Finance Ministry news; a 2023 government document says "not less than €40") | [Finance Ministry news](https://finmin.lrv.lt/lt/naujienos/pvm-grazinimas-uzsienio-keleiviams-mazinama-minimali-bendru-prekiu-verte) | ❓ likely differs |
| Luxembourg | €74 | €74 per invoice | Only the [airport operator](https://www.lux-airport.lu/check-in-and-travel/customs-and-vat-refunds-at-lux/), not a government page | ❓ |
| Malta | €100 | **Reduced to €50 per receipt (2019 amendment)** | [Malta Institute of Taxation notice](https://maintax.org/vat/amendment-to-the-vat-refund-to-travellers-regulations/) (professional body). Official text: S.L. 406.13 on legislation.mt | ⚠️ ❓ |
| Netherlands | €50 | At least €50 incl. VAT per invoice (2025 decree; refunds digital from 2026) | [Staatscourant 2025-42286 (PDF)](https://zoek.officielebekendmakingen.nl/stcrt-2025-42286.pdf) (I couldn't read the PDF text) | 🔎 |
| Poland | PLN 200 | At least PLN 200 from one seller | [Border Guard TAX FREE](https://granica.gov.pl/TaxFree/p_kroki.php?v=en) (redirected) · [podatki.gov.pl](https://podatki.gov.pl/pozostale/tax-free-vat-refund-vap-oss-i-ioss/zwrot-vat-dla-podroznych) | 🔎 |
| Portugal | €50 **gross** | Over €50 **excluding VAT** | [Portal das Finanças: e-Taxfree](https://info.portaldasfinancas.gov.pt/en/tax-information/travellers-and-customs/e-taxfree-vat-refund-for-tourists/) | ⚠️ ✅ basis differs (net, not gross) |
| Romania | RON 250 | Not found | No official page found (legal basis: Fiscal Code art. 319, OMFP 101/2016) | ❓ |
| Slovakia | €100 | Not found; operators say €100, one guide says €175 | No Finančná správa page found | ❓ |
| Slovenia | €50 | Over €50 incl. VAT, single invoice | [FURS](https://fu.gov.si/en/zivljenjski_dogodki_prebivalci/vat_refund_in_respect_of_passenger_transport) | ✅ |
| Spain | €0 | No minimum (removed in 2018) | [AEAT traveller refunds](https://sede.agenciatributaria.gob.es/Sede/viajeros-trabajadores-desplazados-fronterizos/devoluciones-iva-compras-viajeros/informacion-general-sobre-devolucion-iva-viajeros.html) (updated 24/11/2026; no minimum stated) · [BOE 2018 amendment](https://boe.es/boe/dias/2018/07/14/pdfs/BOE-A-2018-9855.pdf) | ✅ |
| Sweden | SEK 200 | At least SEK 200 incl. VAT | [Tullverket](https://www.tullverket.se/en/startpage/private/travelling/bringinggoodswhentravelling/taxfreeshoppinginsweden.4.4776b304199f1ed58cc40727.html) (updated 2026-06-15) | ✅ |

## 3. Outside the EU

| Country | Number | CSV | Official | Source | Status |
|---|---|---|---|---|---|
| Japan | Consumption tax | 10% | 10% standard (8% reduced for food) | [National Tax Agency](https://www.nta.go.jp/english/taxes/consumption_tax/01.htm) | ✅ |
| Japan | Minimum | ¥5,000 net, same store same day | ¥5,000 or more **excluding tax**, per day at the same store | [Japan Tourism Agency: refund method](https://www.mlit.go.jp/kankocho/tax-free/page01_000001_00028.html) | ✅ **Mechanism changed 1 Nov 2026**: pay the full price, refund after export |
| UAE | VAT | 5% | 5% | [u.ae](https://u.ae/en/information-and-services/finance-and-investment/taxation/vat/tax-refund-for-tourists) | ✅ |
| UAE | Minimum | AED 250 net | AED 250 **excl. VAT** per transaction | [Federal Tax Authority](https://tax.gov.ae/en/services/tourist.vat.refunds.aspx) (updated 25 Aug 2026) | ✅ |
| UAE | Fee | 0.87 share, AED 3.60 | 13% of the VAT + AED 3.60 per transaction | same FTA page | ✅ (u.ae still shows an older 85% / AED 4.80) |
| Thailand | VAT | 7% | 7% | [Revenue Department: VAT](https://www.rd.go.th/english/6043.html) | ✅ |
| Thailand | Minimum | THB 2,000 gross, same store same day | At least 2,000 baht incl. VAT, per supplier per day | [RD: VAT Refund for Tourists](https://vrtmap.rd.go.th/gps/en/Conditions.aspx) | ✅ Also a departure total (5,000 vs 20,000 baht, sources disagree) and a [fee page](https://vrtmap.rd.go.th/gps/en/NewFee.aspx) I didn't open |
| Singapore | GST | 9% | 9% since 1 Jan 2024 | [IRAS: GST rate change](https://www.iras.gov.sg/taxes/goods-services-tax-(gst)/gst-rate-change/gst-rate-change-for-consumers1) | 🔎 |
| Singapore | Minimum | SGD 100 gross, same retailer same day | At least SGD 100 incl. GST; up to 3 same-day receipts from the same retailer | [IRAS: Tourist Refund Scheme](https://www.iras.gov.sg/taxes/goods-services-tax-(gst)/consumers/tourist-refund-scheme) (updated 10 Nov 2026) | ✅ A handling fee applies; amount not stated |
| South Korea | VAT | 10% | Not found on a current official page | NTS pages found were from 2015 | ❓ |
| South Korea | Minimum | ₩15,000 | ₩15,000 or more per receipt, incl. VAT | [Korea Tourism Organization (VisitKorea)](https://english.visitkorea.or.kr/svc/contents/infoBscView.do?vcontsId=140736) (updated 19 Oct 2026) | ✅ (government tourism agency, not the tax service) |
| Turkey | VAT | 20% | Not confirmed: GİB pages found show the older 18% | – | ❓ |
| Turkey | Minimum | TRY 1,000 net, per shop | 1,000 TL since 1 Feb 2024 (VAT communiqué No. 49, Official Gazette 18.01.2024, no. 32433) | Only a [professional chamber's copy](https://www.ismmmo.org.tr/dosya/4616/Mevzuat-Dosya/18012024-KDV-49-SERI-NOLU-GENEL-TEBLIGI.pdf); check resmigazete.gov.tr or gib.gov.tr | ❓ |
| Australia | GST | 10% | 10% | [ATO: GST overview](https://www.ato.gov.au/about-ato/research-and-statistics/in-detail/tax-gap/a-h-tax-gaps/goods-and-services-tax-gap/overview) | 🔎 |
| Australia | Minimum | AUD 300 gross, one business | AUD 300 incl. GST from one business (same ABN; invoices can be combined) | [ATO: Tourist Refund Scheme](https://www.ato.gov.au/businesses-and-organisations/gst-excise-and-indirect-taxes/gst/in-detail/rules-for-specific-transactions/international-transactions/gst-free-sales-to-travellers-departing-australia/tourist-refund-scheme) (403 to bots) | 🔎 Government-run, so no operator fee (CSV share 1.0); confirm on the [ABF site](https://www.abf.gov.au/entering-and-leaving-australia/tourist-refund-scheme) |

## 4. Summary

- **VAT rates:** all 27 EU rates confirmed on one Commission page. Outside the EU: confirmed for Japan, UAE, Thailand and Singapore (🔎), and Australia (🔎); not found for Korea or Turkey.
- **Minimum spend: 7 differ from the CSV.** Belgium (€125, not €50), Hungary (€175, not HUF 74,000), Ireland (€75, not €30), Malta (probably €50, not €100), Lithuania (possibly €40, not €55), Germany (gross, not net), Portugal (net, not gross).
- **No official source found for 8:** Bulgaria, Cyprus, Italy (law cited, page not found), Latvia, Luxembourg, Romania, Slovakia, and Turkey's minimum.
- **Operator fees:** official only for the UAE (matches the CSV) and Australia (no fee). Everywhere else it's an estimate.
- **Rules that matter for the calculator:** most countries count **per receipt or invoice**, not France's per shop per day; Japan, the UAE, Portugal and Turkey measure the minimum **before tax**; Japan switched to a refund-after-export method on 1 Nov 2026.

## 5. Proposed changes to the CSV

Apply these after a person confirms each one on the linked official page (section 2 or 3).

| Country | Column | CSV now | Change to | Why |
|---|---|---|---|---|
| Belgium | `minimum_spend` | 50 | **125** (VAT incl., per invoice) | FPS Finance; €50 is a business-refund threshold |
| Hungary | `minimum_spend` | 74000 (HUF) | **68000 HUF in 2026** (the rule is €175) | NAV states "175 euros (i.e. 68,000 forints in 2026)"; the forint figure is set yearly |
| Ireland | `minimum_spend`, `minimum_note` | 30, "set by the refund operator" | **75**, "per export voucher" | Revenue (published 3 Feb 2026) |
| Malta | `minimum_spend` | 100 | **50** (per receipt) | 2019 amendment, if confirmed in S.L. 406.13 |
| Lithuania | `minimum_spend` | 55 | **40?** | Finance Ministry says it was lowered; confirm the current rule first |
| Germany | `minimum_basis`, `minimum_note` | net, "before VAT" | **gross**, "incl. VAT" | Zoll: "total value of the delivery including VAT must exceed 50 euros" |
| Portugal | `minimum_basis`, `minimum_note` | gross | **net**, "excluding VAT" | Portal das Finanças: "must exceed €50 (excluding VAT)" |
| Croatia, Czechia, Denmark | `minimum_spend` | 100 / 2001 / 300 | no change, but note it's "more than" the amount | Official wording is "over" / "more than" |
| France | `minimum_note` | same store, same day | add: "or same chain over up to 3 days (douane démarche page)" | Two douane pages differ; PABLO page says same day |
| UAE | `operator_fee`, `typical_operator_share` | 3.6, 0.87 | no change (matches FTA) | Ignore the older 85% / AED 4.80 on u.ae |
| Japan | new column or note | – | mechanism: refund after export since 1 Nov 2026 | Japan Tourism Agency |

## 6. Still needs verification (checklist)

**Open in a browser and confirm (page blocks automated fetches; figure from a search snippet):**
- [ ] Austria: BMF page (moved? 404 for us). Expect "invoice total over €75".
- [ ] Belgium: FPS Finance. Expect €125 incl. VAT per invoice.
- [ ] Finland: Vero guidance. Expect at least €40 incl. VAT.
- [ ] Greece: AADE FAQ PDF (July 2026). Expect over €50 incl. VAT.
- [ ] Netherlands: Staatscourant 2025-42286 PDF. Expect at least €50 incl. VAT per invoice.
- [ ] Poland: Border Guard / podatki.gov.pl. Expect at least PLN 200 from one seller.
- [ ] Singapore: IRAS GST rate page. Expect 9%.
- [ ] Australia: ATO / ABF TRS pages. Expect AUD 300 incl. GST from one business; no operator fee.

**Find an official source (none found yet):**
- [ ] Bulgaria minimum (NRA or Ordinance N-10).
- [ ] Cyprus minimum (Customs retail export page timed out; reportedly raised in 2023).
- [ ] Italy minimum: Law 213/2023 art. 1(77) on normattiva.it, or an ADM page (expect €70 incl. VAT per invoice).
- [ ] Latvia minimum (VID page states none; check Cabinet regulations on likumi.lv).
- [ ] Lithuania minimum: €55 or €40? (VMI or finmin.lrv.lt).
- [ ] Luxembourg minimum (only the airport says €74).
- [ ] Malta minimum: S.L. 406.13 on legislation.mt (expect €50).
- [ ] Romania minimum: Fiscal Code art. 319 / OMFP 101/2016.
- [ ] Slovakia minimum: Act 222/2004 on slov-lex.sk (€100 or €175?).
- [ ] South Korea VAT rate (NTS; expect 10%).
- [ ] Turkey VAT rate (GİB; expect 20% since July 2023) and minimum (communiqué No. 49 in the Official Gazette, expect 1,000 TL).
- [ ] Thailand: the departure total (5,000 vs 20,000 baht) and the processing-fee page.

**Not in the CSV at all (needed for the branch's destinations):**
- [ ] United Kingdom: confirm on GOV.UK that the tourist VAT refund is still withdrawn for Great Britain; VAT rate.
- [ ] Switzerland: VAT rate and export minimum (BAZG / ESTV).
- [ ] Every country: minimum age, maximum stay, and refund mechanism. The CSV has none of these.

**Team decisions (not lookups):**
- [ ] Operator fee per country: accept the CSV's 30% (0.7 share) as a labeled assumption, like France's 25–40%, or leave it unverified (refund then shows the 0 to full-VAT range).
- [ ] Whether the calculator models "per receipt" minimums (most countries) differently from France's "per shop, per day".
