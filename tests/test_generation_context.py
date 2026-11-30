"""Each generation request uses only its current study item and fresh context."""
# Use deepcopy from copy.
from copy import deepcopy
# Load json.
import json
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use MagicMock, Mock, patch from unittest.mock.
from unittest.mock import MagicMock, Mock, patch

# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use parse_markdown from quiz_backend.notes.parser.
from quiz_backend.notes.parser import parse_markdown
# Use sync_terms from quiz_backend.notes.storage.
from quiz_backend.notes.storage import sync_terms
# Use generate_code_quiz, generation_hash from quiz_backend.quiz.code_quiz.
from quiz_backend.quiz.code_quiz import generate_code_quiz, generation_hash
# Use QuizEngine from quiz_backend.quiz.engine.
from quiz_backend.quiz.engine import QuizEngine
# Use generate_wrong_answers from quiz_backend.quiz.term_quiz.
from quiz_backend.quiz.term_quiz import generate_wrong_answers
# Use request_json from quiz_backend.services.cloud.
from quiz_backend.services.cloud import request_json as cloud_request
# Use request_json from quiz_backend.services.ollama.
from quiz_backend.services.ollama import request_json as ollama_request
# Use RunResult from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult


# Define Generation Context Tests.
class GenerationContextTests(unittest.TestCase):
    # Verify that ollama discards returned context between items.
    def test_ollama_discards_returned_context_between_items(self):
        # Use Settings(ollama_model='test-model') to obtain settings.
        settings = Settings(ollama_model='test-model')
        # Set first_prompt to 'PYTHON_PROMPT_SENTINEL: Define a loop.'.
        first_prompt = 'PYTHON_PROMPT_SENTINEL: Define a loop.'
        # Set second_prompt to the supplied text.
        second_prompt = 'BIOLOGY_PROMPT_SENTINEL: Define a ribosome.'
        # Create a test double for response.
        response = Mock()
        # Prepare response.read.side_effect for this operation.
        response.read.side_effect = [
            json.dumps({'response': '{"answer": "PYTHON_RESPONSE_SENTINEL"}',  # Supply response.
                        'context': [918273, 456789]}).encode(),  # Supply context.
            json.dumps({'response': '{"answer": "BIOLOGY_RESPONSE"}',  # Supply response.
                        'context': [123456]}).encode(),  # Supply context.
        ]
        # Use MagicMock() to obtain opener.
        opener = MagicMock()
        # Set opener.open.return_value.__enter__.return_value from response.
        opener.open.return_value.__enter__.return_value = response
        # Keep patch('quiz_backend.services.ollama.build_opener', return_value=opener) active for this block.
        with patch('quiz_backend.services.ollama.build_opener', return_value=opener):
            # Verify ollama_request(settings, first_prompt, {}) matches {'answer': 'PYTHON_RESPONSE_SENTINEL'}.
            self.assertEqual(ollama_request(settings, first_prompt, {}),
                             {'answer': 'PYTHON_RESPONSE_SENTINEL'})  # Supply answer.
            # Verify ollama_request(settings, second_prompt, {}) matches {'answer': 'BIOLOGY_RESPONSE'}.
            self.assertEqual(ollama_request(settings, second_prompt, {}),
                             {'answer': 'BIOLOGY_RESPONSE'})  # Supply answer.
        # Collect payloads from opener.open.call_args_list.
        payloads = [json.loads(call.args[0].data) for call in opener.open.call_args_list]
        # Verify [payload['context'] for payload in payloads] matches [[], []].
        self.assertEqual([payload['context'] for payload in payloads], [[], []])
        # Verify [payload['prompt'] for payload in payloads] matches [first_prompt, second_prompt].
        self.assertEqual([payload['prompt'] for payload in payloads], [first_prompt, second_prompt])
        # Read each payload from payloads.
        for payload in payloads:
            # Call assertTrue with payload['system'].strip().
            self.assertTrue(payload['system'].strip())
        # Use json.dumps(payloads[1]) to obtain serialized.
        serialized = json.dumps(payloads[1])
        # Check Not In for 'PYTHON_PROMPT_SENTINEL'.
        self.assertNotIn('PYTHON_PROMPT_SENTINEL', serialized)
        # Check Not In for 'PYTHON_RESPONSE_SENTINEL'.
        self.assertNotIn('PYTHON_RESPONSE_SENTINEL', serialized)
        # Check Not In for '918273'.
        self.assertNotIn('918273', serialized)
        # Check Not In for '456789'.
        self.assertNotIn('456789', serialized)

    # Verify that cloud messages are fresh when switching from python to biology.
    def test_cloud_messages_are_fresh_when_switching_from_python_to_biology(self):
        # Use Settings() to obtain settings.
        settings = Settings()
        # Set settings.api_key to 'test-key'.
        settings.api_key = 'test-key'
        # Set settings.api_url to 'https://provider.test/v1'.
        settings.api_url = 'https://provider.test/v1'
        # Set settings.api_key_url from settings.api_url.
        settings.api_key_url = settings.api_url
        # Set settings.api_model to 'test-model'.
        settings.api_model = 'test-model'
        # Set first_prompt to 'PYTHON_PROMPT_SENTINEL: Define a loop.'.
        first_prompt = 'PYTHON_PROMPT_SENTINEL: Define a loop.'
        # Set second_prompt to the supplied text.
        second_prompt = 'BIOLOGY_PROMPT_SENTINEL: Define a ribosome.'
        # Create a test double for response.
        response = Mock()
        # Prepare response.read.side_effect for this operation.
        response.read.side_effect = [
            json.dumps({'choices': [{'message': {'content': '{"answer": "PYTHON_RESPONSE_SENTINEL"}'}}]}).encode(),  # Supply choices, message, content.
            json.dumps({'choices': [{'message': {'content': '{"answer": "BIOLOGY_RESPONSE"}'}}]}).encode(),  # Supply choices, message, content.
        ]
        # Use MagicMock() to obtain opener.
        opener = MagicMock()
        # Set opener.open.return_value.__enter__.return_value from response.
        opener.open.return_value.__enter__.return_value = response
        # Keep patch('quiz_backend.services.cloud.build_opener', return_value=opener) active for this block.
        with patch('quiz_backend.services.cloud.build_opener', return_value=opener):
            # Call cloud_request with settings.
            cloud_request(settings, first_prompt, {'type': 'object'})
            # Call cloud_request with settings.
            cloud_request(settings, second_prompt, {'type': 'object'})
        # Collect payloads from opener.open.call_args_list.
        payloads = [json.loads(call.args[0].data) for call in opener.open.call_args_list]
        # Read each (payload, prompt) from zip(payloads, (first_prompt, second_prompt)).
        for payload, prompt in zip(payloads, (first_prompt, second_prompt)):
            # Verify [message['role'] for message in payload['messages']] matches ['system', 'user'].
            self.assertEqual([message['role'] for message in payload['messages']], ['system', 'user'])
            # Call assertTrue with payload['messages'][0]['content'].strip().
            self.assertTrue(payload['messages'][0]['content'].strip())
            # Verify payload['messages'][1]['content'] matches prompt.
            self.assertEqual(payload['messages'][1]['content'], prompt)
        # Check Not In for 'PYTHON_PROMPT_SENTINEL'.
        self.assertNotIn('PYTHON_PROMPT_SENTINEL', json.dumps(payloads[1]))
        # Check Not In for 'PYTHON_RESPONSE_SENTINEL'.
        self.assertNotIn('PYTHON_RESPONSE_SENTINEL', json.dumps(payloads[1]))

    # Verify that term regeneration omits cached answers and other item history.
    def test_term_regeneration_omits_cached_answers_and_other_item_history(self):
        # Use Settings() to obtain settings.
        settings = Settings()
        # Build the mapping for first.
        first = dict(term='Loop', definition='Repeats Python code.', tags=['Python'])
        # Build the mapping for second.
        second = dict(term='Ribosome', definition='A structure that builds proteins.', tags=['Biology'],
                      wrong_answers=['OLD_ANSWER_SENTINEL'],  # Supply wrong_answers.
                      history=[{'question': 'PYTHON_HISTORY_SENTINEL'}], mastery=4)  # Supply history, mastery, question.
        # Create a test double for request.
        request = Mock(return_value={'wrong_answers': ['Wrong definition A', 'Wrong definition B', 'Wrong definition C']})
        # Call generate_wrong_answers with first.
        generate_wrong_answers(first, settings, request=request)
        # Call generate_wrong_answers with second.
        generate_wrong_answers(second, settings, request=request)
        # Set prompt from request.call_args_list[1].args[1].
        prompt = request.call_args_list[1].args[1]
        # Call assertIn with 'Ribosome'.
        self.assertIn('Ribosome', prompt)
        # Call assertIn with 'A structure that builds proteins.'.
        self.assertIn('A structure that builds proteins.', prompt)
        # Call assertIn with 'Biology'.
        self.assertNotIn('Biology', prompt)
        # Read each sentinel from the supplied literal.
        for sentinel in ('Loop', 'Repeats Python code.', 'Python', 'OLD_ANSWER_SENTINEL',
                         'PYTHON_HISTORY_SENTINEL', 'Wrong definition A'):
            # Check Not In for sentinel.
            self.assertNotIn(sentinel, prompt)
        # Verify second['mastery'] matches 4.
        self.assertEqual(second['mastery'], 4)
        # Verify second['history'] matches [{'question': 'PYTHON_HISTORY_SENTINEL'}].
        self.assertEqual(second['history'], [{'question': 'PYTHON_HISTORY_SENTINEL'}])

    # Verify that code regeneration uses source only and keeps retries isolated.
    def test_code_regeneration_uses_source_only_and_keeps_retries_isolated(self):
        # Set previous to 'print("STALE_GENERATED_CODE_SENTINEL")'.
        previous = 'print("STALE_GENERATED_CODE_SENTINEL")'
        # Use generation_hash(previous) to obtain old_hash.
        old_hash = generation_hash(previous)
        # Use generation_hash('print(2)') to obtain duplicate_hash.
        duplicate_hash = generation_hash('print(2)')
        # Build the mapping for record.
        record = dict(source_id='code-1', original_code='print(1)', generated_code=previous,
                      generation_hash=old_hash, previous_generation_hashes=[duplicate_hash],  # Supply generation_hash, previous_generation_hashes.
                      mastery=5, history=[{'question': 'UNRELATED_HISTORY_SENTINEL'}])  # Supply mastery, history, question.
        # Create a test double for request.
        request = Mock(side_effect=[{'generated_code': 'print(2)'}, {'generated_code': 'print(3)'}])
        # Create a test double for runner.
        runner = Mock(side_effect=lambda code, _: RunResult(stdout='1\n' if code == 'print(1)' else '3\n', exit_code=0))
        # Call generate_code_quiz with record.
        generate_code_quiz(record, Settings(), request=request, runner=runner)
        # Collect prompts from request.call_args_list.
        prompts = [call.args[1] for call in request.call_args_list]
        # Verify len(prompts) matches 2.
        self.assertEqual(len(prompts), 2)
        # Verify prompts[0] matches prompts[1].
        self.assertIn("Previous attempt failed validation", prompts[1])
        # Call assertIn with 'print(1)'.
        self.assertIn('print(1)', prompts[0])
        # Call assertIn with '"source"'.
        self.assertIn('"source"', prompts[0])
        # Read each sentinel from the values of old_hash, duplicate_hash.
        for sentinel in ('STALE_GENERATED_CODE_SENTINEL', 'UNRELATED_HISTORY_SENTINEL',
                         '"previous"', old_hash, duplicate_hash, 'Previous attempt failed validation'):
            # Check Not In for sentinel.
            self.assertNotIn(sentinel, prompts[0])
        # Verify record['generated_code'] matches 'print(3)'.
        self.assertEqual(record['generated_code'], 'print(3)')
        # Call assertIn with old_hash.
        self.assertIn(old_hash, record['previous_generation_hashes'])
        # Call assertIn with duplicate_hash.
        self.assertIn(duplicate_hash, record['previous_generation_hashes'])
        # Verify record['mastery'] matches 5.
        self.assertEqual(record['mastery'], 5)
        # Verify runner.call_count matches 3.
        self.assertEqual(runner.call_count, 2, 'Only the accepted program reaches the sandbox.')

    # Verify that duplicate code hashes still reject a generation without mutating progress.
    def test_duplicate_code_hashes_still_reject_a_generation_without_mutating_progress(self):
        # Read each generated from ('print("letter1")', 'print("letter2")', 'print("letter3")').
        for generated in ('print("letter1")', 'print("letter2")', 'print("letter3")'):
            # Keep self.subTest(generated=generated) active for this block.
            with self.subTest(generated=generated):
                # Build the mapping for record.
                record = dict(source_id='code-1', original_code='print("letter1")', generated_code='print("letter2")',
                              generation_hash=generation_hash('print("letter2")'),  # Supply generation_hash.
                              previous_generation_hashes=[generation_hash('print("letter3")')], mastery=4)  # Supply previous_generation_hashes, mastery.
                # Make an independent copy for before.
                before = deepcopy(record)
                # Create a test double for request.
                request = Mock(return_value={'generated_code': generated})
                # Create a test double for runner.
                runner = Mock()
                # Keep self.assertRaisesRegex(ValueError, 'duplicates') active for this block.
                with self.assertRaisesRegex(ValueError, 'duplicates'):
                    # Call generate_code_quiz with record.
                    generate_code_quiz(record, Settings(), request=request, runner=runner)
                # Verify record matches before.
                self.assertEqual(record, before)
                # Verify request.call_count matches 3.
                self.assertEqual(request.call_count, 3)
                # Verify len({call.args[1] for call in request.call_args_list}) matches 1.
                self.assertIn("duplicates", request.call_args_list[-1].args[1])
                # Confirm runner received no calls.
                runner.assert_not_called()

    # Verify that engine regenerates only current term without resetting other state.
    def test_engine_regenerates_only_current_term_without_resetting_other_state(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use QuizBackend(Settings(data_path=directory)) to obtain backend.
            backend = QuizBackend(Settings(data_path=directory))
            # Use parse_markdown(…) to obtain (parsed, _).
            parsed, _ = parse_markdown('#quiz #Biology\nRibosome:: Builds proteins.\n'
                                       '#quiz #Python\nLoop:: Repeats code.', 'Lesson.md')  # Complete the inputs for (parsed, _).
            # Use sync_terms([], parsed) to obtain backend.terms.
            backend.terms = sync_terms([], parsed)
            # Read each (index, row) from enumerate(backend.terms).
            for index, row in enumerate(backend.terms):
                # Call row.update().
                row.update(wrong_answers=['Cached answer A', 'Cached answer B', 'Cached answer C'],
                           mastery=index + 2, history=[{'previous': index}])  # Supply mastery, history, previous.
            # Set (target, unrelated) from backend.terms.
            target, unrelated = backend.terms
            # Create a test double for model.
            model = Mock(return_value={'wrong_answers': ['Fresh answer A', 'Fresh answer B', 'Fresh answer C']})
            # Create a test double for regenerate.
            regenerate = Mock(side_effect=lambda row, settings, **kwargs: generate_wrong_answers(row, settings, request=model, **kwargs))
            # Keep patch.object(backend, 'rescan', return_value=[]), patch('quiz_backend.backend.generate_wrong_answers', regenerate) active for this block.
            with patch.object(backend, 'rescan', return_value=[]), patch('quiz_backend.backend.generate_wrong_answers', regenerate):
                # Use QuizEngine(backend) to obtain engine.
                engine = QuizEngine(backend)
                # Use engine.start(…) to obtain state.
                state = engine.start(dict(direction='forward', length=1, question_ids=[target['source_id']]))
                displayed = [answer['text'] for answer in state['question']['answers']]
                # Make an independent copy for before_unrelated.
                before_unrelated = deepcopy(unrelated)
                # Prepare progress_keys for this operation.
                progress_keys = ('mastery', 'correct_count', 'incorrect_count', 'last_seen', 'next_review', 'history')
                # Collect before_progress from progress_keys.
                before_progress = {key: deepcopy(target[key]) for key in progress_keys}
                # Use engine.operate('regenerate', dict(session_id=state['session_id'])) to obtain state.
                state = engine.operate('regenerate', dict(session_id=state['session_id']))
            # Check the single call to regenerate and its arguments.
            regenerate.assert_called_once_with(target, backend.settings, exclude=displayed)
            # Call model.assert_called_once().
            model.assert_called_once()
            # Verify unrelated matches before_unrelated.
            self.assertEqual(unrelated, before_unrelated)
            # Verify {key: target[key] for key in progress_keys} matches before_progress.
            self.assertEqual({key: target[key] for key in progress_keys}, before_progress)
            # Verify state['question']['source_id'] matches target['source_id'].
            self.assertEqual(state['question']['source_id'], target['source_id'])
            # Verify {answer['text'] for answer in state['question']['answers']} matches {'Builds proteins.', 'Fresh answer A', 'Fresh answer B', 'Fresh answer C'}.
            self.assertEqual({answer['text'] for answer in state['question']['answers']},
                             {'Builds proteins.', 'Fresh answer A', 'Fresh answer B', 'Fresh answer C'})  # Complete the inputs for self.assertEqual.
            # Check Not In for 'Loop'.
            self.assertNotIn('Loop', model.call_args.args[1])


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main on unittest.
    unittest.main()
