"""Compatibility checks for the consolidated parser, selection and storage paths."""
# Use deepcopy from copy.
from copy import deepcopy
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use Mock, patch from unittest.mock.
from unittest.mock import Mock, patch

from quiz_backend.quiz.distractors import store_answers
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use QuizEngine from quiz_backend.quiz.engine.
from quiz_backend.quiz.engine import QuizEngine
# Use parse_markdown from quiz_backend.notes.parser.
from quiz_backend.notes.parser import parse_markdown
# Use InvalidQuestionError, NoOutputError, coding_instance from quiz_backend.quiz.questions.
from quiz_backend.quiz.questions import InvalidQuestionError, NoOutputError, coding_instance
# Use RunResult from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult
# Use eligible, filter_questions, filter_tags from quiz_backend.quiz.selection.
from quiz_backend.quiz.selection import eligible, filter_questions, filter_tags
# Use load_records, read_json, sync_terms, write_json from quiz_backend.notes.storage.
from quiz_backend.notes.storage import load_records, read_json, sync_terms, write_json
# Use build_question from quiz_backend.quiz.term_quiz.
from quiz_backend.quiz.term_quiz import build_question


# Define Refactor Tests.
class RefactorTests(unittest.TestCase):
    # Verify that parser keeps saved ids and physical lines.
    def test_parser_keeps_saved_ids_and_physical_lines(self):
        # IDs captured from the original parser, not calculated by the new code.
        text = ('---\ntags: [quiz, Python]\n---\n**Term:** [[Cell|Unit]] #Extra\n\n'
                '**Definition:** **Living** unit\n~~~py\nprint("café")  \n~~~\n'  # Complete the inputs for text.
                '```python\nprint("café")\n```')  # Complete the inputs for text.
        # Use parse_markdown(text, 'folder/lesson.md') to obtain (terms, blocks).
        terms, blocks = parse_markdown(text, 'folder/lesson.md')
        # Verify terms[0]['source_id'] matches '3d4503187bc1d8ffe72ae5a7e02196ed81f1601c83a00c500ffba632490d6ff8'.
        self.assertEqual(terms[0]['source_id'], '3d4503187bc1d8ffe72ae5a7e02196ed81f1601c83a00c500ffba632490d6ff8')
        # Verify [row['source_id'] for row in blocks] matches the list of values.
        self.assertEqual([row['source_id'] for row in blocks], [
            '9c71888a7ca1e68519def39c2d2a9d1018387c2cf6c731f8b1f9a2fc5cd5551a',  # Complete the inputs for self.assertEqual.
            '8fe5e90330aec31522ce253a6566db09ed6a04e7081115bd325972ba449fdc0a'])  # Complete the inputs for self.assertEqual.
        # Verify terms[0]['tags'] matches ['quiz', 'Python', 'Extra'].
        self.assertEqual(terms[0]['tags'], ['quiz', 'Python', 'Extra'])
        # Verify [row['source_line'] for row in terms + blocks] matches [6, 7, 10].
        self.assertEqual([row['source_line'] for row in terms + blocks], [6, 7, 10])
        # Verify [row['occurrence'] for row in blocks] matches [1, 2].
        self.assertEqual([row['occurrence'] for row in blocks], [1, 2])
        # Verify blocks[0]['original_code'] matches 'print("café")  '.
        self.assertEqual(blocks[0]['original_code'], 'print("café")  ')
        # Verify blocks[1]['original_code'] matches 'print("café")'.
        self.assertEqual(blocks[1]['original_code'], 'print("café")')

    # Verify that old filter imports are the same functions.
    def test_old_filter_imports_are_the_same_functions(self):
        # Use questions, term_quiz from quiz_backend.quiz.
        from quiz_backend.quiz import questions, term_quiz
        # Check Is for questions matching.
        self.assertIs(questions.matching, filter_questions)
        # Check Is for questions eligible.
        self.assertIs(questions.eligible, eligible)
        # Check Is for term quiz filter tags.
        self.assertIs(term_quiz.filter_tags, filter_tags)

    # Verify that filters do not mutate saved records or request.
    def test_filters_do_not_mutate_saved_records_or_request(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use QuizBackend(Settings(data_path=directory)) to obtain backend.
            backend = QuizBackend(Settings(data_path=directory))
            # Use sync_terms(…) to obtain backend.terms.
            backend.terms = sync_terms([], parse_markdown(
                '#quiz #Python #date/2026-10-14\nA:: Alpha\n'  # Complete the inputs for backend.terms.
                '#quiz #Other #2026-10-15\nB:: Beta', 'lesson.md')[0])  # Complete the inputs for backend.terms.
            # Build the mapping for filters.
            filters = dict(tags=['#PYTHON'], exclude_tags=['Other'], date_from='2026-10-14',
                           date_to='2026-10-14', source_file='lesson.md', due_only=True)  # Supply date_to, source_file, due_only.
            # Make an independent copy for before.
            before = deepcopy((backend.terms, filters))
            # Verify [row['term'] for row in filter_questions(backend, filters)] matches ['A'].
            self.assertEqual([row['term'] for row in filter_questions(backend, filters)], ['A'])
            # Verify (backend.terms, filters) matches before.
            self.assertEqual((backend.terms, filters), before)

    # Verify that term cache can be outside reverse choice pool.
    def test_term_cache_can_be_outside_reverse_choice_pool(self):
        # Set cached from sync_terms([], parse_markdown('A:: Alpha', 'sub/lesson.md')[0])[0].
        cached = sync_terms([], parse_markdown('A:: Alpha', 'sub/lesson.md')[0])[0]
        # Prepare cached['wrong_answers'] for this operation.
        store_answers(cached, False, ['Wrong one', 'Wrong two', 'Wrong three'])
        # Set record from sync_terms([], parse_markdown('A:: Alpha', 'lesson.md')[0])[0].
        record = sync_terms([], parse_markdown('A:: Alpha', 'lesson.md')[0])[0]
        # Create a test double for request.
        request = Mock(side_effect=AssertionError('A valid cached answer must not call a model.'))
        # Use build_question(…) to obtain result.
        result = build_question(record, [record], Settings(), 'forward', request=request, cache=[cached])
        # Verify set(result['choices']) matches {'Alpha', *cached['wrong_answers']}.
        self.assertEqual(set(result['choices']), {'Alpha', *cached['wrong_answers']})
        # Confirm request received no calls.
        request.assert_not_called()
        # Verify cached['mastery'] matches 0.
        self.assertEqual(cached['mastery'], 0)

    # Verify that engine uses cache and follows each queued source.
    def test_engine_uses_cache_and_follows_each_queued_source(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Write the text to the combined value.
            (root / 'lesson.md').write_text('#quiz\nA:: Alpha\nB:: Beta\nC:: Gamma\nD:: Delta')
            # Use Settings(vault_path=directory, data_path=str(root / 'data')) to obtain settings.
            settings = Settings(vault_path=directory, data_path=str(root / 'data'))
            # Use QuizBackend(settings) to obtain backend.
            backend = QuizBackend(settings)
            # Rescan on backend.
            backend.rescan(regenerate_changed=False)
            # Read each row from backend.terms.
            for row in backend.terms:
                # Prepare row['wrong_answers'] for this operation.
                store_answers(row, False, ['Wrong one', 'Wrong two', 'Wrong three'])
            # Call backend.save with 'term'.
            backend.save('term')
            # Use QuizEngine(backend) to obtain engine.
            engine = QuizEngine(backend)
            # Keep patch(…) active for this block.
            with patch('quiz_backend.quiz.term_quiz.generate_wrong_answers', side_effect=AssertionError('Cached quiz')):
                # Use engine.start(dict(direction='forward', length='all')) to obtain state.
                state = engine.start(dict(direction='forward', length='all'))
                # Use engine.sessions[state['session_id']]['queue'].copy() to obtain queue.
                queue = engine.sessions[state['session_id']]['queue'].copy()
                # Read each identity from queue.
                for identity in queue:
                    # Verify state['question']['source_id'] matches identity.
                    self.assertEqual(state['question']['source_id'], identity)
                    # Use engine.operate('skip', dict(session_id=state['session_id'])) to obtain state.
                    state = engine.operate('skip', dict(session_id=state['session_id']))
            # Verify state entry for 'complete'.
            self.assertTrue(state['complete'])
            # Verify state['progress']['skipped'] matches 4.
            self.assertEqual(state['progress']['skipped'], 4)
            # Verify QuizEngine(QuizBackend(settings)).operate(…) matches state.
            self.assertEqual(QuizEngine(QuizBackend(settings)).operate(
                'resume', dict(session_id=state['session_id'])), state)  # Supply session_id.

    # Verify that record validation refuses to rewrite damaged data.
    def test_record_validation_refuses_to_rewrite_damaged_data(self):
        # Read each (changes, message) from the list of values.
        for changes, message in [({'term': None}, 'source fields'),
                                 ({'tags': [1]}, 'tags'),  # Supply tags.
                                 ({'history': [{'correct': 'yes'}]}, 'history'),  # Supply history, correct.
                                 ({'generation_hash': 'incomplete'}, 'incomplete')]:  # Supply generation_hash.
            # Keep self.subTest(changes=changes), TemporaryDirectory() active for this block.
            with self.subTest(changes=changes), TemporaryDirectory() as directory:
                # Set row from sync_terms([], parse_markdown('A:: Alpha', 'lesson.md')[0])[0].
                row = sync_terms([], parse_markdown('A:: Alpha', 'lesson.md')[0])[0]
                # Call row.update with changes.
                row.update(changes)
                # Set path from Path(directory) / 'terms.json'.
                path = Path(directory) / 'terms.json'
                # Call write_json with path.
                write_json(path, [row])
                # Use path.read_bytes() to obtain before.
                before = path.read_bytes()
                # Keep self.assertRaisesRegex(ValueError, message) active for this block.
                with self.assertRaisesRegex(ValueError, message):
                    # Call load_records with directory.
                    load_records(directory, 'term')
                # Verify path.read_bytes() matches before.
                self.assertEqual(path.read_bytes(), before)

    # Verify that loaded progress keeps its existing shape.
    def test_loaded_progress_keeps_its_existing_shape(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Set row from sync_terms([], parse_markdown('A:: Alpha', 'lesson.md')[0])[0].
            row = sync_terms([], parse_markdown('A:: Alpha', 'lesson.md')[0])[0]
            # Call row.update().
            row.update(mastery=5, history=[{'correct': True}], extra_legacy_field='preserve')
            # Set path from Path(directory) / 'terms.json'.
            path = Path(directory) / 'terms.json'
            # Call write_json with path.
            write_json(path, [row])
            # Verify load_records(directory, 'term') matches read_json(path).
            self.assertEqual(load_records(directory, 'term'), read_json(path))

    # Verify that silent program without blank is classified before blank creation.
    def test_silent_program_without_blank_is_classified_before_blank_creation(self):
        # Create a test double for runner.
        runner = Mock(return_value=RunResult(exit_code=0))
        # Keep self.assertRaises(NoOutputError) active for this block.
        with self.assertRaises(NoOutputError):
            # Call coding_instance with {'original_code': 'pass'}.
            coding_instance({'original_code': 'pass'}, Settings(), 'easy', runner=runner)
        # Call assertTrue with all((call.args[0] == 'pass' for call in runner.call_args_list)).
        self.assertTrue(all(call.args[0] == 'pass' for call in runner.call_args_list))

    # Verify that reconstructed solution is still checked in sandbox.
    def test_reconstructed_solution_is_still_checked_in_sandbox(self):
        # Runner.
        def runner(code, settings):
            # Return RunResult(stdout='1\n' if code == 'print(1)' else '2\n', exit_code=0).
            return RunResult(stdout='1\n' if code == 'print(1)' else '2\n', exit_code=0)
        # Build the mapping for damaged_blank.
        damaged_blank = dict(blank_code='print(<BLANK_1>)', blanks=[{'id': 'blank_1', 'marker': '<BLANK_1>'}],
                             solutions={'blank_1': '2'})  # Supply solutions, blank_1.
        # Keep patch('quiz_backend.quiz.questions.make_blanks', return_value=damaged_blank) active for this block.
        with patch('quiz_backend.quiz.questions.make_blanks', return_value=damaged_blank):
            # Keep self.assertRaisesRegex(InvalidQuestionError, 'different output') active for this block.
            with self.assertRaisesRegex(InvalidQuestionError, 'different output'):
                # Call coding_instance with {'original_code': 'print(1)'}.
                coding_instance({'original_code': 'print(1)'}, Settings(), 'easy', runner=runner)


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main on unittest.
    unittest.main()
