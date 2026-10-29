"""Scoring, adaptive difficulty, and question selection.

Score = 100 x weighted mean of slot values (present = 1, partial = 0.5, missing = 0),
rounded down. Slots are equally weighted unless `weights` is given.
"""
import math
import random

SLOT_VALUE = {"present": 1.0, "partial": 0.5, "missing": 0.0}

STRONG_AT = 75  # score >= this: next question is one level harder
WEAK_BELOW = 50  # score < this: next question is one level easier
MIN_DIFFICULTY, MAX_DIFFICULTY = 1, 3


def score_question(statuses: dict, weights: dict = None) -> int:
    """0 to 100 score from slot statuses ({slot: 'present'|'partial'|'missing'})."""
    if not statuses:
        return 0
    weights = weights or {}
    total = sum(weights.get(n, 1.0) for n in statuses)
    got = sum(weights.get(n, 1.0) * SLOT_VALUE[s] for n, s in statuses.items())
    return math.floor(100 * got / total + 1e-9)


def overall_score(question_scores: list) -> int:
    """Average of per-question scores, rounded down."""
    if not question_scores:
        return 0
    return math.floor(sum(question_scores) / len(question_scores) + 1e-9)


def next_difficulty(current: int, score: int) -> int:
    """Strong answer: one level up. Weak answer: one level down. Otherwise unchanged."""
    if score >= STRONG_AT:
        current += 1
    elif score < WEAK_BELOW:
        current -= 1
    return max(MIN_DIFFICULTY, min(MAX_DIFFICULTY, current))


def select_question(bank: list, interview_type: str, role: str, difficulty: int,
                    asked_ids: set, last_topic: str = None, rng=None):
    """Pick the next question. Never repeats a question in `asked_ids`.

    Prefers the target difficulty, then the nearest difficulty. Within a level it
    avoids repeating the previous topic when it can. Returns None if nothing is left.
    """
    rng = rng or random
    pool = [q for q in bank
            if q["type"] == interview_type
            and q["id"] not in asked_ids
            and (role in q.get("roles", []) or "any" in q.get("roles", []))]
    if not pool:
        return None
    for dist in range(MAX_DIFFICULTY - MIN_DIFFICULTY + 1):
        level = [q for q in pool if abs(q["difficulty"] - difficulty) == dist]
        if level:
            fresh = [q for q in level if q["topic"] != last_topic]
            return rng.choice(fresh or level)
    return None