# RefundRoute

**Should you buy it in Paris or at home?** For clothes, shoes, bags and accessories from international brands (Zara and Nike to Louis Vuitton and Hermès), RefundRoute compares what an item really costs a US resident in France vs the US: the listed price, the French VAT refund (détaxe) and its fees, and US customs duty on the way home. It uses official rules, cites them, and never guesses a number.

You describe the purchase in a sentence. The agent finds the product, gets prices (yours, a verified catalog, or a live search of both countries' shops), asks when the variant, price, or US location is unclear, and proposes a comparison. **You review and approve it before anything is calculated.** A deterministic calculator then shows a cost range with each line marked as sourced, calculated, yours, or not calculated, plus a checklist for the shop, the airport, and US customs.

**Live app:** https://refundroute-727379569786.us-central1.run.app

Scope: US residents buying in France and returning to the US. This is a planning aid, not tax, customs, or legal advice.

## Grader tasks

| # | Do this | You should see |
|---|---|---|
| 1 | Type: *I live in NYC and I'm going to Paris. Is the Louis Vuitton Neverfull MM M46975 cheaper there?* On the review card answer **Yes** to both questions, set the shop question to **Yes**, and click **Approve and calculate**. | A review card with the product and both prices tagged **catalog** ($2,240 US, €1,550 France) and NYC sales tax. After approval: a green banner reading **Save over $900 in Paris** (or $890: the figure moves with the day's exchange rate), then a chart of the costs and the exact range, **France is cheaper by about $906–$948** ($2,438.80 in NYC with 8.875% tax vs about $1,491–$1,533 in Paris after the VAT refund and $26.22 of customs, at 1 EUR = 1.0801 USD; exact figures move with the daily exchange rate). The refund line is tagged **assumption** (operator fees), and sources and a checklist are listed. |
| 2 | Click **New conversation**, then type: *How much is the Louis Vuitton Neverfull in Paris vs New York City?* Then answer **MM**. | The agent lists the MM and GM sizes and asks which one; no review card appears until you answer. After you answer MM, the review card from task 1 appears. |
| 3 | Type: *Can I get the VAT back if I buy two things in different shops for €60 each?* | **No**, with the reason: the same-shop, same-day total must be over €100 and different shops can't be combined. The French Customs (PABLO) page is cited under the answer. |

## Course concepts

| Concept | Group | File(s) |
|---|---|---|
| Filesystem RAG | RAG | `refundroute/rules.py`, `refundroute/tools.py`, `data/rules/` |
| Structured output | Tools & Harnesses | `refundroute/schemas.py`, `refundroute/agent.py`, `refundroute/tools.py` |
| Human-in-the-loop approval | Tools & Harnesses | `refundroute/approval.py`, `index.html` |
| Evaluation suite (deterministic checks + model-as-judge) | Evaluation | `evals/cases.json`, `evals/run_evals.py`, `evals/results/sample-run.json` |

- **Filesystem RAG:** the agent lists, keyword-searches, and reads one markdown file per official source. It answers only from files it has read, and the UI shows those files as sources.
- **Structured output:** a comparison is a `propose_comparison` tool call validated against `ComparisonProposal`. Invalid proposals go back to the model with the errors (and after two, the model must stop and ask). Extra checks stop the model from inventing catalog prices, typing a price the user never gave, using a searched listing for a different model, dropping sales tax on its own, proposing after a failed tax lookup, or proposing for a destination other than France.
- **Human-in-the-loop:** a valid proposal pauses the agent. The review card shows where each field came from (catalog, you, found online, inferred) and lets you edit it; a searched price shows its seller, title and a link to the listing, and you must tick "I opened the listing links and they are the same item" before anything is calculated. Questions only you can answer are required, and the server re-validates before calculating.
- **Evaluation:** 19 cases covering complete requests, ambiguous variants, missing inputs, unsupported scope, rule questions, a planted prompt injection, and live price search (replayed from recorded API responses, so evals never spend credits). Latest: 55/57 case-runs passed over 3 runs (96%), judge 100%, about 9.8k prompt tokens and 3 s per case (`evals/results/sample-run.json`). Deterministic checks score each trace (turn type, tool calls, proposal fields, files read, required and forbidden phrases). A model-as-judge compares rule answers to a golden reference and the cited text. The report also gives tokens, latency, and how many proposals the guards rejected.

## How numbers are sourced

Every policy number is in `data/policy.json` with its source URL, checked date, and a `verified` flag. Unverified numbers are never used; the result says "not calculated" instead. `MANUAL_CHECKS.md` lists what still needs checking by hand.

| Number | Source | Checked |
|---|---|---|
| EUR→USD | Latest ECB reference rate via [Frankfurter](https://frankfurter.dev), cached 1 hour; falls back to the stored ECB rate (1.0801, 2026-12-04) if unavailable | live |
| VAT refund: over €100 same shop, same day; 16+; stay under 6 months | [French Customs, PABLO](https://www.douane.gouv.fr/en/fiche/tax-exemption-france-tourists-pablo) | 2026-12-06 |
| $800 exemption (accompanying articles) | [19 CFR 148.33](https://www.govinfo.gov/content/pkg/CFR-2025-title19-vol2/xml/CFR-2025-title19-vol2-sec148-33.xml) | 2026-12-06 |
| 3% flat rate on the next $1,000 | [19 CFR 148.101](https://www.govinfo.gov/content/pkg/CFR-2025-title19-vol2/xml/CFR-2025-title19-vol2-sec148-101.xml), [148.102](https://www.govinfo.gov/content/pkg/CFR-2025-title19-vol2/xml/CFR-2025-title19-vol2-sec148-102.xml) | 2026-12-06 |
| NYC sales tax 8.875% | [NY Publication 718](https://www.tax.ny.gov/pdf/publications/sales/pub718.pdf) | 2026-12-06 |
| French standard VAT rate 20% | [French Ministry of the Economy](https://www.economie.gouv.fr/particuliers/impots-et-fiscalite/gerer-mes-autres-impots-et-taxes/tva-quels-sont-les-taux-de-votre-quotidien) | 2026-12-06 |
| Refund operator fees 25–40% of the VAT | **Team assumption**: operators don't publish fees; informed by [GoodVAT's 30% estimate](https://goodvat.com/guides/eu-vat/vat-refund-france/) and traveler reports. Labeled as an assumption in every result; the user can enter the shop's quote instead. | 2026-12-06 |

The exchange rate is the ECB's mid-market reference rate. What you actually pay depends on your card's conversion rate and any foreign transaction fee, which RefundRoute doesn't include; each result says so.

**Product prices**, in order of preference:
1. **Yours**, e.g. a quote from a sales associate (pick "Sales associate quote" on the review card).
2. **The catalog** (`data/products.json`): a few items with prices checked by hand on the brands' official sites (Louis Vuitton Neverfull MM, Hermès Oran sandal); Chanel entries have no prices (Chanel doesn't sell the Classic Flap online, and price search finds only secondhand listings); they are kept for the size-question eval.
3. **Live price search** via [PricesAPI](https://pricesapi.io), US and France in parallel (15–40 s). Resale listings are removed, the brand's own store is listed first, and every searched price is tagged **found online** with its seller and link. Results are cached for 24 hours, limited to 2 searches per message and 40 per day.

## Run locally

Needs Python 3.11+, [uv](https://docs.astral.sh/uv/), and a GCP project with Vertex AI (Agent Platform API) enabled.

```bash
gcloud auth application-default login
uv sync
uv run python main.py            # http://localhost:8080
uv run pytest                    # unit tests, no model needed
uv run python -m evals.run_evals # agent evals against Gemini, writes evals/results/
```

Model: `vertex_ai/gemini-3.5-flash-lite` (override with `REFUNDROUTE_MODEL`); Vertex uses your gcloud credentials. For live price search, copy `.env.example` to `.env` and set `PRICESAPI_KEY` (free account at pricesapi.io). Without it the app still works and asks for prices.

## Deploy

```bash
printf '%s' "$PRICESAPI_KEY" | gcloud secrets create pricesapi-key --data-file=-   # once
gcloud run deploy refundroute --source . --region us-central1 --max-instances 1 --allow-unauthenticated \
  --set-secrets PRICESAPI_KEY=pricesapi-key:latest
```

The Cloud Run service account needs the Secret Manager Secret Accessor role on that secret.

`--max-instances 1` keeps each chat session on the one in-memory instance. No user data is stored.
