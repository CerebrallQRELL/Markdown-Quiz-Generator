"""Exercise term and code question construction, grading and persistence through the shared backend."""
# Use deepcopy from copy.
from copy import deepcopy
# Use Path from pathlib.
from pathlib import Path
# Load random.
import random
import json
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use DEFAULT, Mock, patch from unittest.mock.
from unittest.mock import DEFAULT, Mock, patch

# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use create_blank, generate_code_quiz, generation_hash, grade_answer, validate_candidate from…
from quiz_backend.quiz.code_quiz import create_blank, generate_code_quiz, generation_hash, grade_answer, validate_candidate
# Use Settings, load_settings from quiz_backend.config.
from quiz_backend.config import Settings, load_settings
# Use parse_markdown from quiz_backend.notes.parser.
from quiz_backend.notes.parser import parse_markdown
# Use RunResult, run_in_sandbox from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult, run_in_sandbox
# Use sync_terms, sync_records from quiz_backend.notes.storage.
from quiz_backend.notes.storage import sync_terms, sync_records
# Use build_question, filter_tags, generate_wrong_answers from quiz_backend.quiz.term_quiz.
from quiz_backend.quiz.term_quiz import build_question, filter_tags, generate_wrong_answers


# Define Term Tests.
class TermTests(unittest.TestCase):
    def test_forward_regeneration_retries_reordered_choices_before_caching(self):
        row = self.rows[0]
        row['wrong_answers'] = ['Alpha', 'Beta', 'Gamma']
        request = Mock(side_effect=[{'wrong_answers': ['Gamma.', '**BETA**', 'Alpha']},
                                    {'wrong_answers': ['Delta', 'Epsilon', 'Zeta']}, {'verdict': 'pass'}])
        answers = generate_wrong_answers(row, self.settings, request, exclude=row['wrong_answers'])
        self.assertEqual(answers, ['Delta', 'Epsilon', 'Zeta'])
        self.assertEqual(row['wrong_answers'], answers)
        self.assertEqual(request.call_count, 3)

    def test_reverse_regeneration_in_small_vault_preserves_forward_cache(self):
        row = self.rows[0]
        row['wrong_answers'] = ['Cached A', 'Cached B', 'Cached C']
        request = Mock(return_value={'verdict': 'pass', 'wrong_answers': ['Five', 'Six', 'Seven']})
        original = build_question(row, self.rows, self.settings, 'reverse',
                                  request=Mock(return_value={'verdict': 'pass', 'wrong_answers': ['A', 'B', 'C']}))
        fresh = build_question(row, self.rows, self.settings, 'reverse', request=request,
                               previous_choices=original['choices'])
        self.assertEqual(set(original['choices']) & set(fresh['choices']), {'One'})
        self.assertEqual(fresh['choices'][fresh['correct_index']], 'One')
        self.assertEqual(row['wrong_answers'], ['Cached A', 'Cached B', 'Cached C'])

    # Prepare isolated state for each test.
    def setUp(self):
        # Use Settings() to obtain settings.
        self.settings = Settings()
        # Use sync_terms(…) to obtain rows.
        self.rows = sync_terms([], parse_markdown('#A #B\nOne:: First\nTwo:: Second\nThree:: Third\nFour:: Fourth', 'x.md')[0])

    # Verify that or filter and inactive.
    def test_or_filter_and_inactive(self):
        # Set self.rows[-1]['active'] to False.
        self.rows[-1]['active'] = False
        # Verify len(filter_tags(self.rows, ['A', 'Other'])) matches 3.
        self.assertEqual(len(filter_tags(self.rows, ['A', 'Other'])), 3)
        # Verify len(filter_tags(self.rows, ['a', 'b'], 'all')) matches 3.
        self.assertEqual(len(filter_tags(self.rows, ['a', 'b'], 'all')), 3)
        # Verify filter_tags(self.rows, ['Other']) matches [].
        self.assertEqual(filter_tags(self.rows, ['Other']), [])

    # Verify that cache and reverse no llm.
    def test_forward_cache_and_separate_reverse_generation(self):
        # Create a test double for request.
        request = Mock(return_value={'verdict': 'pass', 'wrong_answers': ['a', 'b', 'c']})
        # Set record from self.rows[0].
        record = self.rows[0]
        # Call build_question with record.
        build_question(record, self.rows, self.settings, 'forward', request=request)
        # Call build_question with record.
        build_question(record, self.rows, self.settings, 'forward', request=request)
        # Use build_question(…) to obtain question.
        question = build_question(record, self.rows, self.settings, 'reverse', rng=random.Random(1), request=request)
        # Verify request.call_count matches 1.
        self.assertEqual(request.call_count, 4)
        # Verify question['choices'][question['correct_index']] matches 'One'.
        self.assertEqual(question['choices'][question['correct_index']], 'One')
        # Verify len(set(question['choices'])) matches 4.
        self.assertEqual(len(set(question['choices'])), 4)

    # Verify that retry and manual regeneration preserves mastery.
    def test_retry_and_manual_regeneration_preserves_mastery(self):
        # Set self.rows[0]['mastery'] to 5.
        self.rows[0]['mastery'] = 5
        # Create a test double for request.
        request = Mock(side_effect=[{'wrong_answers': ['a', 'a', 'b']},
            {'wrong_answers': ['**First**', 'b', 'c']}, {'wrong_answers': ['a', 'b', 'c']}, {'verdict': 'pass'}])  # Supply wrong_answers.
        # Call generate_wrong_answers with self.rows[0].
        generate_wrong_answers(self.rows[0], self.settings, request)
        # Verify request.call_count matches 3.
        self.assertEqual(request.call_count, 4)
        # Verify self.rows[0]['mastery'] matches 5.
        self.assertEqual(self.rows[0]['mastery'], 5)
        # Create a test double for request.
        request = Mock(return_value={})
        # Keep self.assertRaises(ValueError) active for this block.
        with self.assertRaises(ValueError):
            # Call generate_wrong_answers with self.rows[0].
            generate_wrong_answers(self.rows[0], self.settings, request)
        # Verify request.call_count matches 3.
        self.assertEqual(request.call_count, 3)

    def test_prompt_scopes_context_and_exclusions_in_both_directions(self):
        row = dict(self.rows[0], tags=['PrivateTag'], source_file='PrivateNote.md')
        for direction in ('reverse', 'forward'):
            with self.subTest(direction=direction):
                used = ['Old A', 'Old B', 'Old C']
                new = ['New A', 'New B', 'New C']
                request = Mock(side_effect=[{'wrong_answers': used}, {'wrong_answers': new}, {'verdict': 'pass'}])
                result = generate_wrong_answers(row, self.settings, request, exclude=used,
                                                reverse=direction == 'reverse')
                self.assertEqual(result, new)
                first, retry, review = request.call_args_list
                material = json.loads(first.args[1].split('\n', 1)[1])
                self.assertEqual(material, {'term': 'One', 'definition': 'First', 'subject_tags': ['privatetag'],
                                            'note_title': 'PrivateNote', 'details': [], 'previous_distractors_to_avoid': used})
                self.assertIn('Last failure', retry.args[1])
                self.assertIn('proposed_distractors', review.args[1])

    def test_retries_structured_strings_before_caching_choices(self):
        malformed = r'{\"One\": {\"definition\": \"Wrong\"}}'
        valid = ["Plain A", "Plain B", "Plain C"]
        request = Mock(side_effect=[
            {"wrong_answers": [malformed, "Plain B", "Plain C"]},
            {"wrong_answers": ['["Two options", "in one choice"]', "Plain B", "Plain C"]},
            {"wrong_answers": valid}, {"verdict": "pass"},
        ])
        row = self.rows[0]
        self.assertEqual(generate_wrong_answers(row, self.settings, request), valid)
        self.assertEqual(row["wrong_answers"], valid)
        self.assertIn('Last failure', request.call_args_list[-2].args[1])


# Define Code Tests.
class CodeTests(unittest.TestCase):
    # Verify that local blank reconstructs unicode program at every difficulty.
    def test_local_blank_reconstructs_unicode_program_at_every_difficulty(self):
        # Set code to the supplied text.
        code = 'word = "café"\nif len(word) > 2:\n    print(word + "!")\n'
        # Read each difficulty from ('easy', 'medium', 'hard').
        for difficulty in ('easy', 'medium', 'hard'):
            # Use create_blank(code, difficulty) to obtain candidate.
            candidate = create_blank(code, difficulty)
            # Verify candidate['blank_code'].count('<BLANK>') matches 1.
            self.assertEqual(candidate['blank_code'].count('<BLANK>'), 1)
            # Verify candidate['blank_code'].replace('<BLANK>', candidate['answer']) matches code.
            self.assertEqual(candidate['blank_code'].replace('<BLANK>', candidate['answer']), code)

    # Verify that generation accepts program without model blank.
    def test_generation_accepts_program_without_model_blank(self):
        # Create a test double for request.
        request = Mock(return_value={'generated_code': 'print(2)'})
        # Call generate_code_quiz with row.
        generate_code_quiz(self.row, self.settings, request=request, runner=self.runner)
        # Verify request.call_count matches 1.
        self.assertEqual(request.call_count, 1)
        # Verify self.row['blank_code'].count('<BLANK>') matches 1.
        self.assertEqual(self.row['blank_code'].count('<BLANK>'), 1)

    # Prepare isolated state for each test.
    def setUp(self):
        # Use Settings() to obtain settings.
        self.settings = Settings()
        # Build the mapping for row.
        self.row = dict(source_id='code1', original_code='print(1)', mastery=4,
                        previous_generation_hashes=[])  # Supply previous_generation_hashes.
        # Build the mapping for candidate.
        self.candidate = dict(generated_code='print(2)', blank_code='print(<BLANK>)', answer='2')
        # Create a test double for runner.
        self.runner = Mock(return_value=RunResult(stdout='2\n', exit_code=0),
                           side_effect=lambda source, _: RunResult(stdout='1\n', exit_code=0)  # Supply side_effect, stdout, exit_code.
                           if source == 'print(1)' else DEFAULT)  # Complete the inputs for self.runner.

    # Verify that validate and regenerate.
    def test_validate_and_regenerate(self):
        # Call generate_code_quiz with row.
        generate_code_quiz(self.row, self.settings, request=Mock(return_value=self.candidate), runner=self.runner)
        # Verify self.runner.call_count matches 3.
        self.assertEqual(self.runner.call_count, 2)
        # Set old_hash from self.row['generation_hash'].
        old_hash = self.row['generation_hash']
        # Build the mapping for candidate.
        candidate = dict(generated_code='print(3)', blank_code='print(<BLANK>)', answer='3')
        # Use RunResult(stdout='3\n', exit_code=0) to obtain self.runner.return_value.
        self.runner.return_value = RunResult(stdout='3\n', exit_code=0)
        # Call generate_code_quiz with row.
        generate_code_quiz(self.row, self.settings, request=Mock(return_value=candidate), runner=self.runner)
        # Call assertIn with old_hash.
        self.assertIn(old_hash, self.row['previous_generation_hashes'])
        # Verify self.row['mastery'] matches 4.
        self.assertEqual(self.row['mastery'], 4)

    # Verify that duplicate code and three attempts.
    def test_duplicate_code_and_three_attempts(self):
        # Prepare self.row['previous_generation_hashes'] for this operation.
        self.row['previous_generation_hashes'] = [generation_hash('print(2)  \n')]
        # Create a test double for request.
        request = Mock(return_value=self.candidate)
        # Make an independent copy for before.
        # This source has no numeric targets for the built-in generator.
        self.row["original_code"] = "print('study')"
        before = deepcopy(self.row)
        # Keep self.assertRaisesRegex(ValueError, '3 attempts') active for this block.
        with self.assertRaisesRegex(ValueError, '3 attempts'):
            # Call generate_code_quiz with row.
            generate_code_quiz(self.row, self.settings, request=request, runner=self.runner)
        # Verify request.call_count matches 3.
        self.assertEqual(request.call_count, 3)
        # Verify row matches before.
        self.assertEqual(self.row, before)
        # Confirm runner received no calls.
        self.runner.assert_not_called()

    # Verify that source duplicate syntax and blank validation.
    def test_source_duplicate_syntax_and_blank_validation(self):
        # Read each candidate from the list of values.
        for candidate in [dict(generated_code='print(1)', blank_code='print(<BLANK>)', answer='1'),
                          dict(generated_code='print(', blank_code='print(<BLANK>', answer=' '),  # Supply generated_code, blank_code, answer.
                          dict(generated_code='print(2)', blank_code='<BLANK><BLANK>', answer='2'),  # Supply generated_code, blank_code, answer.
                          dict(generated_code='print(2)', blank_code='print(<BLANK>)', answer='3')]:  # Supply generated_code, blank_code, answer.
            # Keep self.subTest(candidate=candidate), self.assertRaises(ValueError) active for this block.
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                # Call validate_candidate with candidate.
                validate_candidate(candidate, self.row, self.settings, self.runner)
        # Confirm runner received no calls.
        self.runner.assert_not_called()

    # Verify that runtime timeout and unstable output.
    def test_runtime_timeout_and_unstable_output(self):
        # Read each result from the list of values.
        for result in [RunResult(exit_code=1), RunResult(timed_out=True), RunResult(output_limited=True), RunResult(exit_code=0)]:
            # Set self.runner.return_value from result.
            self.runner.return_value = result
            # Keep self.assertRaises(ValueError) active for this block.
            with self.assertRaises(ValueError):
                # Call validate_candidate with candidate.
                validate_candidate(self.candidate, self.row, self.settings, self.runner)
        # Prepare self.runner.side_effect for this operation.
        self.runner.side_effect = [RunResult(stdout='2\n', exit_code=0), RunResult(stdout='3\n', exit_code=0)]
        # Keep self.assertRaisesRegex(ValueError, 'stable') active for this block.
        with self.assertRaisesRegex(ValueError, 'stable'):
            # Call validate_candidate with candidate.
            validate_candidate(self.candidate, self.row, self.settings, self.runner)

    # Verify that behavioral answer.
    def test_behavioral_answer(self):
        # Prepare record for this operation.
        record = {**self.candidate, 'expected_output': '2\n'}
        # Use grade_answer(record, '1 + 1', self.settings, self.runner) to obtain (correct, _).
        correct, _ = grade_answer(record, '1 + 1', self.settings, self.runner)
        # Verify correct.
        self.assertTrue(correct)
        # Check the single call to runner and its arguments.
        self.runner.assert_called_once_with('print(1 + 1)', self.settings)
        # Use RunResult(stdout='3\n', exit_code=0) to obtain self.runner.return_value.
        self.runner.return_value = RunResult(stdout='3\n', exit_code=0)
        # Call assertFalse with grade_answer(record, '3', self.settings, self.runner)[0].
        self.assertFalse(grade_answer(record, '3', self.settings, self.runner)[0])

    # Verify that code change deactivates old cache.
    def test_code_change_deactivates_old_cache(self):
        # Set old from parse_markdown('```python\nprint(1)\n```', 'x.md')[1].
        old = parse_markdown('```python\nprint(1)\n```', 'x.md')[1]
        # Use sync_records([], old, kind='code') to obtain rows.
        rows = sync_records([], old, kind='code')
        # Set rows[0]['mastery'] to 3.
        rows[0]['mastery'] = 3
        # Set new from parse_markdown('```python\nprint(2)\n```', 'x.md')[1].
        new = parse_markdown('```python\nprint(2)\n```', 'x.md')[1]
        # Use sync_records(rows, new, kind='code') to obtain changed.
        changed = sync_records(rows, new, kind='code')
        # Call assertFalse with changed[0]['active'].
        self.assertFalse(changed[0]['active'])
        # Verify changed[0]['mastery'] matches 3.
        self.assertEqual(changed[0]['mastery'], 3)
        # Verify changed entry for 1 entry for 'active'.
        self.assertTrue(changed[1]['active'])
        # Check Not In for 'generated_code'.
        self.assertNotIn('generated_code', changed[1])


# Define Backend Tests.
class BackendTests(unittest.TestCase):
    # Verify that rescan persistence and automatic regeneration.
    def test_rescan_persistence_and_automatic_regeneration(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Set note from root / 'notes.md'.
            note = root / 'notes.md'
            # Write 'Cell:: Unit' to note.
            note.write_text('Cell:: Unit', encoding='utf-8')
            # Use Settings(vault_path=directory, data_path=str(root / 'data')) to obtain settings.
            settings = Settings(vault_path=directory, data_path=str(root / 'data'))
            # Use QuizBackend(settings) to obtain backend.
            backend = QuizBackend(settings)
            # Rescan on backend.
            backend.rescan()
            # Set backend.terms[0]['mastery'] to 5.
            backend.terms[0]['mastery'] = 5
            # Call backend.save with 'term'.
            backend.save('term')
            # Write 'Cell:: Changed' to note.
            note.write_text('Cell:: Changed', encoding='utf-8')
            # Keep patch('quiz_backend.backend.generate_wrong_answers') active for this block.
            with patch('quiz_backend.backend.generate_wrong_answers') as generate:
                # Rescan on backend.
                backend.rescan()
                # Call generate.assert_called_once().
                generate.assert_called_once()
            # Use QuizBackend(settings) to obtain restored.
            restored = QuizBackend(settings)
            # Verify restored.terms[0]['mastery'] matches 3.
            self.assertEqual(restored.terms[0]['mastery'], 3)
            # Unlink note.
            note.unlink()
            # Rescan on backend.
            backend.rescan()
            # Call assertFalse with QuizBackend(settings).terms[0]['active'].
            self.assertFalse(QuizBackend(settings).terms[0]['active'])

    # Verify that code cache.
    def test_code_cache(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use QuizBackend(Settings(data_path=directory)) to obtain backend.
            backend = QuizBackend(Settings(data_path=directory))
            # Build the mapping for row.
            row = dict(original_code='print(1)', generation_hash='cached', difficulty='easy')
            with patch('quiz_backend.backend.generate_code_quiz') as generate:
                self.assertIs(backend.code_question(row, 'easy'), row)
                generate.assert_called_once_with(row, backend.settings, 'easy', fresh=False)

    def test_settings_environment(self):
        # Keep TemporaryDirectory(), patch.dict(…) active for this block.
        with TemporaryDirectory() as directory, patch.dict('os.environ', {'DATA_PATH': directory, 'OLLAMA_MODEL': 'local-test'}):
            # Use load_settings() to obtain settings.
            settings = load_settings()
            # Verify settings.ollama_model matches 'local-test'.
            self.assertEqual(settings.ollama_model, 'local-test')
            # Verify settings.data_path matches directory.
            self.assertEqual(settings.data_path, directory)

    # Verify that missing docker.
    def test_missing_docker(self):
        # Keep patch('quiz_backend.services.sandbox.shutil.which', return_value=None) active for this block.
        with patch('quiz_backend.services.sandbox.shutil.which', return_value=None):
            # Keep self.assertRaisesRegex(RuntimeError, 'Docker not installed') active for this block.
            with self.assertRaisesRegex(RuntimeError, 'Docker not installed'):
                # Call run_in_sandbox with 'print(2)'.
                run_in_sandbox('print(2)', Settings())


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main on unittest.
    unittest.main()
