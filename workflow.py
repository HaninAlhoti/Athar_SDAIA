"""The workflow, built with LangGraph:
guardrails -> coordinator -> impact_analyst <-> reviewer (fix once) -> estimator -> human approval."""
import json
import time
import uuid
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

import agents
import guardrails
import llm
import tools

LOG_FILE = Path("logs/run_log.jsonl")
CHANGE_LOG = Path("logs/change_log.json")
pending = {}  # reports waiting for human approval


def log(run_id, step, **details):
    """Monitoring: every step is written to a file."""
    LOG_FILE.parent.mkdir(exist_ok=True)
    record = {"run": run_id, "time": time.strftime("%H:%M:%S"), "step": step, **details}
    with LOG_FILE.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def run_agent(state, agent, *args):
    """Runs one agent. Returns its result and a note with the time it took."""
    start = time.time()
    try:
        result = agent(*args, ask=state["ask"])
    except Exception as error:
        log(state["run_id"], agent.__name__, error=str(error)[:200], seconds=round(time.time() - start, 1))
        raise
    seconds = round(time.time() - start, 1)
    log(state["run_id"], agent.__name__, seconds=seconds)
    return result, f" ({seconds}s)"


# ---------- 1. The state: information the nodes share ----------
class State(TypedDict, total=False):
    run_id: str
    request: str
    role: str
    ask: Any          # the function that calls the language model
    status: str       # empty while running; filled when the graph must stop
    message: str
    trace: list       # what happened, shown to the user
    plan: dict        # from the Coordinator
    impacts: dict     # from the Impact Analyst
    first_pass: list  # modules found before the review
    review: dict      # from the Reviewer
    estimate: dict    # from the Estimator


# ---------- 2. The nodes: each one returns only what it changed ----------
def guardrails_node(state):
    """Plain code. Runs before any model sees the text."""
    request, role = state["request"], state["role"]
    if not guardrails.is_allowed(role, "analyze"):
        return {"status": "rejected", "message": f"A {role} is not allowed to analyze."}
    error = guardrails.check_input(request)
    if error:
        return {"status": "rejected", "message": error}
    if guardrails.is_attack(request):
        return {"status": "blocked", "message": "The request contains instructions aimed at the system.",
                "trace": ["Guardrails: prompt injection blocked"]}
    return {"request": guardrails.hide_personal_data(guardrails.clean(request)),
            "trace": ["Guardrails: input accepted"]}


def coordinator_node(state):
    plan, took = run_agent(state, agents.coordinator, state["request"])
    if plan["attack"]:
        return {"status": "blocked", "message": "The request contains instructions aimed at the system.",
                "trace": state["trace"] + ["Coordinator: detected instructions aimed at the AI" + took]}
    if not plan["clear"] or not plan["queries"]:
        return {"status": "unclear", "message": plan["question"],
                "trace": state["trace"] + ["Coordinator: the request is unclear" + took]}
    return {"plan": plan, "trace": state["trace"] + ["Coordinator: search for " + "; ".join(plan["queries"]) + took]}


def impact_analyst_node(state):
    queries = state["plan"]["queries"]
    review = state.get("review")
    if review:  # second visit: correct the work using the Reviewer's feedback
        revised, took = run_agent(state, agents.impact_analyst, state["request"], queries,
                                  review["feedback"], review["missing"], state["impacts"])
        impacts = revised or state["impacts"]
        return {"impacts": impacts, "trace": state["trace"] + ["Impact Analyst: revised to " + ", ".join(impacts) + took]}
    impacts, took = run_agent(state, agents.impact_analyst, state["request"], queries)
    if not impacts:
        return {"status": "unclear", "message": "No matching requirements. Name the feature that changes.",
                "trace": state["trace"] + ["Impact Analyst: found nothing" + took]}
    return {"impacts": impacts, "first_pass": list(impacts),
            "trace": state["trace"] + ["Impact Analyst: found " + ", ".join(impacts) + took]}


def reviewer_node(state):
    review, took = run_agent(state, agents.reviewer, state["request"], state["impacts"])
    note = "Reviewer: approved" if review["approved"] else "Reviewer: sent back. " + review["feedback"]
    return {"review": review, "trace": state["trace"] + [note + took]}


def estimator_node(state):
    estimate, took = run_agent(state, agents.estimator, state["request"], state["impacts"])
    note = f'Estimator: {estimate["days"]} days, {estimate["risk"]} risk'
    return {"estimate": estimate, "trace": state["trace"] + [note + took]}


# ---------- 3. The routers: decide where to go next ----------
def continue_or_stop(state):
    return "stop" if state["status"] else "continue"


def after_analyst(state):
    if state["status"]:
        return "stop"
    return "estimate" if state.get("review") else "review"  # already corrected once, so move on


def after_reviewer(state):
    return "estimate" if state["review"]["approved"] else "fix"


# ---------- 4. The graph ----------
def build_graph():
    builder = StateGraph(State)
    builder.add_node("guardrails", guardrails_node)
    builder.add_node("coordinator", coordinator_node)
    builder.add_node("impact_analyst", impact_analyst_node)
    builder.add_node("reviewer", reviewer_node)
    builder.add_node("estimator", estimator_node)

    builder.add_edge(START, "guardrails")
    builder.add_conditional_edges("guardrails", continue_or_stop, {"continue": "coordinator", "stop": END})
    builder.add_conditional_edges("coordinator", continue_or_stop, {"continue": "impact_analyst", "stop": END})
    builder.add_conditional_edges("impact_analyst", after_analyst,
                                  {"review": "reviewer", "estimate": "estimator", "stop": END})
    builder.add_conditional_edges("reviewer", after_reviewer, {"fix": "impact_analyst", "estimate": "estimator"})
    builder.add_edge("estimator", END)
    return builder.compile()


graph = build_graph()


def analyze(request, role="analyst", ask=llm.ask):
    """Runs the graph and prepares the report for human approval."""
    run_id = uuid.uuid4().hex[:8]
    calls_before = len(llm.used_models)
    state = {"run_id": run_id, "request": request, "role": role, "ask": ask, "status": "", "message": "", "trace": []}

    def finish(status, message, **report):
        log(run_id, status)
        return {"id": run_id, "status": status, "message": message, "trace": state["trace"], **report}

    try:
        for state in graph.stream(state, stream_mode="values"):  # the full state after every node
            pass
    except llm.ModelError as error:
        return finish("failed", f"{error} Nothing was saved.")
    except Exception as error:
        log(run_id, "error", error=str(error)[:200])
        return finish("failed", "Something went wrong. Nothing was saved. See the run log.")
    if state["status"]:
        return finish(state["status"], state["message"])

    hide, impacts, review = guardrails.hide_personal_data, state["impacts"], state["review"]
    report = {"request": state["request"], "impacts": impacts, "first_pass": state["first_pass"],
              "estimate": state["estimate"],
              "affected": sum(len(i["requirements"]) for i in impacts.values()),
              "total": len(tools.DATA["requirements"]),
              "review": "Approved by the Reviewer" if review["approved"] else "Corrected after AI review",
              "recommendation": hide(review["recommendation"]),
              "questions": [hide(q) for q in review["questions"]],
              "models": sorted(set(llm.used_models[calls_before:]))}
    pending[run_id] = report
    return finish("waiting_approval", "Report ready. A project manager must approve it.", **report)


def decide(run_id, approve, role):
    """Human approval, after the graph ends. Only approved reports are saved."""
    if not guardrails.is_allowed(role, "approve"):
        return "Only a project manager can approve or reject."
    report = pending.pop(run_id, None)
    if report is None:
        return "There is no report waiting with this ID."
    if approve:
        saved = json.loads(CHANGE_LOG.read_text(encoding="utf-8")) if CHANGE_LOG.exists() else []
        saved.append({"id": run_id, **report})
        CHANGE_LOG.parent.mkdir(exist_ok=True)
        CHANGE_LOG.write_text(json.dumps(saved, indent=2, ensure_ascii=False), encoding="utf-8")
    log(run_id, "approved" if approve else "rejected_by_human")
    return "Approved and saved." if approve else "Rejected. Nothing was saved."


def show(result):
    """Prints a result as text (terminal)."""
    print("STATUS:", result["status"], "-", result["message"])
    for line in result["trace"]:
        print("  >", line)


if __name__ == "__main__":
    show(analyze("Allow customers to cancel an order after it has shipped"))
