# InterviewCoach

A mock interview coach for behavioral, technical, and mixed interviews. A rule-based **dialogue manager** controls the interview — what to ask, when to probe, when to move on — while an LLM judges answers against a rubric and words the replies. Group 6, CMSC 412/612 Neurosymbolic Text Generation, UMBC.

Group 6 · CMSC 412/612 Neurosymbolic Text Generation · UMBC
Team: David Majekodunmi (core system), Joey Peralta (UI and evaluation), Minasse Betru (data and rubrics).

---

## How it works

```
user answer
    → rubric check (LLM, temp=0, JSON)
    → tracker (keeps best slot status)
    → dialogue manager (fixed rules, no LLM)
    → reply generator (LLM words the response)
    → bot message
```

**Rubric check** (`src/rubric_check.py`) — The LLM labels each slot as `present`, `partial`, or `missing` with a quoted piece of evidence. Output is validated against a JSON schema and retried up to 3 times if invalid. Job description context is included when provided.

**Rubric tracker** (`src/tracker.py`) — Keeps the best status seen for each slot across all answers to a question. A slot never degrades.

**Dialogue manager** (`src/dialogue_manager.py`) — Decides the next action with five fixed rules, never the LLM. After each answer, the first matching rule applies:

1. User typed `skip`, `pass`, or `next` → move on.
2. Every slot is `present` → move on.
3. Two follow-ups already used → move on.
4. Last follow-up did not improve its slot → give a hint on that slot.
5. Otherwise → probe the first missing slot, then any partial one.

"Move on" is `TRANSITION`, or `CLOSING` after the last question. Each question gets at most two follow-ups total.

**Reply generator** (`src/reply.py`) — The LLM words the probe, hint, or transition. Questions are appended verbatim from the question bank; the LLM never writes questions.

**Scoring** (`src/scoring.py`) — Score = `floor(100 × mean of slot values)` where present = 1, partial = 0.5, missing = 0. Difficulty (1–3) rises one level after two consecutive non-skipped questions scoring ≥ 75; each increase resets the streak. A score below 50 lowers difficulty immediately. Question selection avoids repeats and back-to-back topics.

---

## Rubrics

| ID | Used for | Slots |
|---|---|---|
| `star` | Behavioral | situation, task, action, result |
| `technical` | SWE, MLE, data engineer | approach, correctness, complexity, edge cases |
| `product` | Product manager | problem framing, approach, tradeoffs, success metrics |
| `security` | Cybersecurity engineer | threat, approach, correctness, depth |

---

## Setup

```bash
git clone https://github.com/davidfmajek/interviewcoach.git
cd interviewcoach
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env   # add your OPENAI_API_KEY
```

The default model is `gpt-6-luna`. To override, set `OPENAI_MODEL` in `.env`. Never commit `.env`.

Verify the key and model work:

```bash
python -m src.llm
```

---

## Running the app

**Web interface:**

```bash
streamlit run app/app.py
```

Opens at `http://localhost:8501`. Pick a role, interview type (behavioral, technical, or mixed), and number of questions. Mixed sessions alternate behavioral and technical, starting with behavioral. Optionally paste a job description — it is passed to the rubric check and reply prompts for context. The side panel shows question progress, difficulty, follow-ups used, and rubric slot status in real time. Skip keeps credit earned so far. End interview discards the current question and scores only completed ones; if none are complete it returns to setup. A scored breakdown with downloadable JSON scorecard appears at the end — it contains quoted answer excerpts, so keep it private.

Voice input is available via a toggle in the interview screen. It records audio in the browser and transcribes it with OpenAI Whisper before submitting.

**Terminal (developer tool):**

```bash
python chat_cli.py --n 3                    # behavioral, 3 questions
python chat_cli.py --type technical --n 3   # technical
```

Type `skip` to move on or `quit` to stop.

**From code:**

```python
from src.interview import start_interview, run_turn

state, first_message = start_interview("software engineer", "technical", n_questions=5)
out = run_turn(state, "my answer here")

out["reply"]      # interviewer's response
out["panel"]      # stage, difficulty, rubric slots, follow-ups, question number
out["done"]       # True when the interview is finished
out["scorecard"]  # filled only when done
state = out["state"]  # plain dict, JSON-serializable; pass back next turn
```

---

## Question bank

88 questions across 5 roles.

| Type | Role | Easy | Medium | Hard | Total |
|---|---|---|---|---|---|
| Behavioral | any | 7 | 12 | 10 | 29 |
| Technical | software engineer | 5 | 9 | 7 | 21 |
| Technical | machine learning engineer | 3 | 4 | 3 | 10 |
| Technical | product manager | 3 | 4 | 3 | 10 |
| Technical | cybersecurity engineer | 3 | 4 | 3 | 10 |
| Technical | data engineer | 2 | 3 | 3 | 8 |

Behavioral questions use the STAR rubric and work for any role. Adding a new role only requires adding questions tagged with that role to `data/questions.json` — the UI dropdown updates automatically.

---

## Repo layout

```
app/app.py              Streamlit web interface
chat_cli.py             terminal interface for backend testing
src/
  llm.py                OpenAI client, retries, backoff, Whisper transcription
  rubric_check.py       rubric check prompt, JSON schema validation
  tracker.py            slot tracker (best status per question, never degrades)
  dialogue_manager.py   state machine, 5 transition rules
  scoring.py            scoring, adaptive difficulty, question selection
  reply.py              reply prompts, scorecard feedback, per-question feedback
  interview.py          start_interview() and run_turn()
data/
  questions.json        88 questions tagged by type, role, topic, difficulty
  rubrics.json          4 rubrics with slot definitions
docs/
  data_format.md        data format reference
```

---

## Models and prompting

All LLM calls use prompting only — no fine-tuning. The rubric check runs at temperature 0 for consistency. The reply generator runs at temperature 0.5 for natural variation. Optional few-shot examples load from `data/few_shot.json` if the file exists.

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

- Core pipeline: rubric check, tracker, dialogue manager, scoring, reply generator.
- Streamlit UI with live side panel, voice input (Whisper), and end-of-interview scorecard with per-question feedback and evidence quotes.
- Terminal CLI for backend testing.
- 88 questions across 5 roles and 4 rubrics.
- Adaptive difficulty, topic avoidance, and no-repeat question selection.
- Job description context passed into rubric check and reply prompts.

**To do**

1. **Data** — `data/few_shot.json` (one strong/mediocre/weak example per rubric) and `data/test_answers.json` (100–200 labeled answers with expected slot statuses and scores).
2. **Evaluation** — run the comparison on the human-labeled dataset and report results.

---

## LLM use log

Claude (Anthropic) was used for stress testing the backend, building the Streamlit interface, and drafting documentation.

OpenAI ChatGPT (Codex) assisted with interview flow, UI updates, evidence validation, feedback batching, evaluation tooling, and offline tests.
