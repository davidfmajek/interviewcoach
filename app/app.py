"""Streamlit web interface for InterviewCoach.

Run from the repo root:
    streamlit run app/app.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import streamlit as st
from src.interview import start_interview, run_turn
from src import llm


def _technical_roles() -> list[str]:
    data = Path(__file__).resolve().parent.parent / "data" / "questions.json"
    questions = json.loads(data.read_text())
    return sorted({r for q in questions if q["type"] == "technical"
                   for r in q.get("roles", []) if r != "any"})

st.set_page_config(page_title="InterviewCoach", layout="wide")

SLOT_MARKER = {"present": "+", "partial": "~", "missing": "-"}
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

    with st.form("setup"):
        col_a, col_b = st.columns(2)
        with col_a:
            interview_type = st.radio(
                "Interview type", ["behavioral", "technical"], horizontal=True
            )
            role = st.selectbox("Role", _technical_roles(), key="role_select")
            if interview_type == "behavioral":
                st.caption("Behavioral questions are general and work for any role.")
            else:
                st.caption(ROLE_DESCRIPTIONS.get(role, "Questions are selected based on role."))
        with col_b:
            n_questions = st.slider("Number of questions", min_value=1, max_value=10, value=5)
            job_desc = st.text_area("Job description (optional)", height=100)

        submitted = st.form_submit_button("Start Interview", type="primary", use_container_width=True)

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
        st.session_state.panel = None
        st.session_state.display_slots = None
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
        subtitle = "Behavioral Interview" if itype == "behavioral" else f"{role} — Technical Interview"
        st.header(f"InterviewCoach — {subtitle}")

        for msg in st.session_state.messages:
            with st.chat_message(msg["role"]):
                st.write(msg["content"])

        done = state.get("done", False)

        if not done:
            voice_mode = st.toggle("Voice input", key="voice_mode")
            answer = None

            if voice_mode:
                audio = st.audio_input("Click the mic to record your answer")
                if audio is not None:
                    audio_bytes = audio.read()
                    if audio_bytes != st.session_state.get("_last_audio"):
                        st.session_state._last_audio = audio_bytes
                        with st.spinner("Transcribing..."):
                            try:
                                answer = llm.transcribe(audio_bytes)
                            except llm.LLMError as e:
                                st.error(str(e))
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
                # Freeze rubric display on previous question's final slots during transition
                if new_panel["probes_used"] > 0 or new_panel["stage"] != "ASK":
                    st.session_state.display_slots = new_panel["slots"]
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

            # Rubric slots (hold previous question's state until first answer on new question)
            display_slots = st.session_state.get("display_slots") or panel["slots"]
            st.subheader("Rubric")
            for slot, status in display_slots.items():
                st.write(f"`{SLOT_MARKER[status]}`  {_pretty(slot)}")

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
                            st.write(f"`{SLOT_MARKER[status]}`  **{_pretty(slot)}** — _{evidence}_")
                        else:
                            st.write(f"`{SLOT_MARKER[status]}`  **{_pretty(slot)}**")
                    if q.get("feedback"):
                        st.write(q["feedback"])

            st.write(scorecard["feedback"])
