import logging
import os
from dataclasses import asdict
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from worldwise.agent import Agent
from worldwise.approval import REQUIRED_ANSWERS, approve
from worldwise.calculator import span
from worldwise.cart import analyze as analyze_cart
from worldwise.fx import current_rate
from worldwise.schemas import CartRequest

BASE_DIR = Path(__file__).parent
log = logging.getLogger("worldwise")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Worldwise")
agent = Agent()


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


class SearchCountryRequest(BaseModel):
    session_id: str | None = None
    brand: str = ""
    product_name: str
    country: str


class ApproveRequest(BaseModel):
    proposal: dict
    session_id: str | None = None


@app.get("/")
def index() -> FileResponse:
    return FileResponse(BASE_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/api/config")
def config() -> dict:
    """What the review card needs to render: the questions only the user can answer, and the checked rates."""
    rates = {}
    for country in agent.policy.countries.values():
        if country.currency not in rates:
            q = current_rate(agent.policy, country.currency)
            rates[country.currency] = {"usd_per_unit": str(q.usd_per_unit), "as_of": q.as_of, "live": q.live} if q else None
    return {
        "required_answers": REQUIRED_ANSWERS,
        "fx": rates,
        "countries": {code: {"name": c.name, "currency": c.currency,
                             # A verified minimum of 0 (Spain): the cart form doesn't talk about reaching a minimum.
                             "no_minimum": bool(c.min_purchase()) and c.min_purchase()[0].value == 0}
                      for code, c in agent.policy.countries.items()},
        "tax_locations": agent.policy.known_tax_locations(),
    }


@app.post("/api/chat")
def chat(request: ChatRequest) -> dict:
    session_id = request.session_id if request.session_id in agent.sessions else agent.new_session()
    turn = agent.run_turn(session_id, request.message)
    # Operational metrics only; no message text (CLAUDE.md §4).
    log.info("turn type=%s tools=%s tokens=%s latency=%ss", turn.type, [c["name"] for c in turn.tool_calls], turn.usage, turn.latency_s)
    return {"session_id": session_id, **asdict(turn)}


@app.post("/api/search_country")
def search_country(request: SearchCountryRequest) -> dict:
    """Review card "Add a country": one live search for the item in that country (counts toward the search limits)."""
    session_id = request.session_id if request.session_id in agent.sessions else agent.new_session()
    out = agent.search_country(session_id, request.brand, request.product_name, request.country)
    log.info("search_country country=%s listings=%s", request.country, len(out.get("listings", [])))
    return out


@app.post("/api/approve")
def approve_comparison(request: ApproveRequest) -> dict:
    outcome, errors, details = approve(request.proposal, agent.policy)
    if errors:
        return {"status": "invalid", "errors": errors, "details": details}
    kind, result = outcome["kind"], outcome["result"]
    if request.session_id:
        if kind == "comparison":
            text = (f"The user approved the comparison for {result.product_name} in {result.country_name}. The calculator showed: {result.headline} "
                    f"{result.country_name} net {span(result.dest_net_low_usd, result.dest_net_high_usd)}. Refund status {result.refund_status}, customs status {result.customs_status}.")
        else:
            order = ", ".join(f"{r.rank}. {r.country_name}" for r in result.ranked) or "none"
            text = f"The user approved a cheapest-places comparison for {result.product_name}. The calculator showed: {result.headline} Ranking: {order}."
        agent.note(request.session_id, text)
    return {"status": "ok", "kind": kind, "result": result.model_dump(mode="json"), "brand": request.proposal.get("brand") or None}


@app.post("/api/cart")
def cart(request: CartRequest) -> dict:
    """Trip cart analysis (one country per cart). Stateless: the browser keeps the cart and sends it each time (nothing is stored)."""
    country = request.items[0].country if request.items else "fr"
    currency = agent.policy.country(country).currency if country in agent.policy.countries else "EUR"
    result, errors = analyze_cart(request, agent.policy, current_rate(agent.policy, currency))
    if errors:
        return {"status": "invalid", "errors": errors}
    log.info("cart items=%d abroad=%d", len(result.items), sum(i.buy_abroad for i in result.items))
    return {"status": "ok", "cart": result.model_dump(mode="json")}


@app.post("/api/clear")
def clear(session_id: str | None = None) -> dict:
    if session_id:
        agent.clear(session_id)
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
