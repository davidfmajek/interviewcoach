# InterviewCoach

A mock interview coach for behavioral and technical interviews. A rule-based **dialogue manager** controls the interview (what to ask, when to probe, when to move on), while an LLM only judges answers against a rubric and words the replies. Group 6, CMSC 412/612 Neurosymbolic Text Generation, UMBC.

Team: David Majekodunmi (core system), Joey Peralta (UI and evaluation), Minasse Betru (data and rubrics).

## How it works

```
user answer -> LLM rubric check -> rubric tracker -> dialogue manager -> LLM reply -> bot message
                (JSON, validated)   (slot statuses)   (fixed rules)      (wording only)
```

1. **Rubric check** (`src/rubric_check.py`): the LLM labels each rubric slot (for example STAR: situation, task, action, result) as `present`, `partial` or `missing`, with a quoted piece of evidence. The output is validated against a JSON schema and retried if invalid.
2. **Rubric tracker** (`src/tracker.py`): keeps the best status seen for each slot during a question.
3. **Dialogue manager** (`src/dialogue_manager.py`): decides the next action with fixed rules, not the LLM.
4. **Reply generator** (`src/reply.py`): the LLM words a probe, hint or feedback. Questions come word for word from the question bank.
5. **Scoring** (`src/scoring.py`): score, adaptive difficulty and question selection with no repeats, all in code.

### Dialogue manager

Stages: `ASK`, `PROBE`, `HINT`, `TRANSITION`, `CLOSING`. After each answer, the first matching rule applies:

1. The user types `skip`, `pass` or `next`: move on.
2. Every slot is `present`: move on.
3. Two follow-ups already used (probe limit): move on.
4. The last follow-up did not improve its slot: `HINT` on that slot.
5. Otherwise: `PROBE` the first `missing` slot, then any `partial` one.

"Move on" is `TRANSITION`, or `CLOSING` after the last question. A hint counts as a follow-up.

### Scoring

Score per question = 100 x mean of slot values (`present` = 1, `partial` = 0.5, `missing` = 0), rounded down. Difficulty (1 to 3) goes up one level at a score of 75 or more, down one below 50, and stays the same otherwise. The overall score is the average of the question scores.

## Setup

```bash
git clone https://github.com/davidfmajek/interviewcoach.git
cd interviewcoach
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # then add your OPENAI_API_KEY
```

The default model is `gpt-6-luna`. To use another, set `OPENAI_MODEL` in `.env`. Never commit `.env`.

## Try it in the terminal

```bash
python chat_cli.py --n 3                    # behavioral, 3 questions
python chat_cli.py --type technical --n 3   # technical
```

Type `skip` to move on or `quit` to stop. Each reply is followed by a status line (stage, question number, difficulty, follow-ups, slot statuses), and a scorecard prints at the end.

## Use from the UI

```python
from src.interview import start_interview, run_turn

state, first_message = start_interview("software engineer", "behavioral", job_description=None)
out = run_turn(state, "my answer...")
out["reply"]       # what the interviewer says
out["panel"]       # stage, difficulty, slot statuses, follow-ups, question number
out["done"]        # True when the interview is over
out["scorecard"]   # filled only when done
state = out["state"]  # plain dict, JSON-serializable; pass it back next turn
```

The data formats are in [`docs/data_format.md`](docs/data_format.md).

## Repo layout

```
chat_cli.py          terminal chat for testing the backend
src/
  llm.py             OpenAI client with retries and error handling
  rubric_check.py    rubric-check prompt, JSON schema, validation
  tracker.py         rubric tracker
  dialogue_manager.py  state machine and transition rules
  scoring.py         scoring, adaptive difficulty, question selection
  reply.py           reply prompts and end-of-interview feedback
  interview.py       start_interview() and run_turn()
data/                question bank, rubrics, labeled test answers, few-shot examples
app/                 Gradio UI
eval/                baseline interviewer and evaluation scripts
docs/                data format
```

## Models and prompting

All LLM calls use prompting only (no training and no fine-tuning). The rubric check runs at temperature 0 for consistent scores.

## Status

- Backend (`src/`): working end to end.
- Question bank, rubrics and labeled test answers: in progress (`data/`).
- UI and evaluation: in progress (`app/`, `eval/`).