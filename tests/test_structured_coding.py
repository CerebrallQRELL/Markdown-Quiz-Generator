"""Model proposal, deterministic AST edits, and independent execution checks."""

# Load ast.
import ast
# Load unittest.
import unittest
# Use Mock from unittest.mock.
from unittest.mock import Mock

# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use generate_code_quiz from quiz_backend.quiz.code_quiz.
from quiz_backend.quiz.code_quiz import generate_code_quiz
# Use RunResult from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult


# Define Structured Coding Tests.
class StructuredCodingTests(unittest.TestCase):
    # Verify that model edits a published literal and runner supplies output.
    def test_model_edits_a_published_literal_and_runner_supplies_output(self):
        # Set source to 'for index in range(2):\n    print(index)'.
        source = "for index in range(2):\n    print(index)"
        # Prepare row for this operation.
        row = {"source_id": "loop", "original_code": source}
        # Prepare responses for this operation.
        responses = []

        # Model.
        def model(settings, prompt, schema):
            # Load json.
            import json

            # Decode the JSON into material.
            material = json.loads(prompt.split("Source: ", 1)[1])
            # Verify material['source'] matches source.
            self.assertEqual(material["source"], source)
            # Use next((item for item in material['targets'] if item['value'] == 2)) to obtain target.
            target = next(item for item in material["targets"] if item["value"] == 2)
            # Append target to responses.
            responses.append(target)
            # Return {'edits': [{'target': target['id'], 'value': 3}]}.
            return {"edits": [{"target": target["id"], "value": 3}]}

        # Create a test double for runner.
        runner = Mock(
            side_effect=[  # Supply side_effect.
                RunResult(stdout=output, exit_code=0)  # Supply stdout, exit_code.
                for output in ("0\n1\n2\n", "0\n1\n2\n", "0\n1\n")  # Complete the inputs for runner.
            ]
        )
        # Call generate_code_quiz with row.
        generate_code_quiz(row, Settings(), request=model, runner=runner)
        # Verify len(responses) matches 1.
        self.assertEqual(len(responses), 1)
        # Call assertIn with 'range(3)'.
        self.assertIn("range(3)", row["generated_code"])
        # Verify row['expected_output'] matches '0\n1\n2\n'.
        self.assertEqual(row["expected_output"], "0\n1\n2\n")
        # Verify runner.call_args_list[-1].args[0] matches source.
        self.assertEqual([c.args[0] for c in runner.call_args_list], [row["generated_code"]]*2)

    # Verify that unknown target stays out of runner and retries are bounded.
    def test_unknown_target_stays_out_of_runner_and_retries_are_bounded(self):
        # Prepare row for this operation.
        row = {"source_id": "greeting", "original_code": "print('hello')"}
        # Create a test double for model.
        model = Mock(return_value={"edits": [{"target": "unknown", "value": 5}]})
        # Create a test double for runner.
        runner = Mock()
        # Keep self.assertRaisesRegex(ValueError, 'unknown.*target') active for this block.
        with self.assertRaisesRegex(ValueError, "unknown.*target"):
            # Call generate_code_quiz with row.
            generate_code_quiz(row, Settings(), request=model, runner=runner)
        # Verify model.call_count matches 3.
        self.assertEqual(model.call_count, 3)
        # Confirm runner received no calls.
        runner.assert_not_called()
        # Check Not In for 'generated_code'.
        self.assertNotIn("generated_code", row)

    # Verify that cosmetic whole program is rejected before execution.
    def test_cosmetic_whole_program_is_rejected_before_execution(self):
        # Prepare row for this operation.
        row = {"source_id": "addition", "original_code": "x = 'a'\nprint(x + 'b')"}
        # Create a test double for model.
        model = Mock(return_value={"generated_code": "total = 'a'\nprint(total + 'b')"})
        # Create a test double for runner.
        runner = Mock()
        # Keep self.assertRaisesRegex(ValueError, 'meaningful') active for this block.
        with self.assertRaisesRegex(ValueError, "meaningful"):
            # Call generate_code_quiz with row.
            generate_code_quiz(row, Settings(), request=model, runner=runner)
        # Confirm runner received no calls.
        runner.assert_not_called()

    def test_meaningful_complete_program_can_preserve_observable_output(self):
        row = {"source_id": "calculation", "original_code": "print(1 + 2)"}
        model = Mock(return_value={"generated_code": "print(6 // 2)"})
        runner = Mock(return_value=RunResult(stdout="3\n", exit_code=0))
        generate_code_quiz(row, Settings(), request=model, runner=runner)
        self.assertEqual(row["generated_code"], "print(6 // 2)")
        self.assertEqual(row["expected_output"], "3\n")

    # Verify that hidden bidirectional character is rejected before runner.
    def test_hidden_bidirectional_character_is_rejected_before_runner(self):
        # Prepare row for this operation.
        row = {"source_id": "unicode", "original_code": "print('café')"}
        # Create a test double for model.
        model = Mock(return_value={"generated_code": "print('other\u202e')"})
        # Create a test double for runner.
        runner = Mock()
        # Keep self.assertRaisesRegex(ValueError, 'Unicode') active for this block.
        with self.assertRaisesRegex(ValueError, "Unicode"):
            # Call generate_code_quiz with row.
            generate_code_quiz(row, Settings(), request=model, runner=runner)
        # Confirm runner received no calls.
        runner.assert_not_called()
        # Verify ast.parse(row['original_code']).body[0].value.args[0].value matches 'café'.
        self.assertEqual(
            ast.parse(row["original_code"]).body[0].value.args[0].value, "café"  # Complete the inputs for self.assertEqual.
        )
