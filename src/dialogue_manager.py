"""Dialogue manager: the rule-based state machine that controls the interview.

The dialogue manager decides what the interviewer does next (ask, probe, hint,
move on, or close) using only the rubric tracker and fixed rules. The LLM never
makes this decision; it only judges slots (rubric_check.py) and words the reply
(reply.py). That split is the symbolic control in our neurosymbolic design.

Stages (what the bot's last message was):
  ASK         opened the interview with the first question
  PROBE       asked a follow-up about a missing or partial slot
  HINT        gave a more explicit nudge about a slot the user did not improve
  TRANSITION  wrapped up the question with brief feedback and asked the next one
  CLOSING     ended the interview and gave the scorecard

Transition rules, applied in order after each user answer:
  1. User typed skip/pass/next        -> TRANSITION (CLOSING if last question)
  2. Every slot is present            -> TRANSITION (CLOSING if last question)
  3. Follow-ups used >= PROBE_LIMIT   -> TRANSITION (CLOSING if last question)
  4. Last follow-up did not improve its slot -> HINT on that slot
  5. Otherwise                        -> PROBE the first missing slot, then partial slot

A HINT counts as a follow-up, so each question gets at most PROBE_LIMIT follow-ups.
At the end of each question, difficulty changes by scoring.next_difficulty.

The interview state is a plain dict so it can be stored in the UI and serialized to JSON.
"""
from .scoring import STRONG_AT, next_difficulty, score_question
from .tracker import RubricTracker

PROBE_LIMIT = 2
DEFAULT_N_QUESTIONS = 5
START_DIFFICULTY = 2
SKIP_WORDS = {"skip", "pass", "next"}


def new_state(role: str, interview_type: str, job_description: str = None,
              n_questions: int = DEFAULT_N_QUESTIONS) -> dict:
    return {
        "role": role,
        "interview_type": interview_type,
        "job_description": job_description,
        "n_questions": n_questions,
        "difficulty": START_DIFFICULTY,
        "strong_streak": 0,
        "stage": "ASK",
        "question": None,
        "rubric": None,
        "tracker": None,
        "followups_used": 0,
        "last_followup": None,  # {"slot": ..., "status_before": ...}
        "asked_ids": [],
        "last_topic": None,
        "results": [],  # one entry per finished question
        "done": False,
    }


def start_question(state: dict, question: dict, rubric: dict) -> None:
    """Set the current question and reset per-question tracking."""
    state["question"] = question
    state["rubric"] = rubric
    state["tracker"] = RubricTracker(rubric).to_dict()
    state["followups_used"] = 0
    state["last_followup"] = None


def is_skip(answer: str) -> bool:
    return answer.strip().strip(".!").lower() in SKIP_WORDS


def all_missing(rubric: dict) -> dict:
    """Rubric-check result for a blank answer, so no LLM call is needed."""
    return {s["name"]: {"status": "missing", "evidence": ""} for s in rubric["slots"]}


def decide(tracker: RubricTracker, followups_used: int, last_followup, is_last_question: bool,
           skipped: bool = False, probe_limit: int = PROBE_LIMIT):
    """Pure decision function. Returns (action, slot); slot is None unless PROBE or HINT."""
    finish = "CLOSING" if is_last_question else "TRANSITION"
    if skipped:
        return finish, None
    if tracker.all_present():
        return finish, None
    if followups_used >= probe_limit:
        return finish, None
    if last_followup and tracker.status[last_followup["slot"]] == last_followup["status_before"]:
        return "HINT", last_followup["slot"]
    return "PROBE", tracker.next_probe_slot()


def process_answer(state: dict, check: dict, skipped: bool = False) -> dict:
    """Apply one user answer to the state and return the decision.

    `check` is the rubric-check result ({slot: {status, evidence}}).
    Returns {"action", "slot", "statuses", "score"}; `score` is set only when the
    question is finished (TRANSITION or CLOSING). The caller then picks the next
    question for TRANSITION (using state["difficulty"]) and calls start_question,
    or, if the bank has no question left, treats the TRANSITION as CLOSING.
    """
    tracker = RubricTracker.from_dict(state["rubric"], state["tracker"])
    if not skipped:
        tracker.update(check)

    is_last = len(state["results"]) + 1 >= state["n_questions"]
    action, slot = decide(tracker, state["followups_used"], state["last_followup"], is_last, skipped)

    score = None
    if action in ("PROBE", "HINT"):
        state["followups_used"] += 1
        state["last_followup"] = {"slot": slot, "status_before": tracker.status[slot]}
    else:
        score = score_question(tracker.statuses())
        q = state["question"]
        state["results"].append({
            "question_id": q["id"],
            "question_text": q["text"],
            "difficulty": q["difficulty"],
            "score": score,
            "followups_used": state["followups_used"],
            "slots": tracker.statuses(),
            "evidence": dict(tracker.evidence),
        })
        state["asked_ids"].append(q["id"])
        state["last_topic"] = q["topic"]
        streak = state.get("strong_streak", 0) + 1 if score >= STRONG_AT and not skipped else 0
        state["difficulty"] = next_difficulty(state["difficulty"], score, streak)
        state["strong_streak"] = streak % 2
        if action == "CLOSING":
            state["done"] = True

    state["stage"] = action
    state["tracker"] = tracker.to_dict()
    return {"action": action, "slot": slot, "statuses": tracker.statuses(), "score": score}