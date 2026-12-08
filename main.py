import logging
import os
from dataclasses import asdict
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel

from refundroute.agent import Agent
from refundroute.approval import REQUIRED_ANSWERS, approve
from refundroute.calculator import span
from refundroute.cart import analyze as analyze_cart
from refundroute.fx import current_rate
from refundroute.schemas import CartRequest

BASE_DIR = Path(__file__).parent
log = logging.getLogger("refundroute")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="RefundRoute")
agent = Agent()


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None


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
    fx = current_rate(agent.policy)
    return {
        "required_answers": REQUIRED_ANSWERS,
        "fx": {"usd_per_eur": str(fx.usd_per_eur), "as_of": fx.as_of, "live": fx.live} if fx else None,
        "tax_locations": agent.policy.known_tax_locations(),
    }


@app.post("/api/chat")
def chat(request: ChatRequest) -> dict:
    session_id = request.session_id if request.session_id in agent.sessions else agent.new_session()
    turn = agent.run_turn(session_id, request.message)
    # Operational metrics only; no message text (CLAUDE.md §4).
    log.info("turn type=%s tools=%s tokens=%s latency=%ss", turn.type, [c["name"] for c in turn.tool_calls], turn.usage, turn.latency_s)
    return {"session_id": session_id, **asdict(turn)}


@app.post("/api/approve")
def approve_comparison(request: ApproveRequest) -> dict:
    result, errors, details = approve(request.proposal, agent.policy, agent.catalog)
    if errors:
        return {"status": "invalid", "errors": errors, "details": details}
    if request.session_id:
        agent.note(
            request.session_id,
            f"The user approved the comparison for {result.product_name}. The calculator showed: {result.headline} "
            f"France net {span(result.fr_net_low_usd, result.fr_net_high_usd)}. Refund status {result.refund_status}, customs status {result.customs_status}.",
        )
    product = agent.catalog.get(request.proposal.get("product_id") or "")
    return {"status": "ok", "result": result.model_dump(mode="json"), "brand": product["brand"] if product else None}


@app.post("/api/cart")
def cart(request: CartRequest) -> dict:
    """Trip cart analysis. Stateless: the browser keeps the cart and sends it each time (nothing is stored)."""
    result, errors = analyze_cart(request, agent.policy, agent.catalog, current_rate(agent.policy))
    if errors:
        return {"status": "invalid", "errors": errors}
    log.info("cart items=%d in_france=%d", len(result.items), sum(i.buy_in_france for i in result.items))
    return {"status": "ok", "cart": result.model_dump(mode="json")}


@app.post("/api/clear")
def clear(session_id: str | None = None) -> dict:
    if session_id:
        agent.clear(session_id)
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
