# InterviewCoach

A mock interview coach for behavioral, technical and mixed interviews. A rule-based **dialogue manager** controls the interview (what to ask, when to probe, when to move on), while an LLM only judges answers against a rubric and words the replies. Group 6, CMSC 412/612 Neurosymbolic Text Generation, UMBC.

Team: David Majekodunmi (core system), Joey Peralta (UI and evaluation), Minasse Betru (data and rubrics).

---

## How it works

```
user answer -> LLM rubric check -> rubric tracker -> dialogue manager -> LLM reply -> bot message
                (JSON, validated)   (slot statuses)   (fixed rules)      (wording only)
```

1. **Rubric check** (`src/rubric_check.py`): the LLM labels each rubric slot as `present`, `partial` or `missing` with a quoted piece of evidence. Output is validated against a JSON schema built from the rubric and retried up to 3 times if invalid.
2. **Rubric tracker** (`src/tracker.py`): keeps the best status seen for each slot across all answers to a question. A slot never degrades.
3. **Dialogue manager** (`src/dialogue_manager.py`): decides the next action with fixed rules, never the LLM.
4. **Reply generator** (`src/reply.py`): the LLM words a probe, hint, or transition. Questions are appended verbatim from the question bank.
5. **Scoring** (`src/scoring.py`): question scores, adaptive difficulty, and question selection with no repeats — all in plain code.

### Dialogue manager

Stages: `ASK`, `PROBE`, `HINT`, `TRANSITION`, `CLOSING`. After each answer, the first matching rule applies:

1. The user types `skip`, `pass` or `next` → move on.
2. Every slot is `present` → move on.
3. Two follow-ups already used (probe limit) → move on.
4. The last follow-up did not improve its slot → `HINT` on that slot.
5. Otherwise → `PROBE` the first `missing` slot, then any `partial` one.

"Move on" is `TRANSITION`, or `CLOSING` after the last question. A hint counts as a follow-up, so each question gets at most two follow-ups total.

### Scoring

Score per question = 100 × mean of slot values (`present` = 1, `partial` = 0.5, `missing` = 0), rounded down. Difficulty (1–3) rises one level after two consecutive non-skipped questions scoring at least 75. Each increase resets the streak. A score below 50 lowers difficulty immediately. Overall score is the floor of the mean of question scores.

### Rubrics

| ID          | Used for                 | Slots                                               |
| ----------- | ------------------------ | --------------------------------------------------- |
| `star`      | All behavioral questions | situation, task, action, result                     |
| `technical` | SWE, MLE, data engineer  | approach, correctness, complexity, edge_cases        |
| `product`   | Product manager          | problemframing, approach, tradeoffs, successmetrics |
| `security`  | Cybersecurity engineer   | threat, approach, correctness, depth                |

---

## Setup

```bash
git clone https://github.com/davidfmajek/interviewcoach.git
cd interviewcoach
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env     # then add your OPENAI_API_KEY
```

The default model is `gpt-6-luna`. To override, set `OPENAI_MODEL` in `.env`. Never commit `.env`.

Quick check that the key and model work:

```bash
python -m src.llm    # should print a short greeting
```

---

## Run it

**Web interface (Streamlit):**

```bash
streamlit run app/app.py
```

Opens at `http://localhost:8501`. Mixed interviews alternate behavioral and technical questions, beginning with behavioral. The slider respects the available bank for the selected role. Choose a role and interview type, optionally paste a job description, set the number of questions, and press Start. The side panel shows the stage, question number, difficulty, follow-ups used, and rubric progress ( present, partial, missing). Skip keeps credit earned so far. End interview discards the current question and scores completed questions only. If none are complete, it returns to setup. The downloadable JSON scorecard contains quoted answer excerpts. Keep it private.

**Terminal (developer tool):**

```bash
python chat_cli.py --n 3                    # behavioral, 3 questions
python chat_cli.py --type technical --n 3   # technical
```

Type `skip` to move on or `quit` to stop. Each reply is followed by a status line showing stage, difficulty, follow-ups, and slot statuses. A scorecard prints at the end.

**From code:**

```python
from src.interview import start_interview, run_turn

state, first_message = start_interview("software engineer", "behavioral", job_description=None, n_questions=5)
out = run_turn(state, "my answer...")
out["reply"]       # what the interviewer says
out["panel"]       # stage, difficulty, slot statuses, follow-ups, question number
out["done"]        # True when the interview is over
out["scorecard"]   # filled only when done
state = out["state"]  # plain dict, JSON-serializable; pass it back next turn
```

---

## Question bank

88 questions across 5 technical roles and a general behavioral set.

| Type | Role | Easy | Medium | Hard | Total |
|---|---|---|---|---|---|
| Behavioral | any role | 7 | 12 | 10 | 29 |
| Technical | software engineer | 5 | 9 | 7 | 21 |
| Technical | machine learning engineer | 3 | 4 | 3 | 10 |
| Technical | product manager | 3 | 4 | 3 | 10 |
| Technical | cybersecurity engineer | 3 | 4 | 3 | 10 |
| Technical | data engineer | 2 | 3 | 3 | 8 |

Behavioral questions use the STAR rubric and work for any role. Technical questions are role-specific and use the rubric that matches the role. Adding a new role requires adding questions tagged with that role to `data/questions.json`; the UI dropdown updates automatically.

---

## Repo layout

```
chat_cli.py            terminal chat for testing the backend
app/app.py             Streamlit web interface
src/
  llm.py               OpenAI client with retries and backoff
  rubric_check.py      rubric-check prompt, JSON schema, validation
  tracker.py           rubric tracker (keeps best slot status)
  dialogue_manager.py  state machine and transition rules
  scoring.py           scoring, adaptive difficulty, question selection
  reply.py             reply prompts, template fallbacks, scorecard feedback
  interview.py         start_interview() and run_turn()
data/
  questions.json       88 questions tagged by type, role, topic, difficulty
  rubrics.json         4 rubrics (star, technical, product, security)
docs/data_format.md    agreed data formats for questions, rubrics, scorecards
```

---

## Models and prompting

All LLM calls use prompting only — no training, no fine-tuning. The rubric check runs at temperature 0 for consistent scores. The reply generator runs at temperature 0.5 for natural variation. Both use plain ASCII punctuation in their system prompts to avoid encoding issues. Optional few-shot examples load from `data/few_shot.json` if present.

---

## Verification and evaluation

Run the offline tests from the repository root with `python -m unittest discover -v`. They simulate model responses and need no key.

For a live smoke test, configure the API key and run `python -m eval.compare eval/example.json --runs 3`. This sends the examples to the configured model and uses at least two API requests per answer per run. The two synthetic examples only demonstrate the format.

For the project evaluation, have people independently label held-out answers using the slot names in `data/rubrics.json`. Resolve disagreements before testing. Keep examples used in prompts out of the evaluation set. Use anonymized answers and run:

```bash
python -m eval.compare data/test_answers.json --runs 5 > results.json
```

Each run compares the app's rubric check and deterministic scoring against a direct LLM score using the same question, answer, role, rubric, model and temperature zero. This measures single-answer scoring, excluding dialogue and follow-ups.

- Mean within-answer sample standard deviation measures repeatability in score points. Lower means less variation.
- Mean absolute error measures distance from the score computed from human labels. Lower means closer agreement.
- Slot accuracy is the fraction of hybrid labels matching reference labels across all runs.

The report includes the model, raw scores and aggregate metrics. Failed calls stop the run. Check for a successful exit before using results.

## Status

**Done**

- Core backend end to end: rubric check, tracker, dialogue manager, scoring, reply generator.
- Streamlit web UI with live side panel (progress bar, difficulty color, rubric slots, current question reference) and scorecard.
- Terminal CLI for backend testing.
- 88-question bank across 5 roles and 4 rubrics.
- Adaptive difficulty, topic-avoidance, no-repeat question selection.
- Verified end to end against the real model (`gpt-6-luna`): JSON valid, slot statuses sensible, probes and hints read naturally.

**To do**

1. **Data** — `data/few_shot.json` (one strong/mediocre/weak example per rubric) and `data/test_answers.json` (100–200 labeled answers with expected slot statuses and scores).
2. **Evaluation** — run the comparison on the human-labeled dataset and report the results.

---

## LLM use log (for report Section 6)

Claude (Anthropic) was used for: Stress testing the backend code, creating the Streamlit interface, and updating the initial README.

OpenAI ChatGPT (Codex) assisted with interview flow, UI updates, evidence validation, feedback batching, evaluation tooling and offline tests.
