# InterviewCoach Data Format

Agreed by Group 6 (David, Joey, Minasse). All files are JSON and use the names and values below exactly, so data, backend, UI and evaluation code can share them.

## Conventions

| Item | Values |
|---|---|
| Interview type (`type`) | `behavioral`, `technical` |
| Difficulty | `1`, `2`, `3` (integers) |
| Slot status | `present`, `partial`, `missing` |
| Answer quality (test set only) | `strong`, `mediocre`, `weak` |
| Dialogue stages / next action | `ASK`, `PROBE`, `HINT`, `TRANSITION`, `CLOSING` |
| Probe limit | 2 probes per question |
| Score | 0 to 100, computed in code from slot statuses |

Score = 100 x weighted mean of slot values, where `present` = 1, `partial` = 0.5, `missing` = 0. Slots are equally weighted unless a rubric says otherwise. The LLM judges slots; code computes the score and chooses the next action.

## 1. Question bank entry (`data/questions.json`, a list)

```json
{
  "id": "q_beh_012",
  "type": "behavioral",
  "topic": "conflict",
  "difficulty": 2,
  "roles": ["software engineer"],
  "text": "Tell me about a time you disagreed with a teammate.",
  "rubric_id": "star"
}
```

- `id`: unique string.
- `roles`: roles the question suits.
- `rubric_id`: must match a rubric `id` in `data/rubrics.json`.

## 2. Rubric template (`data/rubrics.json`, a list)

```json
{
  "id": "star",
  "slots": [
    {"name": "situation", "description": "Sets the context: where, when, who"},
    {"name": "task", "description": "States their specific responsibility or goal"},
    {"name": "action", "description": "Describes what they personally did"},
    {"name": "result", "description": "States the outcome, ideally with a measurable effect"}
  ]
}
```

The technical rubric has the same shape with slots such as `approach`, `correctness`, `complexity`, `edge_cases`. Slot names are lowercase with underscores.

## 3. Labeled test answer (`data/test_answers.json`, a list)

```json
{
  "id": "t_001",
  "role": "software engineer",
  "question_id": "q_beh_012",
  "difficulty": 2,
  "answer": "Last semester my team disagreed about which database to use...",
  "quality": "mediocre",
  "slots": {
    "situation": "present",
    "task": "missing",
    "action": "present",
    "result": "partial"
  },
  "expected_score": 62,
  "expected_next_action": "PROBE",
  "expected_probe_slot": "task"
}
```

- `slots` has one entry per slot in the question's rubric.
- `expected_score` should match the score formula above (here: (1 + 0 + 1 + 0.5) / 4 = 62.5, rounded down to 62).
- `expected_probe_slot` is used only when `expected_next_action` is `PROBE` or `HINT`, otherwise `null`.
- Target 100 to 200 entries, balanced across `strong`, `mediocre` and `weak`.

## 4. LLM rubric-check output (backend, validated with a JSON schema)

```json
{
  "slots": {
    "situation": {"status": "present", "evidence": "my team disagreed about which database to use"},
    "task": {"status": "missing", "evidence": ""},
    "action": {"status": "present", "evidence": "I wrote a comparison of both options"},
    "result": {"status": "partial", "evidence": "we picked Postgres"}
  }
}
```

- Slot names and statuses match the test labels, so model output can be compared directly with Minasse's labels.
- `evidence` is a quoted phrase from the answer, or an empty string when the status is `missing`.

## 5. Backend interface (David to Joey)

```python
start_interview(role, interview_type, job_description=None) -> (state, first_message)

run_turn(state, user_answer) -> {
    "reply": str,
    "state": dict,        # JSON-serializable; the UI stores and passes it back
    "panel": {
        "stage": "PROBE",
        "difficulty": 2,
        "slots": {"situation": "present", "task": "missing", "action": "present", "result": "partial"},
        "probes_used": 1,
        "probe_limit": 2
    },
    "done": bool,
    "scorecard": dict | None   # filled only when done is True
}
```

The UI needs `reply` and `panel` for each turn, and `scorecard` for the final screen.

## 6. Scorecard (returned when `done` is True)

```json
{
  "overall_score": 71,
  "per_question": [
    {"question_id": "q_beh_012", "difficulty": 2, "score": 62, "probes_used": 1,
     "slots": {"situation": "present", "task": "missing", "action": "present", "result": "partial"}}
  ],
  "feedback": "Short end-of-interview feedback written by the LLM."
}
```

## Change rule

If anyone needs to change a field name or value, update this file in the same commit and tell the team.