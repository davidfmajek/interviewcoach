"""Streamlit web interface for InterviewCoach.

Run from the repo root:
    streamlit run app/app.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import streamlit as st
from src.interview import get_panel, start_interview, run_turn
from src.scoring import question_limit
from src.reply import build_scorecard
from src import llm


def _questions():
    data = Path(__file__).resolve().parent.parent / "data" / "questions.json"
    return json.loads(data.read_text(encoding="utf-8"))


def _technical_roles(questions):
    return sorted({r for q in questions if q["type"] == "technical"
                   for r in q.get("roles", []) if r != "any"})

st.set_page_config(page_title="InterviewCoach", layout="wide")

SLOT_MARKER = {"present": ":green[Present]", "partial": ":orange[Partial]", "missing": ":red[Missing]"}
DIFFICULTY_LABEL = {1: "Easy", 2: "Medium", 3: "Hard"}
STAGE_LABEL = {
    "ASK":        "Listening",
    "PROBE":      "Following up",
    "HINT":       "Giving hint",
    "TRANSITION": "Moving on",
    "CLOSING":    "Complete",
}


ROLE_DESCRIPTIONS = {
    "software engineer":        "Algorithms, data structures, system design, and databases.",
    "product manager":          "Product judgment, prioritization, metrics, and tradeoffs.",
    "machine learning engineer": "ML fundamentals, model evaluation, and production systems.",
    "cybersecurity engineer":   "Threat modeling, cryptography, web security, and incident response.",
    "data engineer":            "Pipelines, streaming, schema design, and data quality.",
}


def _pretty(name: str) -> str:
    """'problem_framing' -> 'Problem Framing'"""
    return name.replace("_", " ").title()


def _score_label(score: int) -> str:
    if score >= 75:
        return "Strong"
    if score >= 50:
        return "Fair"
    return "Needs work"


def _reset():
    for key in list(st.session_state.keys()):
        del st.session_state[key]


# ---------------------------------------------------------------------------
# Setup screen
# ---------------------------------------------------------------------------
if "started" not in st.session_state:
    st.title("InterviewCoach")
    st.write("Practice behavioral and technical interviews with rubric-based feedback.")
    st.divider()

    questions = _questions()
    col_a, col_b = st.columns(2)
    with col_a:
        interview_type = st.radio(
            "Interview type", ["behavioral", "technical", "mixed"], horizontal=True
        )
        role = st.selectbox("Role", _technical_roles(questions), key="role_select")
        if interview_type == "behavioral":
            st.caption("Behavioral questions are general and work for any role.")
        else:
            if interview_type == "mixed":
                st.caption("Behavioral and technical questions alternate, starting with behavioral.")
            st.caption(ROLE_DESCRIPTIONS.get(role, "Questions are selected based on role."))
    with col_b:
        limit = min(10, question_limit(questions, interview_type, role))
        minimum = 2 if interview_type == "mixed" else 1
        if limit < minimum:
            st.warning("Too few questions for this selection.")
            st.stop()
        if limit == minimum:
            n_questions = limit
            st.caption(f"Number of questions — {limit}")
        else:
            n_questions = st.slider("Number of questions", minimum, limit, min(5, limit))
        job_desc = st.text_area("Job description (optional)", height=100)

    st.caption("Each criterion earns full, half or zero credit. Scores round down. "
               "Two consecutive scores of 75 or higher raise the difficulty. "
               "Skipping keeps any credit already earned.")
    submitted = st.button("Start Interview", type="primary", use_container_width=True)

    if submitted:
        try:
            state, first_message = start_interview(
                role.strip(), interview_type, job_desc.strip() or None, n_questions
            )
        except ValueError as e:
            st.error(str(e))
            st.stop()

        st.session_state.started = True
        st.session_state.interview_state = state
        st.session_state.messages = [{"role": "assistant", "content": first_message}]
        st.session_state.current_question = state["question"]["text"]
        st.session_state.panel = get_panel(state)
        st.session_state.scorecard = None
        st.rerun()

# ---------------------------------------------------------------------------
# Interview screen
# ---------------------------------------------------------------------------
else:
    col_chat, col_panel = st.columns([3, 1], gap="large")

    with col_chat:
        state = st.session_state.interview_state
        itype = state["interview_type"]
        role = state["role"].title()
        subtitle = "Behavioral Interview" if itype == "behavioral" else f"{role} — {itype.title()} Interview"
        st.header(f"InterviewCoach — {subtitle}")

        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                st.write(msg["content"])

        done = state.get("done", False)

        if not done:
            left, right = st.columns(2)
            skip = left.button("Skip question")
            if right.button("End interview"):
                if not state["results"]:
                    _reset()
                else:
                    state["done"] = True
                    state["stage"] = "CLOSING"
                    st.session_state.panel = None
                    st.session_state.scorecard = build_scorecard(state)
                    st.session_state.messages.append(
                        {"role": "assistant", "content": st.session_state.scorecard["feedback"]}
                    )
                st.rerun()
            st.caption("Ending early scores only completed questions and discards the current one.")
            voice_mode = st.toggle("Voice input", key="voice_mode")
            answer = None

            if skip:
                answer = "skip"
            elif voice_mode:
                audio = st.audio_input("Click the mic to record your answer")
                if audio is not None:
                    audio_bytes = audio.read()
                    if audio_bytes != st.session_state.get("_last_audio"):
                        st.session_state._last_audio = audio_bytes
                        with st.spinner("Transcribing..."):
                            try:
                                answer = llm.transcribe(audio_bytes)
                            except llm.LLMError:
                                st.error("Transcription unavailable. Try typing your answer.")
            else:
                st.session_state.pop("_last_audio", None)
                answer = st.chat_input("Your answer, or type 'skip' to move on")

            if answer:
                display = answer
                st.session_state.messages.append({"role": "user", "content": display})
                with st.spinner("Evaluating your answer..."):
                    out = run_turn(st.session_state.interview_state, answer)
                st.session_state.interview_state = out["state"]
                new_panel = out["panel"]
                st.session_state.panel = new_panel
                st.session_state.current_question = out["state"]["question"]["text"]
                st.session_state.messages.append(
                    {"role": "assistant", "content": out["reply"]}
                )
                if out["done"]:
                    st.session_state.scorecard = out["scorecard"]
                st.rerun()
        else:
            st.button("Start new interview", on_click=_reset, type="primary")

    # -----------------------------------------------------------------------
    # Side panel
    # -----------------------------------------------------------------------
    with col_panel:
        panel = st.session_state.panel
        done = st.session_state.interview_state.get("done", False)

        if panel:
            # Progress bar
            progress = panel["question_number"] / panel["n_questions"]
            st.progress(progress, text=f"Question {panel['question_number']} of {panel['n_questions']}")

            # Difficulty + stage
            st.markdown(
                f"**Difficulty:** {DIFFICULTY_LABEL[panel['difficulty']]}  \n"
                f"**Stage:** {STAGE_LABEL.get(panel['stage'], panel['stage'])}"
            )

            # Follow-up count
            fu_used = panel["probes_used"]
            fu_limit = panel["probe_limit"]
            st.caption(f"Follow-ups used: {fu_used} of {fu_limit}")

            st.divider()

            display_slots = panel["slots"]
            st.subheader("Rubric")
            for slot, status in display_slots.items():
                st.write(f"{SLOT_MARKER[status]}  {_pretty(slot)}")

            # Current question for reference
            if not done and "current_question" in st.session_state:
                st.divider()
                st.caption("Current question")
                st.markdown(f"*{st.session_state.current_question}*")

        # Scorecard
        scorecard = st.session_state.get("scorecard")
        if scorecard:
            st.divider()
            overall = scorecard["overall_score"]
            st.metric("Overall score", f"{overall} / 100")
            color = "green" if overall >= 75 else "orange" if overall >= 50 else "red"
            st.markdown(f":{color}[{_score_label(overall)}]")
            st.progress(overall / 100)

            st.subheader("Per question")
            for i, q in enumerate(scorecard["per_question"], 1):
                n_fu = q["probes_used"]
                label = (
                    f"Q{i} — {q['score']}/100  "
                    f"({DIFFICULTY_LABEL[q['difficulty']]}, "
                    f"{_score_label(q['score'])}, "
                    f"{n_fu} follow-up{'s' if n_fu != 1 else ''})"
                )
                with st.expander(label):
                    if q.get("question_text"):
                        st.caption(q["question_text"])
                    for slot, status in q["slots"].items():
                        evidence = q.get("evidence", {}).get(slot, "")
                        if evidence:
                            st.write(f"{SLOT_MARKER[status]}  **{_pretty(slot)}** — _{evidence}_")
                        else:
                            st.write(f"{SLOT_MARKER[status]}  **{_pretty(slot)}**")
                    if q.get("feedback"):
                        st.write(q["feedback"])

            st.download_button("Download scorecard", json.dumps(scorecard, indent=2),
                               "interview-scorecard.json", "application/json")

