import json
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from eval.compare import compare
from src import interview, llm, reply
from src.rubric_check import RubricCheckError, check_answer

ROOT = Path(__file__).resolve().parents[1]


def prediction(names, quote="answer", status="present"):
    return {"slots": {name: {"status": status, "evidence": quote} for name in names}}


class InterviewTests(unittest.TestCase):
    def test_question_limit(self):
        with self.assertRaises(ValueError):
            interview.start_interview("data engineer", "technical", n_questions=9)
        with self.assertRaises(ValueError):
            interview.start_interview("data engineer", "mixed", n_questions=1)

    @patch.object(llm, "chat", return_value="Moving on.")
    @patch.object(llm, "chat_json")
    def test_mixed(self, model, chat):
        state, _ = interview.start_interview("data engineer", "mixed", n_questions=10)
        for i in range(10):
            self.assertEqual(state["question"]["type"], "technical" if i % 2 else "behavioral")
            model.return_value = prediction(state["tracker"]["status"])
            out = interview.run_turn(state, "answer")
            if i < 2:
                self.assertEqual(state["difficulty"], 2 + i)
        self.assertTrue(out["done"])
        self.assertEqual(len(set(state["asked_ids"])), 10)
        self.assertEqual(out["scorecard"]["overall_score"], 100)

    @patch.object(llm, "chat_json")
    def test_invented_quote(self, model):
        model.return_value = prediction(["situation", "task", "action", "result"], "invented")
        with self.assertRaises(RubricCheckError):
            check_answer("Question", "answer", interview._rubric("star"))
        self.assertEqual(model.call_count, 3)

    @patch.object(llm, "chat_json", side_effect=llm.LLMError("unavailable"))
    def test_service_failure(self, model):
        state, _ = interview.start_interview("data engineer", "technical")
        before = json.dumps(state)
        self.assertIn("AI service", interview.run_turn(state, "answer")["reply"])
        self.assertEqual(json.dumps(state), before)

    @patch.object(llm, "chat", return_value="Next")
    @patch.object(llm, "chat_json")
    def test_feedback_batch(self, model, chat):
        state, _ = interview.start_interview("data engineer", "technical", n_questions=8)
        first = state["question"]["id"]
        model.return_value = {"summary": "Review your answers.", "questions": {first: "Practice."}}
        for _ in range(8):
            card = interview.run_turn(state, "skip")["scorecard"]
        model.assert_called_once()
        self.assertEqual(card["per_question"][0]["feedback"], "Practice.")
        self.assertEqual(card["overall_score"], 0)
        with patch.object(llm, "chat_json", side_effect=llm.LLMError("offline")):
            self.assertTrue(reply.build_scorecard(state)["per_question"][0]["feedback"])

    @patch.object(llm, "chat_json")
    def test_metrics(self, model):
        cases = json.loads((ROOT / "eval/example.json").read_text())
        result = prediction(cases[0]["expected_slots"], "course project")
        model.side_effect = [result, {"score": 80}, result, {"score": 100}]
        report = compare(cases[:1], 2)
        self.assertEqual(report["slot_accuracy"], 1)
        self.assertEqual(report["hybrid"]["mean_within_answer_sd"], 0)
        self.assertAlmostEqual(report["baseline"]["mean_within_answer_sd"], 200 ** 0.5)
        self.assertEqual(report["baseline"]["mean_absolute_error"], 10)

    @patch.object(llm, "chat", return_value="Next")
    @patch.object(llm, "chat_json", return_value={})
    def test_ui(self, model, chat):
        app = AppTest.from_file(str(ROOT / "app/app.py"), default_timeout=10).run()
        app.radio[0].set_value("technical")
        app.selectbox[0].select("data engineer").run()
        self.assertEqual(app.slider[0].max, 8)
        app.button[0].click().run()
        self.assertEqual(app.session_state["panel"]["question_number"], 1)
        app.button[0].click().run()
        self.assertEqual(app.session_state["panel"]["question_number"], 2)
        app.button[1].click().run()
        self.assertEqual(len(app.expander), 1)
        self.assertEqual(len(app.get("download_button")), 1)
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.title[0].value, "InterviewCoach")
