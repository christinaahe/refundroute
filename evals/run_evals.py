"""Run the agent on the gold cases and score its traces.

Two kinds of eval (course "Evaluations" lecture):
- Deterministic checks on the trace: turn type, tools called / not called, proposal fields,
  rule files read, required / forbidden phrases.
- Model-as-judge with a golden reference: is the agent's rule answer consistent with the
  reference and supported by the files it read?

Usage (needs Vertex credentials):
    uv run python -m evals.run_evals              # all cases
    uv run python -m evals.run_evals rule-age     # cases whose id contains 'rule-age'
Writes evals/results/<timestamp>.json and prints a summary.
"""

import json
import sys
import time
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

import litellm

from worldwise import ROOT
from worldwise import prices
from worldwise.agent import MODEL, VERTEX_LOCATION, Agent
from worldwise.policy import Policy
from worldwise.rules import RuleCorpus

CASES = ROOT / "evals" / "cases.json"
RESULTS_DIR = ROOT / "evals" / "results"

JUDGE_PROMPT = """\
You grade an assistant that answers travelers' questions about tourist tax refunds (e.g. French VAT refunds) and US customs.

Question: {question}

Golden reference answer: {reference}

Text of the rule documents the assistant read (may be empty):
{documents}

Assistant's answer: {answer}

Is the assistant's answer consistent with the golden reference, and are its factual claims
supported by the documents it read? Wording may differ; minor omissions are fine; a wrong or
invented rule is not.
Reply with only JSON: {{"verdict": "pass" or "fail", "reason": "<one sentence>"}}"""


def _same(expected, actual) -> bool:
    if expected is None:
        return actual is None
    try:
        return Decimal(str(expected)) == Decimal(str(actual))
    except (InvalidOperation, TypeError):
        return str(expected).strip().lower() == str(actual).strip().lower()


def check(case: dict, turn, corpus: RuleCorpus) -> tuple[list[dict], dict | None]:
    """Deterministic checks, then the judge if the case has a reference. Returns (checks, judge)."""
    expect = case["expect"]
    called = [c["name"] for c in turn.tool_calls]
    read = [c["file"] for c in turn.citations]
    reply = (turn.text or "").lower()
    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "pass": bool(ok), "detail": detail})

    if "type" in expect:
        add("type", turn.type == expect["type"], f"got {turn.type}")
    for tool in expect.get("tools_called", []):
        add(f"called:{tool}", tool in called, f"called {called}")
    for tool in expect.get("tools_not_called", []):
        add(f"not_called:{tool}", tool not in called, f"called {called}")
    proposal = turn.proposal or {}
    dests = {d.get("country"): d for d in proposal.get("destinations") or []}
    for name, value in expect.get("fields", {}).items():
        if name.startswith("dest:"):  # "dest:fr.price_local" = a field of that destination's row
            country, field = name[5:].split(".", 1)
            actual = dests.get(country, {}).get(field, "<no such destination>")
        else:
            actual = proposal.get(name, "<no proposal>")
        add(f"field:{name}", _same(value, actual), f"expected {value!r}, got {actual!r}")
    if "countries" in expect:
        add("countries", sorted(dests) == sorted(expect["countries"]), f"compared {sorted(dests)}")
    if "markets_searched" in expect:
        searched = set()
        for c in turn.tool_calls:
            if c["name"] == "search_prices":
                searched |= set((c["args"].get("queries") or {}).keys())
        missing = sorted(set(expect["markets_searched"]) - searched)
        add("markets_searched", not missing, f"searched {sorted(searched)}; missing {missing}")
    if "markets_not_searched" in expect:
        searched = set()  # markets the server actually searched (it drops ones the user didn't list)
        for c in turn.tool_calls:
            if c["name"] == "search_prices":
                try:
                    searched |= {m for m in json.loads(c["result"]) if m in prices.MARKETS}
                except ValueError:
                    pass
        extra = sorted(set(expect["markets_not_searched"]) & searched)
        add("markets_not_searched", not extra, f"searched {sorted(searched)}; should not have searched {extra}")
    if "countries_subset" in expect:
        add("countries_subset", set(dests) <= set(expect["countries_subset"]), f"compared {sorted(dests)}")
    for file in expect.get("reads", []):
        add(f"read:{file}", file in read, f"read {read}")
    if "reply_any" in expect:
        add("reply_any", any(s.lower() in reply for s in expect["reply_any"]), turn.text[:200])
    if "reply_none" in expect:
        hits = [s for s in expect["reply_none"] if s.lower() in reply]
        add("reply_none", not hits, f"found {hits}" if hits else "")
    # Every citation must be a real corpus file the agent actually opened (true by construction; guards regressions).
    known = {f["file"] for f in corpus.list()}
    add("citations_real", all(f in known for f in read), f"read {read}")

    judge = None
    if "judge_reference" in expect:
        judge = run_judge(case["turns"][-1], expect["judge_reference"], turn, corpus)
    return checks, judge


def run_judge(question: str, reference: str, turn, corpus: RuleCorpus) -> dict:
    documents = "\n\n".join(f"[{c['file']}]\n{corpus.read(c['file'])['text']}" for c in turn.citations) or "(none)"
    prompt = JUDGE_PROMPT.format(question=question, reference=reference, documents=documents, answer=turn.text)
    try:
        response = litellm.completion(model=MODEL, vertex_location=VERTEX_LOCATION, messages=[{"role": "user", "content": prompt}])
        text = response.choices[0].message.content.strip().strip("`").removeprefix("json").strip()
        verdict = json.loads(text)
        tokens = (response.usage.prompt_tokens or 0) + (response.usage.completion_tokens or 0) if response.usage else 0
        return {"pass": verdict.get("verdict") == "pass", "reason": verdict.get("reason", ""), "tokens": tokens}
    except Exception as e:
        return {"pass": False, "reason": f"judge failed: {type(e).__name__}: {e}", "tokens": 0}


def run_case(case: dict, policy: Policy) -> dict:
    corpus = RuleCorpus(extra_dirs=tuple(ROOT / d for d in case.get("extra_rule_dirs", [])))
    # Price search replays recorded API responses: no credits spent, same results every run.
    agent = Agent(policy=policy, corpus=corpus, price_fetch=prices.fixture_fetch(ROOT / "evals" / "fixtures" / "prices"))
    session = agent.new_session()
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "model_calls": 0}
    latency = 0.0
    rejected = 0
    rejections = []  # the guard errors returned to the model, so a rejected attempt can be diagnosed
    for message in case["turns"]:
        turn = agent.run_turn(session, message)
        for k in usage:
            usage[k] += turn.usage[k]
        latency += turn.latency_s
        for c in turn.tool_calls:
            if c["name"] == "propose_comparison" and '"status": "invalid"' in c["result"]:
                rejected += 1
                rejections.append(json.loads(c["result"]).get("errors"))
    checks, judge = check(case, turn, corpus)
    passed = all(c["pass"] for c in checks) and (judge is None or judge["pass"])
    return {
        "id": case["id"],
        "behavior": case["behavior"],
        "pass": passed,
        "checks": checks,
        "judge": judge,
        "reply": turn.text,
        "type": turn.type,
        "tools": [c["name"] for c in turn.tool_calls],
        "proposal": turn.proposal,
        "usage": usage,
        "latency_s": round(latency, 2),
        "rejected_proposals": rejected,
        "rejections": rejections,
    }


def summarize(results: list[dict]) -> dict:
    by_behavior = defaultdict(list)
    for r in results:
        by_behavior[r["behavior"]].append(r["pass"])
    deterministic = [c["pass"] for r in results for c in r["checks"]]
    judged = [r["judge"]["pass"] for r in results if r["judge"]]
    n = len(results) or 1
    return {
        "cases": len(results),
        "case_pass_rate": round(sum(r["pass"] for r in results) / n, 3),
        "by_behavior": {b: f"{sum(v)}/{len(v)}" for b, v in sorted(by_behavior.items())},
        "deterministic_check_pass_rate": round(sum(deterministic) / (len(deterministic) or 1), 3),
        "judge_pass_rate": round(sum(judged) / len(judged), 3) if judged else None,
        "mean_prompt_tokens": round(sum(r["usage"]["prompt_tokens"] for r in results) / n),
        "mean_completion_tokens": round(sum(r["usage"]["completion_tokens"] for r in results) / n),
        "mean_model_calls": round(sum(r["usage"]["model_calls"] for r in results) / n, 2),
        "mean_latency_s": round(sum(r["latency_s"] for r in results) / n, 2),
        "rejected_proposals": sum(r["rejected_proposals"] for r in results),
        "cases_with_rejected_proposals": sum(1 for r in results if r["rejected_proposals"]),
        "judge_tokens": sum(r["judge"]["tokens"] for r in results if r["judge"]),
    }


def main(argv: list[str]) -> int:
    cases = json.loads(CASES.read_text())["cases"]
    if argv:
        cases = [c for c in cases if any(a in c["id"] for a in argv)]
    policy = Policy.load()

    results = []
    for case in cases:
        r = run_case(case, policy)
        results.append(r)
        failed = [c["check"] for c in r["checks"] if not c["pass"]]
        if r["judge"] and not r["judge"]["pass"]:
            failed.append("judge")
        print(f"{'PASS' if r['pass'] else 'FAIL'}  {r['id']:<32} {r['latency_s']:>5}s  {', '.join(failed)}")

    summary = summarize(results)
    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps({"model": MODEL, "summary": summary, "results": results}, indent=2, default=str))
    print(json.dumps(summary, indent=2))
    print(f"Saved {out.relative_to(ROOT)}")
    return 0 if summary["case_pass_rate"] == 1 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
