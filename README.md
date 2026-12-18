# InterviewCoach

A mock interview coach for behavioral, technical, and mixed interviews. A rule-based **dialogue manager** controls the interview — what to ask, when to probe, when to move on — while an LLM judges answers against a rubric and words the replies. Group 6, CMSC 412/612 Neurosymbolic Text Generation, UMBC.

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
- 12 examples in `data/few_shot.json`, three for each rubric.

**Remaining evaluation work**

1. **Data** — Collect `data/test_answers.json` (100–200 labeled answers with expected slot statuses and scores).
2. **Evaluation** — run the comparison on the human-labeled dataset and report results.

---

## LLM use log

Claude (Anthropic) was used for stress testing the backend, building the Streamlit interface, and drafting documentation.

OpenAI ChatGPT (Codex) assisted with interview flow, UI updates, evidence validation, feedback batching, evaluation tooling, and offline tests.

ChatGPT also consolidated the earlier milestone reports into this README and updated the status of the few-shot examples.

## Milestone documentation

The reports below describe the project at each milestone. The setup, scoring rules and current status above supersede earlier plans. The final app uses Streamlit and Python session state. The comparison tool measures individual answers. The team has no human-labeled evaluation results to report here.

### Proposal

Joey Peralta, Minasse Betru, David Majekodunmi
Group 6
CMSC612/412 Project Proposal
InterviewCoach: A Rubric-Driven Mock Interviewer

#### 1. Project Description

We're building an interview practice bot. It acts like a real interviewer, but a set of rules controls
the interview instead of the LLM. The rules decide what happens next: ask a question, probe for
more detail, give a hint, move on, or wrap up. The LLM reads the user's answers and writes the
follow-ups and feedback.
The user picks a role and interview type (behavioral, technical, or mixed), and can paste in a job
description if they want. They type their answers. If an answer leaves out something important,
like a measurable result, the bot asks about it. If the user does well on two questions in a row, the
questions get harder. At the end they get a scorecard with feedback on each answer.
What makes it neurosymbolic is the split in jobs. The LLM doesn't control the flow or the score.
It pulls structured info out of the answers and writes the text. The rules and rubrics, like the
STAR format (Situation, Task, Action, Result), pick the questions, decide when to probe, and do
the scoring. That should make it more consistent and easier to test than an interviewer that's only
an LLM.

#### 2. Data

We will need interview questions, example answers, and labels showing whether answers include
STAR elements. It will also need labels for what the bot should do next, i.e probe for more
answers, give a hint for a technical problem, or move on.
The data already exists because thousands of sample behavioral and technical interview
questions are publicly available. We would only need to create a smaller dataset of examples for
testing and evaluation.
The data would be stored in a structured format like JSON. Each example would contain the
interview role, question, difficulty, user answer, STAR elements found, score, and expected next
action.

#### 3. Proposed Method

Our system uses an LLM for language and rules for control. When the user answers a question,
the LLM checks the answer against a rubric (like STAR for behavioral questions) and returns
JSON showing which parts were covered, such as Action: yes, Result: vague. A rubric tracker
stores these results. The LLM doesn't score the answer or decide what happens next.
A rule-based dialogue manager makes those decisions. It's a state machine with states like ASK,
PROBE, HINT, and CLOSING. For example, if the Result is vague and we've used fewer than
two probes, it goes to PROBE_RESULT. If the user does well on two questions in a row, it picks
a harder question from the question bank. Because the rules are explicit, we can trace every
decision.
Once the manager picks an action, the LLM writes the interviewer's reply, and at the end it writes
feedback based on the tracked scores. We won't train any models from scratch. We'll use
prompting with structured outputs through the OpenAI API. To evaluate, we'll compare our
system against an LLM-only interviewer on score consistency and rubric coverage.

#### 4. Related Work

Google Interview Warmup allowed people to practice for their interview questions via voice
recording of their answers, along with the detection of repeated words, relevant words to the job
position, and discussion points. It is connected to our project in the sense that both of these
applications assist users in preparing their answers for interviews. The difference is that Google
did not give grades to people's answers. In our project, our bot will utilize rubrics for grading
answers, and also we will use rule-based dialogue management for determining whether to ask
additional questions, increase or decrease the difficulty level, or go to the next question.

#### 5. Team Members

David Majekodunmi: Core System
- Build the full backend pipeline: the LLM rubric check, the rubric tracker, the dialogue
manager, and the LLM reply generator
- Write the prompts and JSON output format for the rubric check and the interview’s
replies.
- Implement the scoring logic, adaptive difficulty, and question selection with no repeats
- Set up the OpenAI API calls, including error handling.
Joey Peralta: User Interface and Evaluation
- Build the interface for selecting a role and interview type, entering an optional job
description, and submitting answers
- Run evaluation comparing our system to an LLM-only interviewer on score consistency
- Lead the presentation design

Minasse Betru: Data and rubric
- Build the question bank and the rubric templates, such as STAR.
- Labeled test answers(strong, mediocre, weak) with their expected rubric results
- Help test the backend by running sample interviews and reporting bugs

#### 6. LLM Use Statement

We used Claude(Anthropic) to create the diagrams in this proposal. We described what we
wanted, such as the backend components and how they connect, and Claude generated the
drawings. We reviewed the diagrams and checked them against our diagram.

### Progress report

Joey Peralta, Minasse Betru, David Majekodunmi
Group 6
CMSC412/612 Project Progress
InterviewCoach: A Rubric-Driven Mock Interviewer

#### 1. Project Description

We're building an interview practice bot. It acts like a real interviewer, but a set of rules
controls the interview instead of the LLM. The rules decide what happens next: ask a question,
probe for more detail, give a hint, move on, or wrap up. The LLM reads the user's answers and
writes the follow-ups and feedback.
The user picks a role and interview type (behavioral, technical, or mixed), and can paste
in a job description if they want. They type their answers. If an answer leaves out something
important, like a measurable result, the bot asks about it. If the user does well on two questions
in a row, the questions get harder. At the end they get a scorecard with feedback on each answer.
What makes it neurosymbolic is the split in jobs. The LLM doesn't control the flow or the
score. It pulls structured info out of the answers and writes the text. The rules and rubrics, like
the STAR format (Situation, Task, Action, Result), pick the questions, decide when to probe, and
do the scoring. That should make it more consistent and easier to test than an interviewer that's
only an LLM.
Google Interview Warmup allowed people to practice for their interview questions via
voice recording of their answers, along with the detection of repeated words, relevant words to
the job position, and discussion points. It is connected to our project in the sense that both of
these applications assist users in preparing their answers for interviews. The difference is that
Google did not give grades to people's answers. In our project, our bot will utilize rubrics for
grading answers, and also we will use rule-based dialogue management for determining whether
to ask additional questions, increase or decrease the difficulty level, or go to the next question.
Repo Link: https://github.com/davidfmajek/interviewcoach

#### 2. Front End

On the front end, we will have the user interact with an interface like the one described
below. They would be asked a question and be prompted to give a response. Based on their
answer, they will then be asked a follow up question based on the set of rules and if a probe was
triggered.

#### 3. Back End Architecture

Our system will use a rule-based dialogue along with an LLM. The user will select an interview
type and role, and the backend will select an appropriate question from a question bank based on
input. After the user submits an answer, the LLM will take note of important information and
evaluate based on rubric. The system will then determine whether to ask a follow up question,
provide a hit or move on to a new question along with adjusting difficulty. At the end of the
interview, the system will generate a scorecard and give feedback.
The final pipeline appears in the How it works section above.

#### 4. Back End Details

Components: We could use Python with Flask or FastAPI for the backend. A JSON question
bank would store interview questions by role, type, and difficulty. The LLM would analyze
answers, while a Python rule engine would handle scoring, difficulty adjustments, and interview
progression. SQLite could store interview history and scores.
Datasets: We can collect publicly available interview questions and organize them into a
structured JSON dataset. We could start with around 50–100 questions and manually label
100–300 example answers for evaluation. The examples would include STAR components,
answer quality, and expected next actions.
Prompting: We could use few-shot prompting by providing the LLM with examples of strong
and weak interview answers. The prompt would instruct the model to extract specific
information rather than decide the score. For example, "Analyze the following interview answer.
Identify whether it includes a Situation, Task, Action, and Result. Determine whether the result is
measurable. Return the information in JSON format without assigning a score."
Models: We could use GPT-6 through the OpenAI API for answer analysis and feedback
generation. The model would be used through prompting rather than trained from scratch or
fine-tuned. This would reduce development time and eliminate the need for a large training
dataset.

#### 5. Team Members

David Majekodunmi: Core System
- Build the full backend pipeline: the LLM rubric check, the rubric tracker, the dialogue
manager, and the LLM reply generator
- Write the prompts and JSON output format for the rubric check and the interview’s
replies.
- Implement the scoring logic, adaptive difficulty, and question selection with no repeats
- Set up the OpenAI API calls, including error handling.
Joey Peralta: User Interface and Evaluation
- Build the interface for selecting a role and interview type, entering an optional job
description, and submitting answers
- Run evaluation comparing our system to an LLM-only interviewer on score consistency
- Lead the presentation design
Minasse Betru: Data and rubric
- Build the question bank and the rubric templates, such as STAR.

- Labeled test answers(strong, mediocre, weak) with their expected rubric results
- Help test the backend by running sample interviews and reporting bugs

#### 6. LLM Use Statement

Used ChatGPT to generate diagram of backend pipeline

### Demo supplement

InterviewCoach
A Rubric-Driven Mock Interviewer
CMSC 412/612 Neurosymbolic Text Generation, UMBC
David Majekodunmi, Joey Peralta, Minasse Betru
Group 6
Milestone 3 supplement (demo track)

#### Title

InterviewCoach is an interactive practice tool for behavioral and technical job interviews. It
asks a question, checks the answer against a rubric (STAR for behavioral questions), asks followups about whatever is missing, adapts the difficulty to how you are doing, and ends with a
scorecard and written feedback. A rule-based dialogue manager controls the interview, while an
LLM only judges which rubric parts an answer covers and words the follow-ups and feedback.

#### Repository

https://github.com/davidfmajek/interviewcoach
The repository README contains the information from our Milestone 2 report (project
description, front end, back end architecture and details, team, and LLM use) together with setup
and run instructions

#### System Diagram (1 of 2): architecture

1. The UI sends the user's answer to run_turn(); check_answer() asks the LLM to label
every slot of the question's rubric as present/partial/missing with quoted evidence (JSON,
schema-validated, retried up to 3 times, temperature 0).
2. process_answer() merges the labels into the rubric tracker, and the rule-based dialogue
manager chooses the next action; scoring code computes the score and the next difficulty
when a question ends.
3. On a transition, select_question() picks the next question from the bank (no repeats,
nearest difficulty, different topic when possible).
4. generate_reply() has the LLM write a probe, hint, or feedback; the next question text is
appended verbatim from the bank. If the LLM fails, a template reply is used. The reply
and the side-panel data go back to the UI. At the end, build_scorecard() adds LLMwritten feedback to a scorecard computed in code. 

#### System Diagram (2 of 2): dialogue manager state machine

Rules, applied in order after each answer:
1. User typed skip / pass / next: move on.

2. Every slot is present: move on

3. Two follow-ups already used: move on
4. The last follow-up did not improve its slot: HINT on that slot
5. Otherwise, PROBE the first missing slot, then any partial slot. "Move on" is
TRANSITION, or CLOSING after the last question. A hint counts as a follow-up, so a
question gets at most two. Score per question = 100 × mean of slot values (present 1,
partial 0.5, missing 0); difficulty (1–3) goes up at a score of 75 or more and down below
50.

#### Team Members

David Majekodunmi: core system
Completed: repository setup; OpenAI client with retries and error handling; rubric-check prompt
with JSON schema validation; rubric tracker; rule-based dialogue manager; scoring, adaptive
difficulty, and question selection with no repeats; reply generator and scorecard feedback; the
start_interview / run_turn interface; terminal chat for testing; data format document; README.
Also built the Streamlit web interface (originally planned as Joey's part) and the question bank of
88 questions across five roles with four rubrics (STAR, technical, product, security), originally
planned as Minasse's part. Validated and tuned the prompts against the real model (gpt-6-luna),
including fixes for rubric-check strictness, reply encoding, and skip feedback.
Expected: unit tests; help with evaluation; record the demo video.
Joey Peralta: user interface and evaluation
Expected: Build an LLM-only baseline interviewer for comparison; run the evaluation (score
consistency across repeated runs, rubric coverage, question repeats); write up the evaluation
results; polish the interface if time allows.
Minasse Betru: data and rubrics
Expected: grow the question bank to 50 to 100 questions tagged by type, topic, and difficulty,
with a named public source; review the STAR and technical rubrics; write the few-shot
examples; create the labeled test answers (strong, mediocre, weak) with expected rubric results;
run sample interviews and report bugs.

#### Overall status

- Working so far: the full pipeline from answer to reply (rubric check, tracker, rule-based
dialogue manager, scoring and adaptive difficulty, reply generation and scorecard), the
Streamlit web interface with a live side panel, a terminal chat for testing, a question bank
of 88 questions across five roles, and four rubrics (STAR, technical, product, security).
The system runs end-to-end against the real model (gpt-6-luna).
- Left to do: the few-shot examples, the labeled test set (strong, mediocre and weak
answers with expected rubric results), the evaluation against an LLM-only baseline (score
consistency, rubric coverage, question repeats, rubric-check accuracy), unit tests, and
final polish.

#### LLM Use Statement

InterviewCoach itself uses an LLM. The system calls an OpenAI model (gpt-6-luna) through the
OpenAI API, by prompting only, with no training or fine-tuning. It has two jobs: labeling which
rubric slots an answer covers (present, partial, or missing, with quoted evidence), and wording
follow-up questions, hints, transition feedback, and the end-of-interview feedback. The code, not
the LLM, makes all decisions about what happens next, scoring, difficulty changes, and question
selection.
Use Claude (Anthropic) for:
- Fixes: fixing the rubric-check strictness, reply encoding, and skip feedback issues found
while testing.
- Interface: creating the Streamlit web interface

