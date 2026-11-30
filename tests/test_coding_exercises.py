"""Regression checks for fill-in-the-blank coding practice."""
import unittest
from unittest.mock import Mock, patch

from quiz_backend.config import Settings
from quiz_backend.quiz.python_source import practice_source
from quiz_backend.quiz.questions import coding_instance, grade_coding, reconstruct, varied_code
from quiz_backend.services.sandbox import RunResult


class CodingExerciseTests(unittest.TestCase):
    def test_regeneration_changes_answers_on_consecutive_hard_questions(self):
        source = "def add(a, b):\n    return(a+b)\n\nprint(add(4,5))"
        runner = Mock(return_value=RunResult(stdout="9\n", exit_code=0))
        previous = ()
        for _ in range(12):
            question = coding_instance({"original_code": source}, Settings(), "hard", runner,
                                       exact_source=True, previous_answers=previous)
            answers = tuple(question["solutions"].values())
            self.assertNotEqual(answers, previous)
            self.assertEqual(reconstruct(question, question["solutions"]), source)
            previous = answers

    @patch("quiz_backend.quiz.questions.request_json", return_value={"generated_code": "import numpy"})
    def test_inline_practice_preserves_the_note_when_model_changes_logic(self, request):
        source = "\ndef add(a, b):\n    return numpy.add(a, b)\n\n\nadd(4,5)"
        runner = Mock(return_value=RunResult(stdout="", exit_code=0))
        for difficulty in ("easy", "medium", "hard"):
            question = coding_instance(
                {"original_code": f"```Python\n{source}\n```"}, Settings(), difficulty,
                runner, imports="import numpy", use_model=True, exact_source=True,
            )
            self.assertEqual(question["variation_status"], "fallback")
            self.assertTrue(question["generated_code"].startswith("import numpy\n"))
            self.assertIn("def add(", question["generated_code"])
            self.assertEqual(reconstruct(question, question["solutions"]), question["generated_code"])
            self.assertTrue(grade_coding(question, question["solutions"], Settings(), runner)["correct"])
            wrong = dict.fromkeys(question["solutions"], "0")
            self.assertFalse(grade_coding(question, wrong, Settings(), runner)["correct"])

    @patch("quiz_backend.quiz.questions.request_json", return_value={"generated_code": "score = 7\nprint(score + 2)"})
    def test_model_edit_preserves_layout_and_recalculates_answers(self, request):
        source = "total=4  # starting value\nprint(total+2)"
        variant = "score=7  # starting value\nprint(score+2)"
        runner = Mock(return_value=RunResult(stdout="9\n", exit_code=0))
        question = coding_instance({"original_code": source}, Settings(), "easy", runner,
                                   use_model=True, exact_source=True)
        self.assertEqual(reconstruct(question, question["solutions"]), variant)
        self.assertEqual(question["expected_output"], "9\n")
        self.assertEqual(len(question["solutions"]), 1)
        self.assertEqual([call.args[0] for call in runner.call_args_list], [variant, variant])

    @patch("quiz_backend.quiz.questions.request_json", return_value={"generated_code": "print(8//0)"})
    def test_failed_execution_discards_variant_and_validates_original(self, request):
        source = "print(8//2)"
        good = RunResult(stdout="4\n", exit_code=0)
        runner = Mock(side_effect=lambda code, _: RunResult(stderr="ZeroDivisionError", exit_code=1) if code == "print(8//0)" else good)
        question = coding_instance({"original_code": source}, Settings(), "medium", runner,
                                   use_model=True, exact_source=True)
        self.assertEqual(request.call_count, 3)
        self.assertEqual(question["variation_status"], "fallback")
        self.assertNotEqual(question["generated_code"], "print(8//0)")
        self.assertEqual(runner.call_args.args[0], question["generated_code"])
        self.assertEqual(question["expected_output"], "4\n")

    def test_common_margin_is_removed_from_the_exercise(self):
        source = "  a=2\n  b=3\n  print(a+b)"
        runner = Mock(return_value=RunResult(stdout="5\n", exit_code=0))
        question = coding_instance({"original_code": source}, Settings(), "easy", runner)
        self.assertEqual(question["generated_code"], "a=2\nb=3\nprint(a+b)")
        self.assertEqual(question["expected_output"], "5\n")

    def test_common_margin_preserves_relative_indentation(self):
        source = "  def add(a, b):\n      return a + b\n\n  print(add(2, 3))"
        self.assertEqual(practice_source(source), "def add(a, b):\n    return a + b\n\nprint(add(2, 3))")

    def test_inconsistent_top_level_indentation_is_rejected(self):
        with self.assertRaises(IndentationError):
            practice_source("a=2\n  print(a)")

    def test_fenced_addition_becomes_a_gradable_blank(self):
        source = "```Python\ndef add(a,b):\n    return(a+b)\n\nadd(4,5)\n```"
        runner = Mock(return_value=RunResult(stdout="9\n", exit_code=0))
        question = coding_instance({"original_code": source}, Settings(), "easy", runner)
        self.assertIn("print(add(", question["generated_code"])
        self.assertNotIn("```", question["generated_code"])
        self.assertEqual(len(question["blanks"]), 1)
        self.assertTrue(grade_coding(question, question["solutions"], Settings(), runner)["correct"])
        self.assertTrue(runner.call_args.args[0].startswith(question["generated_code"]))

    def test_offline_variation_does_not_rewrite_calls_to_rebound_names(self):
        # Set source to the supplied text.
        source = "def add(x):\n    return x + 1\nadd = print\nprint(add(2))"
        # Verify varied_code(source) matches (source, []).
        self.assertEqual(varied_code(source), (source, []))
