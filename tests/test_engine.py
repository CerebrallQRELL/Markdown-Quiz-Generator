"""Exercise session preparation, grading and queue advancement, including examples that produce no output."""
# Load ast.
import ast
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Load random.
import random
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch

from quiz_backend.quiz.distractors import store_answers
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
from quiz_backend.notes.parser import digest, normalize_code
# Use QuizEngine from quiz_backend.quiz.engine.
from quiz_backend.quiz.engine import QuizEngine
# Use questions from quiz_backend.quiz.
from quiz_backend.quiz import questions
# Use RunResult, hidden_process_options from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult, hidden_process_options


# Define Engine Tests.
class EngineTests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        # Use TemporaryDirectory() to obtain temp.
        self.temp = TemporaryDirectory()
        # Register temp cleanup for test cleanup.
        self.addCleanup(self.temp.cleanup)
        # Resolve the path for root.
        self.root = Path(self.temp.name)
        # Set note from self.root / 'lesson.md'.
        self.note = self.root / 'lesson.md'
        # Write the text to note.
        self.note.write_text('#quiz #Python #2026-10-14\nOne:: First\nTwo:: Second\nThree:: Third\nFour:: Fourth\n'
                             '```python\ndef add(x, y):\n    return x + y\nprint(add(5, 4))\n```\n'  # Complete the inputs for self.note.write_text.
                             '#Other #2026-10-15\nNotEligible:: Ignore\n#quiz\n```py\nprint(7)\n```', encoding='utf-8')  # Supply encoding.
        # Use Settings(vault_path=str(self.root), data_path=str(self.root / 'data')) to obtain settings.
        self.settings = Settings(vault_path=str(self.root), data_path=str(self.root / 'data'))
        # Use QuizBackend(self.settings) to obtain backend.
        self.backend = QuizBackend(self.settings)
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Read each row from self.backend.terms.
        for row in self.backend.terms:
            # Prepare row['wrong_answers'] for this operation.
            store_answers(row, False, ['Wrong A', 'Wrong B', 'Wrong C'])
        # Call self.backend.save with 'term'.
        self.backend.save('term')
        # Use QuizEngine(self.backend) to obtain engine.
        self.engine = QuizEngine(self.backend)
        # Use patch(…) to obtain runner.
        self.runner = patch('quiz_backend.quiz.questions.run_in_sandbox', return_value=RunResult(stdout='9\n', exit_code=0))
        # Start runner.
        self.runner.start(); self.addCleanup(self.runner.stop)

    # Start.
    def test_inline_practice_on_second_untagged_block(self):
        code = 'def add(x, y):\n    return x + y\nprint(add(4, 5))'
        self.note.write_text(f'```python\n{code}\n```\n' * 2, encoding='utf-8')
        self.backend.rescan(regenerate_changed=False)
        filters = dict(quiz_type='coding', source_file='lesson.md', code_hash=digest(code),
                       occurrence=2, length=1, tags=[], exclude_tags=[])
        state = self.engine.start(filters)
        self.assertEqual(state['question']['source_line'], 6)
        resumed = self.engine.operate('resume', {'session_id': state['session_id']})
        self.assertEqual(resumed['question']['question_id'], state['question']['question_id'])
        with patch.object(questions, 'varied_code', wraps=questions.varied_code) as vary:
            regenerated = self.engine.start({**filters, 'regenerate_code': True})
        vary.assert_called_once_with(code)
        self.assertEqual(regenerated['question']['source_line'], state['question']['source_line'])

    def start(self, **extra):
        # Return self.engine.start(dict(direction='forward', length=1, **extra)).
        return self.engine.start(dict(direction='forward', length=1, **extra))

    # Answer.
    def answer(self, state, answer_id, request='attempt'):
        # Return self.engine.operate(…).
        return self.engine.operate('answer', dict(session_id=state['session_id'], question_id=state['question']['question_id'],
                                               answer_id=answer_id, request_id=request))  # Supply answer_id, request_id.

    # Verify that silent code skipped and requested count backfilled.
    def test_silent_code_skipped_and_requested_count_backfilled(self):
        # Write the text to note.
        self.note.write_text('#quiz\n```python\nx = 1\n```\n```python\nprint(2)\n```\n```python\ny = 3\n```\n```python\nprint(4)\n```', encoding='utf-8')
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Execute.
        def execute(code, settings):
            # Return RunResult(stdout='2\n' if 'print' in code else '', exit_code=0).
            return RunResult(stdout='2\n' if 'print' in code else '', exit_code=0)
        # Keep patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=execute) active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=execute):
            # Use self.engine.start(dict(quiz_type='coding', direction='source', length=2)) to obtain state.
            state = self.engine.start(dict(quiz_type='coding', direction='source', length=2))
            # Verify state['index'] matches 0.
            self.assertEqual(state['index'], 0)
            # Verify state['total'] matches 2.
            self.assertEqual(state['total'], 2)
            # Call assertIn with 'Skipped 1'.
            self.assertIn('Skipped 1', state['notice'])
            # Skip an actual presented question; silence itself receives no mastery attempt.
            state = self.engine.operate('skip', dict(session_id=state['session_id']))
            # Verify state['index'] matches 1.
            self.assertEqual(state['index'], 1)
            # Verify state['total'] matches 2.
            self.assertEqual(state['total'], 2)
            # Call assertIn with 'Skipped 2'.
            self.assertIn('Skipped 2', state['notice'])
            # Verify state['progress']['answered'] matches 1.
            self.assertEqual(state['progress']['answered'], 1)
            # Verify self.backend.codes[0]['mastery'] matches 0.
            self.assertEqual(self.backend.codes[0]['mastery'], 0)
            # Verify self.backend.codes[2]['mastery'] matches 0.
            self.assertEqual(self.backend.codes[2]['mastery'], 0)
            # Use QuizEngine(self.backend).operate(…) to obtain resumed.
            resumed = QuizEngine(self.backend).operate('resume', dict(session_id=state['session_id']))
            # Verify resumed['notice'] matches state['notice'].
            self.assertEqual(resumed['notice'], state['notice'])

    # Verify that all silent code completes without attempt or loop.
    def test_all_silent_code_completes_without_attempt_or_loop(self):
        # Keep patch(…) active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', return_value=RunResult(exit_code=0)):
            # Read each length from (1, 'all', 'until').
            for length in (1, 'all', 'until'):
                # Use self.engine.start(dict(quiz_type='coding', direction='source', length=length)) to obtain state.
                state = self.engine.start(dict(quiz_type='coding', direction='source', length=length))
                # Verify state entry for 'complete'.
                self.assertTrue(state['complete'])
                # Verify state['progress']['answered'] matches 0.
                self.assertEqual(state['progress']['answered'], 0)
                # Call assertIn with 'Skipped 2'.
                self.assertIn('Skipped 2', state['notice'])
                # Take this branch when length != 'until'.
                if length != 'until': self.assertEqual(state['total'], 0)

    # Verify that invalid sources are skipped at start and next.
    def test_invalid_sources_are_skipped_at_start_and_next(self):
        # Write the text to note.
        self.note.write_text('#quiz\n```py\nprint(\n```\n```py\nprint(1)\n```\n```py\nraise ValueError("broken")\n```\n```py\nprint(2)\n```', encoding='utf-8')
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Execute.
        def execute(code, settings):
            # Return the values of code, RunResult.
            return RunResult(stderr='ValueError: broken', exit_code=1) if 'raise' in code else RunResult(stdout='1\n', exit_code=0)
        # Keep patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=execute) active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=execute):
            # Use self.engine.start(dict(quiz_type='coding', direction='source', length=2)) to obtain state.
            state = self.engine.start(dict(quiz_type='coding', direction='source', length=2))
            # Call assertIn with 'Skipped 1 invalid'.
            self.assertIn('Skipped 1 invalid', state['notice'])
            # Use self.engine.operate('skip', dict(session_id=state['session_id'])) to obtain state.
            state = self.engine.operate('skip', dict(session_id=state['session_id']))
            # Call assertIn with 'Skipped 2 invalid'.
            self.assertIn('Skipped 2 invalid', state['notice'])
            # Verify state['total'] matches 2.
            self.assertEqual(state['total'], 2)
            # Check Is Not None for state entry for 'question'.
            self.assertIsNotNone(state['question'])
            # Verify state['progress']['answered'] matches 1.
            self.assertEqual(state['progress']['answered'], 1)

    # Verify that all errors complete without attempts.
    def test_all_errors_complete_without_attempts(self):
        # Keep patch(…) active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', return_value=RunResult(stderr='ValueError: broken', exit_code=1)):
            # Use self.engine.start(…) to obtain state.
            state = self.engine.start(dict(quiz_type='coding', direction='source', length='until'))
            # Verify state entry for 'complete'.
            self.assertTrue(state['complete'])
            # Verify state['progress']['answered'] matches 0.
            self.assertEqual(state['progress']['answered'], 0)

    def test_fill_only_empty_blanks(self):
        state = self.engine.start(dict(quiz_type='coding', length=1, tags=['Python'], difficulty='hard'))
        question = self.engine.sessions[state['session_id']]['question']
        answers = dict.fromkeys(question['solutions'], '')
        first = next(iter(answers))
        answers[first] = '  '
        result = self.engine.operate('fill', dict(session_id=state['session_id'],
                                     question_id=question['question_id'], answers=answers))
        second = question['blanks'][1]['id']
        self.assertEqual(result['question']['draft'], {**answers, second: question['solutions'][second]})
        self.assertEqual(result['question']['attempts'], [])

    def test_inline_practice_reports_missing_import_and_can_start_without_it(self):
        source = "def add(a, b):\n    return(a+b)\n\n\nadd(4,5)"
        self.note.write_text(f"```python\n{source}\n```\n", encoding="utf-8")
        self.backend.rescan(regenerate_changed=False)
        filters = dict(quiz_type="coding", length=1, difficulty="easy", source_file="lesson.md",
                       code_hash=digest(normalize_code(source)), occurrence=1)
        missing = RunResult(stderr="ModuleNotFoundError: No module named 'numpy'\n", exit_code=1)
        with patch("quiz_backend.quiz.questions.run_in_sandbox", return_value=missing):
            failed = self.engine.start(dict(filters, python_imports="import numpy as np"))

        self.assertIn("No module named 'numpy'", failed["preparation_error"])
        self.assertFalse(failed["complete"])
        self.assertEqual(failed["progress"]["answered"], 0)
        self.assertEqual(failed["notice"], "")

        started = self.engine.start(filters)
        self.assertEqual(len(started["question"]["blanks"]), 1)
        self.assertEqual(started["preparation_error"], "")

    # Verify that input requested after start and not carried to next.
    def test_input_requested_after_start_and_not_carried_to_next(self):
        # Write the text to note.
        self.note.write_text('#quiz\n```py\nprint(input())\n```\n```py\nprint(2)\n```', encoding='utf-8')
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Execute.
        def execute(code, settings, stdin_text=''):
            # Take this branch when 'input()' in code and (not stdin_text).
            if 'input()' in code and not stdin_text:
                # Return RunResult(stderr='EOFError: EOF when reading a line', exit_code=1).
                return RunResult(stderr='EOFError: EOF when reading a line', exit_code=1)
            # Return RunResult(stdout=stdin_text or '2\n', exit_code=0).
            return RunResult(stdout=stdin_text or '2\n', exit_code=0)
        # Keep patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=execute) active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=execute):
            # Use self.engine.start(…) to obtain state.
            state = self.engine.start(dict(quiz_type='coding', direction='source', length=2, stdin_text='stale'))
            # Set q from state['question'].
            q = state['question']
            # Verify q entry for 'needs_input'.
            self.assertTrue(q['needs_input'])
            # Verify q['stdin_text'] matches ''.
            self.assertEqual(q['stdin_text'], '')
            # Use self.engine.operate(…) to obtain state.
            state = self.engine.operate('input', dict(session_id=state['session_id'], question_id=q['question_id'], stdin_text='hello\n'))
            # Call assertFalse with state['question']['needs_input'].
            self.assertFalse(state['question']['needs_input'])
            # Verify state['question']['expected_output'] matches 'hello\n'.
            self.assertEqual(state['question']['expected_output'], 'hello\n')
            # Use self.engine.operate('skip', dict(session_id=state['session_id'])) to obtain state.
            state = self.engine.operate('skip', dict(session_id=state['session_id']))
            # Verify state['question']['stdin_text'] matches ''.
            self.assertEqual(state['question']['stdin_text'], '')
            # Call assertFalse with state['question']['needs_input'].
            self.assertFalse(state['question']['needs_input'])

    # Verify that difficulty changes current unattempted question and future questions.
    def test_difficulty_changes_current_unattempted_question_and_future_questions(self):
        # Use self.engine.start(dict(quiz_type='coding', direction='source', length=2)) to obtain state.
        state = self.engine.start(dict(quiz_type='coding', direction='source', length=2))
        # Set identity from state['question']['question_id'].
        identity = state['question']['question_id']
        # Use self.engine.operate(…) to obtain state.
        state = self.engine.operate('difficulty', dict(session_id=state['session_id'], question_id=identity, difficulty='easy'))
        # Verify state['question']['difficulty'] matches 'easy'.
        self.assertEqual(state['question']['difficulty'], 'easy')
        # Verify len(state['question']['blanks']) matches 1.
        self.assertEqual(len(state['question']['blanks']), 1)
        # Verify state['question']['question_id'] matches identity.
        self.assertEqual(state['question']['question_id'], identity)
        # Use self.engine.operate('skip', dict(session_id=state['session_id'])) to obtain state.
        state = self.engine.operate('skip', dict(session_id=state['session_id']))
        # Verify state['question']['difficulty'] matches 'easy'.
        self.assertEqual(state['question']['difficulty'], 'easy')

    # Verify that failed generation can be skipped or retried after resume.
    def test_failed_generation_can_be_skipped_or_retried_after_resume(self):
        # Keep patch(…) active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=RuntimeError('Docker unavailable')):
            # Use self.engine.start(dict(quiz_type='coding', direction='source', length=2)) to obtain state.
            state = self.engine.start(dict(quiz_type='coding', direction='source', length=2))
        # Call assertFalse with state['complete'].
        self.assertFalse(state['complete'])
        # Check Is None for state entry for 'question'.
        self.assertIsNone(state['question'])
        # Call assertIn with 'Docker unavailable'.
        self.assertIn('Docker unavailable', state['preparation_error'])
        # Use QuizEngine(self.backend) to obtain resumed.
        resumed = QuizEngine(self.backend)
        # Use resumed.operate('resume', dict(session_id=state['session_id'])) to obtain state.
        state = resumed.operate('resume', dict(session_id=state['session_id']))
        # Call assertIn with 'Docker unavailable'.
        self.assertIn('Docker unavailable', state['preparation_error'])
        # Use resumed.operate('skip', dict(session_id=state['session_id'])) to obtain state.
        state = resumed.operate('skip', dict(session_id=state['session_id']))
        # Verify state['index'] matches 1.
        self.assertEqual(state['index'], 1)
        # Check Is Not None for state entry for 'question'.
        self.assertIsNotNone(state['question'])
        # Call assertFalse with state['preparation_error'].
        self.assertFalse(state['preparation_error'])
        # Verify state['progress']['answered'] matches 0.
        self.assertEqual(state['progress']['answered'], 0)

        # Keep patch(…) active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=RuntimeError('Docker unavailable')):
            # Use self.engine.start(dict(quiz_type='coding', direction='source', length=1)) to obtain state.
            state = self.engine.start(dict(quiz_type='coding', direction='source', length=1))
        # Use self.engine.operate('retry', dict(session_id=state['session_id'])) to obtain state.
        state = self.engine.operate('retry', dict(session_id=state['session_id']))
        # Verify state['index'] matches 0.
        self.assertEqual(state['index'], 0)
        # Check Is Not None for state entry for 'question'.
        self.assertIsNotNone(state['question'])

    # Verify that consecutive preparation errors can be skipped to completion.
    def test_consecutive_preparation_errors_can_be_skipped_to_completion(self):
        # Keep patch(…) active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', side_effect=RuntimeError('Docker unavailable')):
            # Use self.engine.start(dict(quiz_type='coding', direction='source', length=2)) to obtain state.
            state = self.engine.start(dict(quiz_type='coding', direction='source', length=2))
            # Use self.engine.operate('skip', dict(session_id=state['session_id'])) to obtain state.
            state = self.engine.operate('skip', dict(session_id=state['session_id']))
            # Call assertFalse with state['complete'].
            self.assertFalse(state['complete'])
            # Verify state['index'] matches 1.
            self.assertEqual(state['index'], 1)
            # Use self.engine.operate('skip', dict(session_id=state['session_id'])) to obtain state.
            state = self.engine.operate('skip', dict(session_id=state['session_id']))
            # Verify state entry for 'complete'.
            self.assertTrue(state['complete'])
            # Call assertFalse with state['preparation_error'].
            self.assertFalse(state['preparation_error'])

    # Verify that skip legacy failed second question advances to third once.
    def test_skip_legacy_failed_second_question_advances_to_third_once(self):
        # Write the text to note.
        self.note.write_text('#quiz\n```py\nprint(1)\n```\n```py\nprint(“bad”)\n```\n```py\nprint(3)\n```', encoding='utf-8')
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Use self.engine.start(dict(quiz_type='coding', direction='source', length=3)) to obtain state.
        state = self.engine.start(dict(quiz_type='coding', direction='source', length=3))
        # Set session from self.engine.sessions[state['session_id']].
        session = self.engine.sessions[state['session_id']]
        # Set third from session['queue'][2].
        third = session['queue'][2]
        # Older backends could advance to a failed source without saving error metadata.
        session.update(index=1, question=None)
        # Build the mapping for payload.
        payload = dict(session_id=state['session_id'], question_id=state['question']['question_id'], index=1)
        # Use self.engine.operate('skip', payload) to obtain state.
        state = self.engine.operate('skip', payload)
        # Verify state['index'] matches 2.
        self.assertEqual(state['index'], 2)
        # Verify state['question']['source_id'] matches third.
        self.assertEqual(state['question']['source_id'], third)
        # Verify state matches self.engine.operate('skip', payload).
        self.assertEqual(state, self.engine.operate('skip', payload))
        # Verify state['progress']['answered'] matches 0.
        self.assertEqual(state['progress']['answered'], 0)

    # Verify that session models remain separate across next and regenerate.
    def test_session_models_remain_separate_across_next_and_regenerate(self):
        # Use self.engine.start(…) to obtain mc.
        mc = self.engine.start(dict(quiz_type='multiple-choice', direction='forward', length=2, model='mc-model'))
        # Start engine.
        self.engine.start(dict(quiz_type='coding', direction='source', length=1, model='code-model'))
        # Verify self.backend.settings.ollama_model matches 'code-model'.
        self.assertEqual(self.backend.settings.ollama_model, 'code-model')
        # Call self.engine.operate with 'skip'.
        self.engine.operate('skip', dict(session_id=mc['session_id']))
        # Verify self.backend.settings.ollama_model matches 'mc-model'.
        self.assertEqual(self.backend.settings.ollama_model, 'mc-model')
        # Prepare observed for this operation.
        observed = []
        # Keep patch.object(…) active for this block.
        def generate(settings, prompt, schema):
            observed.append(settings.ollama_model)
            return {'wrong_answers': ['new one', 'new two', 'new three'], 'verdict': 'pass'}
        with patch('quiz_backend.quiz.term_quiz.request_json', side_effect=generate):
            # Call self.engine.operate with 'regenerate'.
            self.engine.operate('regenerate', dict(session_id=mc['session_id'], model='new-mc-model'))
        # Verify observed matches ['new-mc-model'].
        self.assertEqual(observed, ['new-mc-model', 'new-mc-model'])
        # Use QuizEngine(self.backend) to obtain restored.
        restored = QuizEngine(self.backend)
        # Set session from restored.sessions[mc['session_id']].
        session = restored.sessions[mc['session_id']]
        # Verify session['filters']['model'] matches 'new-mc-model'.
        self.assertEqual(session['filters']['model'], 'new-mc-model')
        # Set self.backend.settings.ollama_model to 'another-code-model'.
        self.backend.settings.ollama_model = 'another-code-model'
        # Call restored.apply_session_model with session.
        restored.apply_session_model(session)
        # Verify self.backend.settings.ollama_model matches 'new-mc-model'.
        self.assertEqual(self.backend.settings.ollama_model, 'new-mc-model')

    # Verify that retry order no leaked key and durable resume.
    def test_retry_order_no_leaked_key_and_durable_resume(self):
        # Use self.start() to obtain state.
        state = self.start()
        # Set q from state['question'].
        q = state['question']
        # Set private from self.engine.sessions[state['session_id']]['question'].
        private = self.engine.sessions[state['session_id']]['question']
        # Set correct from private['correct_answer_id'].
        correct = private['correct_answer_id']
        # Use next((a['id'] for a in q['answers'] if a['id'] != correct)) to obtain wrong.
        wrong = next(a['id'] for a in q['answers'] if a['id'] != correct)
        # Use self.answer(state, wrong) to obtain first.
        first = self.answer(state, wrong)
        # Call assertFalse with first['question']['completed'].
        self.assertFalse(first['question']['completed'])
        # Read each hidden from ('correct_answer_id', 'correct_index', 'explanation').
        for hidden in ('correct_answer_id', 'correct_index', 'explanation'):
            # Check Not In for hidden.
            self.assertNotIn(hidden, first['question'])
            # Check Not In for hidden.
            self.assertNotIn(hidden, first['result'])
        # Verify q['answers'] matches first['question']['answers'].
        self.assertEqual(q['answers'], first['question']['answers'])
        # Verify first matches self.answer(state, wrong).
        self.assertEqual(first, self.answer(state, wrong))
        # Use QuizEngine(QuizBackend(self.settings)) to obtain resumed_engine.
        resumed_engine = QuizEngine(QuizBackend(self.settings))
        # Use resumed_engine.operate('resume', {'session_id': state['session_id']}) to obtain resumed.
        resumed = resumed_engine.operate('resume', {'session_id': state['session_id']})
        # Verify first['question'] matches resumed['question'].
        self.assertEqual(first['question'], resumed['question'])
        # Use resumed_engine.operate(…) to obtain second.
        second = resumed_engine.operate('answer', dict(session_id=state['session_id'], question_id=q['question_id'],
                                                     answer_id=correct, request_id='second'))  # Supply answer_id, request_id.
        # Verify second entry for 'result' entry for 'correct'.
        self.assertTrue(second['result']['correct'])
        # Verify second['result']['attempts'] matches 2.
        self.assertEqual(second['result']['attempts'], 2)
        # Verify second['result']['mastery'] matches 1.
        self.assertEqual(second['result']['mastery'], 1)
        # Verify second['progress']['retry_correct'] matches 1.
        self.assertEqual(second['progress']['retry_correct'], 1)
        # Verify the values of resumed_engine, dict, state matches True.
        self.assertEqual(resumed_engine.operate('next', dict(session_id=state['session_id']))['complete'], True)

    # Verify that random answer positions and credit.
    def test_random_answer_positions_and_credit(self):
        # Collect distinct items in positions.
        positions = set()
        # Read each _ from range(20).
        for _ in range(20):
            # Use self.start() to obtain state.
            state = self.start()
            # Set q from state['question'].
            q = state['question']; private = self.engine.sessions[state['session_id']]['question']
            # Call positions.add with next(…).
            positions.add(next(i for i, answer in enumerate(q['answers']) if answer['id'] == private['correct_answer_id']))
        # Call assertGreater with len(positions).
        self.assertGreater(len(positions), 1)
        # Set before from private['mastery'].
        before = private['mastery']
        # Set result from self.answer(state, private['correct_answer_id'])['result'].
        result = self.answer(state, private['correct_answer_id'])['result']
        # Verify result['mastery'] matches before + 2.
        self.assertEqual(result['mastery'], before + 2)
        # Call assertTrue with result['first_attempt_correct'].
        self.assertTrue(result['first_attempt_correct'])
        # Use next((r for r in self.backend.terms if r['source_id'] == q['source_id'])) to obtain row.
        row = next(r for r in self.backend.terms if r['source_id'] == q['source_id'])
        # Read each key from the supplied literal.
        for key in ('question_id', 'question_type', 'attempts', 'response_time_ms', 'mastery_before', 'mastery_after', 'next_review'):
            # Call assertIn with key.
            self.assertIn(key, row['history'][-1])

    # Verify that two failures reveal and block further input.
    def test_two_failures_reveal_and_block_further_input(self):
        # Use self.start() to obtain state.
        state = self.start()
        # Set private from self.engine.sessions[state['session_id']]['question'].
        private = self.engine.sessions[state['session_id']]['question']
        # Collect wrong from private['answers'].
        wrong = [a['id'] for a in private['answers'] if a['id'] != private['correct_answer_id']]
        # Call answer with state.
        self.answer(state, wrong[0])
        # Use self.answer(state, wrong[1], 'second') to obtain result.
        result = self.answer(state, wrong[1], 'second')
        # Call assertTrue with result['question']['completed'].
        self.assertTrue(result['question']['completed'])
        # Verify result['result']['correct_answer_id'] matches private['correct_answer_id'].
        self.assertEqual(result['result']['correct_answer_id'], private['correct_answer_id'])
        # Call assertFalse with result['result']['correct'].
        self.assertFalse(result['result']['correct'])
        # Verify self.answer(state, private['correct_answer_id'], 'third') matches result.
        self.assertEqual(self.answer(state, private['correct_answer_id'], 'third'), result)

    # Verify that same filter pipeline counts and code length.
    def test_same_filter_pipeline_counts_and_code_length(self):
        # Read each kind from ('multiple-choice', 'coding').
        for kind in ('multiple-choice', 'coding'):
            # Build the mapping for filters.
            filters = dict(quiz_type=kind, tags=['Python'], exclude_tags=['Other'], date_from='2026-10-14', date_to='2026-10-14')
            # Use questions.matching(self.backend, filters) to obtain rows.
            rows = questions.matching(self.backend, filters)
            # Verify len(rows) matches 4 if kind == 'multiple-choice' else 1.
            self.assertEqual(len(rows), 4 if kind == 'multiple-choice' else 1)
            # Verify self.engine.catalog(filters)['count'] matches len(rows).
            self.assertEqual(self.engine.catalog(filters)['count'], len(rows))
            # Call assertFalse with questions.matching(…).
            self.assertFalse(questions.matching(self.backend, dict(filters, date_from='2026-10-16', date_to='2026-10-17')))
        # Keep self.assertRaisesRegex(ValueError, 'both included') active for this block.
        with self.assertRaisesRegex(ValueError, 'both included'):
            # Call self.engine.catalog with dict(tags=['Python'], exclude_tags=['python']).
            self.engine.catalog(dict(tags=['Python'], exclude_tags=['python']))
        # Use self.engine.start(dict(quiz_type='coding', direction='random', length=10)) to obtain state.
        state = self.engine.start(dict(quiz_type='coding', direction='random', length=10))
        # Verify state['total'] matches 2.
        self.assertEqual(state['total'], 2)
        # Verify state['question']['type'] matches 'coding'.
        self.assertEqual(state['question']['type'], 'coding')
        # Check Not In for 'solutions'.
        self.assertNotIn('solutions', state['question'])
        # Use self.engine.operate('skip', dict(session_id=state['session_id'])) to obtain state.
        state = self.engine.operate('skip', dict(session_id=state['session_id']))
        # Verify state['index'] matches 1.
        self.assertEqual(state['index'], 1)
        # Use self.engine.operate('skip', dict(session_id=state['session_id'])) to obtain state.
        state = self.engine.operate('skip', dict(session_id=state['session_id']))
        # Verify state entry for 'complete'.
        self.assertTrue(state['complete'])
        # Verify state['progress']['skipped'] matches 2.
        self.assertEqual(state['progress']['skipped'], 2)

    # Verify that code retry draft mastery identity and no source write.
    def test_code_retry_draft_mastery_identity_and_no_source_write(self):
        # Use self.note.read_bytes() to obtain before.
        before = self.note.read_bytes()
        # Use self.engine.start(…) to obtain state.
        state = self.engine.start(dict(quiz_type='coding', direction='random', length=1, tags=['Python']))
        # Set q from self.engine.sessions[state['session_id']]['question'].
        q = self.engine.sessions[state['session_id']]['question']
        # Call assertGreaterEqual with len(q['blanks']).
        self.assertGreaterEqual(len(q['blanks']), 2)
        # Build the mapping for draft.
        draft = dict(q['solutions'])
        # Set draft[q['blanks'][0]['id']] to ')'.
        draft[q['blanks'][0]['id']] = ')'
        # Call self.engine.operate with 'draft'.
        self.engine.operate('draft', dict(session_id=state['session_id'], question_id=q['question_id'], answers=draft))
        # Verify the values of dict, QuizEngine, self, state matches draft.
        self.assertEqual(QuizEngine(self.backend).operate('resume', dict(session_id=state['session_id']))['question']['draft'], draft)
        # Use self.engine.operate(…) to obtain failed.
        failed = self.engine.operate('answer', dict(session_id=state['session_id'], question_id=q['question_id'], answers=draft, request_id='bad'))
        # Verify failed['result']['status'] matches 'syntax_error'.
        self.assertEqual(failed['result']['status'], 'syntax_error')
        # Call assertFalse with failed['question']['completed'].
        self.assertFalse(failed['question']['completed'])
        # Use self.engine.operate(…) to obtain passed.
        passed = self.engine.operate('answer', dict(session_id=state['session_id'], question_id=q['question_id'], answers=q['solutions'], request_id='good'))
        # Verify passed['result']['mastery'] matches 1.
        self.assertEqual(passed['result']['mastery'], 1)
        # Verify passed['result']['run_count'] matches 2.
        self.assertEqual(passed['result']['run_count'], 2)
        # Verify passed['progress']['failed_runs'] matches 1.
        self.assertEqual(passed['progress']['failed_runs'], 1)
        # Use self.engine.start(…) to obtain another.
        another = self.engine.start(dict(quiz_type='coding', direction='random', length=1, tags=['Python']))
        # Verify another['question']['source_id'] matches q['source_id'].
        self.assertEqual(another['question']['source_id'], q['source_id'])
        # Verify another['question']['mastery'] matches 1.
        self.assertEqual(another['question']['mastery'], 1)
        # Call assertNotEqual with another['question']['question_id'].
        self.assertNotEqual(another['question']['question_id'], q['question_id'])
        # Verify len(self.backend.codes) matches 2.
        self.assertEqual(len(self.backend.codes), 2)
        # Verify self.note.read_bytes() matches before.
        self.assertEqual(self.note.read_bytes(), before)

    # Verify that source change does not grade old snapshot.
    def test_source_change_does_not_grade_old_snapshot(self):
        # Use self.start() to obtain state.
        state = self.start(); q = self.engine.sessions[state['session_id']]['question']
        # Write 'Removed' to note.
        self.note.write_text('Removed', encoding='utf-8')
        # Keep self.assertRaisesRegex(ValueError, 'changed or was deleted') active for this block.
        with self.assertRaisesRegex(ValueError, 'changed or was deleted'):
            # Call answer with state.
            self.answer(state, q['correct_answer_id'])

    # Verify that random question order.
    def test_random_question_order(self):
        # Collect distinct items in orders.
        orders = set()
        # Read each _ from range(8).
        for _ in range(8):
            # Use self.engine.start(dict(length='all', direction='forward')) to obtain state.
            state = self.engine.start(dict(length='all', direction='forward'))
            # Set queue from self.engine.sessions[state['session_id']]['queue'].
            queue = self.engine.sessions[state['session_id']]['queue']
            # Verify len(set(queue)) matches 4.
            self.assertEqual(len(set(queue)), 4)
            # Call orders.add with tuple(queue).
            orders.add(tuple(queue))
        # Call assertGreater with len(orders).
        self.assertGreater(len(orders), 1)


# Define Coding Model Tests.
class CodingModelTests(unittest.TestCase):
    # Verify that safe inputs and protected algorithm values.
    def test_safe_inputs_and_protected_algorithm_values(self):
        # Set source to the supplied text.
        source = 'def add(x, y):\n    return x + y + 100\nprint(add(5, 4))'
        # Use questions.varied_code(source, random.Random(1)) to obtain (varied, changes).
        varied, changes = questions.varied_code(source, random.Random(1))
        # Use ast.parse(varied) to obtain tree.
        tree = ast.parse(varied)
        # Verify tree.body[0].body[0].value.right.value matches 100.
        self.assertEqual(tree.body[0].body[0].value.right.value, 100)
        # Verify len(changes) matches 2.
        self.assertEqual(len(changes), 2)
        # Call assertTrue with all((c['before'] != c['after'] for c in changes)).
        self.assertTrue(all(c['before'] != c['after'] for c in changes))
        # Read each unsafe from the supplied literal.
        for unsafe in ('for i in range(10):\n    print(i)', 'def divide(x):\n    return 10 / x\nprint(divide(2))',
                       'values = [1, 2]\nprint(values[0])', 'def stop(x):\n    return x == -1\nprint(stop(1))'):
            # Verify questions.varied_code(unsafe) matches (unsafe, []).
            self.assertEqual(questions.varied_code(unsafe), (unsafe, []))

    # Verify that multiple blanks reconstruct unicode and reject protected edits.
    def test_multiple_blanks_reconstruct_unicode_and_reject_protected_edits(self):
        # Set source to the supplied text.
        source = 'def café(x, y):\n    return x * y\nprint(café(5, 4))'
        # Use questions.make_blanks(source, 'hard', random.Random(4)) to obtain q.
        q = questions.make_blanks(source, 'hard', random.Random(4))
        # Call assertGreater with len(q['blanks']).
        self.assertGreater(len(q['blanks']), 1)
        # Verify questions.reconstruct(q, q['solutions']) matches source.
        self.assertEqual(questions.reconstruct(q, q['solutions']), source)
        # Keep self.assertRaises(ValueError) active for this block.
        with self.assertRaises(ValueError):
            # Call questions.reconstruct with q.
            questions.reconstruct(q, dict(q['solutions'], protected='evil'))
        # Build the mapping for answers.
        answers = dict(q['solutions']); answers[q['blanks'][0]['id']] = '<BLANK_2>'
        # Call assertIn with '<BLANK_2>'.
        self.assertIn('<BLANK_2>', questions.reconstruct(q, answers))

    # Verify that result categories and hidden windows.
    def test_result_categories_and_hidden_windows(self):
        # Build the mapping for q.
        q = dict(questions.make_blanks('print(1)', 'easy'), expected_output='1\n')
        # Read each (expected, result) from the list of values.
        for expected, result in [('correct', RunResult(stdout='1\n', exit_code=0)),
                ('incorrect_output', RunResult(stdout='2\n', exit_code=0)), ('runtime_error', RunResult(stderr='ValueError: bad', exit_code=1)),  # Supply stdout, exit_code, stderr.
                ('timeout', RunResult(timed_out=True)), ('output_limit', RunResult(output_limited=True))]:  # Supply timed_out, output_limited.
            # Verify the values of q, questions, Settings, result matches expected.
            self.assertEqual(questions.grade_coding(q, q['solutions'], Settings(), lambda *_: result)['status'], expected)
        # Broken.
        def broken(*_): raise RuntimeError('Docker failed')
        # Verify questions.grade_coding(q, q['solutions'], Settings(), broken)['status'] matches 'sandbox_failure'.
        self.assertEqual(questions.grade_coding(q, q['solutions'], Settings(), broken)['status'], 'sandbox_failure')
        # Verify questions.grade_coding(q, {'blank_1': ')'}, Settings())['status'] matches 'syntax_error'.
        self.assertEqual(questions.grade_coding(q, {'blank_1': ')'}, Settings())['status'], 'syntax_error')
        # Take this branch when os.name == 'nt'.
        if os.name == 'nt':
            # Load subprocess.
            import subprocess
            # Verify hidden_process_options()['creationflags'] matches subprocess.CREATE_NO_WINDOW.
            self.assertEqual(hidden_process_options()['creationflags'], subprocess.CREATE_NO_WINDOW)

    # Verify that real randomized output and multiple blanks.
    @unittest.skipUnless(os.getenv('RUN_DOCKER_TESTS') == '1', 'Requires Docker')
    def test_real_randomized_output_and_multiple_blanks(self):
        # Set source to the supplied text.
        source = 'def add(x, y):\n    return x + y\nprint(add(5, 4))'
        # Use questions.coding_instance(dict(original_code=source), Settings(), 'medium') to obtain q.
        q = questions.coding_instance(dict(original_code=source), Settings(), 'medium')
        # Set args from ast.parse(q['generated_code']).body[1].value.args[0].args.
        args = ast.parse(q['generated_code']).body[1].value.args[0].args
        # Verify q['expected_output'] matches f'{sum((a.value for a in args))}\n'.
        self.assertEqual(q['expected_output'], f'{sum(a.value for a in args)}\n')
        # Verify questions.grade_coding(q, q['solutions'], Settings())['status'] matches 'correct'.
        self.assertEqual(questions.grade_coding(q, q['solutions'], Settings())['status'], 'correct')
