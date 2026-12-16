"""Public interface for the UI: start_interview() and run_turn().

One turn: user answer -> rubric check (LLM) -> tracker -> dialogue manager (rules)
-> reply (LLM words it) -> bot reply. Data files live in the repo's data/ folder.
"""
import json
from pathlib import Path

from . import dialogue_manager as dm
from . import reply
from .rubric_check import RubricCheckError, check_answer
from .scoring import select_question

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load(name: str):
    path = DATA_DIR / name
    return json.loads(path.read_text()) if path.exists() else None


def _bank():
    return _load("questions.json") or []


def _rubric(rubric_id: str) -> dict:
    return next(r for r in _load("rubrics.json") if r["id"] == rubric_id)


def _examples(rubric_id: str):
    """Optional few-shot examples: data/few_shot.json = {rubric_id: [{question, answer, slots}]}."""
    return (_load("few_shot.json") or {}).get(rubric_id)


def _panel(state: dict) -> dict:
    q = state["question"]
    return {
        "stage": state["stage"],
        "difficulty": q["difficulty"],
        "slots": dict(state["tracker"]["status"]),
        "probes_used": state["followups_used"],
        "probe_limit": dm.PROBE_LIMIT,
        "question_number": min(len(state["results"]) + 1, state["n_questions"]),
        "n_questions": state["n_questions"],
    }


def start_interview(role: str, interview_type: str, job_description: str = None,
                    n_questions: int = dm.DEFAULT_N_QUESTIONS):
    """Begin an interview. Returns (state, first_message)."""
    state = dm.new_state(role, interview_type, job_description, n_questions)
    q = select_question(_bank(), interview_type, role, state["difficulty"], set())
    if q is None:
        raise ValueError(f"No {interview_type} questions for role '{role}' in data/questions.json")
    dm.start_question(state, q, _rubric(q["rubric_id"]))
    return state, reply.opening_message(state, q)


def run_turn(state: dict, user_answer: str) -> dict:
    """Process one user answer. Returns {reply, state, panel, done, scorecard}."""
    if state["done"]:
        return {"reply": "The interview is over. Start a new one to practice again.",
                "state": state, "panel": _panel(state), "done": True,
                "scorecard": reply.build_scorecard(state)}

    if not user_answer.strip():
        return {"reply": "Please type an answer, or type 'skip' to move on.",
                "state": state, "panel": _panel(state), "done": False, "scorecard": None}

    skipped = dm.is_skip(user_answer)
    if skipped:
        check = {}
    else:
        try:
            check = check_answer(state["question"]["text"], user_answer, state["rubric"],
                                 role=state["role"], examples=_examples(state["rubric"]["id"]),
                                 job_description=state.get("job_description"))
        except RubricCheckError:
            # State is unchanged, so the user can simply try again.
            return {"reply": "Sorry, I had trouble processing that. Could you rephrase or send it again?",
                    "state": state, "panel": _panel(state), "done": False, "scorecard": None}

    decision = dm.process_answer(state, check, skipped)

    if decision["action"] == "TRANSITION":
        nxt = select_question(_bank(), state["interview_type"], state["role"], state["difficulty"],
                              set(state["asked_ids"]), state["last_topic"])
        if nxt is None:  # bank exhausted: end the interview instead
            decision["action"] = "CLOSING"
            state["stage"], state["done"] = "CLOSING", True
        else:
            dm.start_question(state, nxt, _rubric(nxt["rubric_id"]))
            text = reply.generate_reply(state, decision, user_answer, skipped, nxt)
            return {"reply": text, "state": state, "panel": _panel(state),
                    "done": False, "scorecard": None}

    if decision["action"] == "CLOSING":
        scorecard = reply.build_scorecard(state)
        return {"reply": scorecard["feedback"], "state": state, "panel": _panel(state),
                "done": True, "scorecard": scorecard}

    text = reply.generate_reply(state, decision, user_answer, skipped)
    return {"reply": text, "state": state, "panel": _panel(state), "done": False, "scorecard": None}