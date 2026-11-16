"""Each generation request uses only its current study item and fresh context."""
from copy import deepcopy
import json
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, Mock, patch

from quiz_backend.backend import QuizBackend
from quiz_backend.config import Settings
from quiz_backend.notes.parser import parse_markdown
from quiz_backend.notes.storage import sync_terms
from quiz_backend.quiz.code_quiz import generate_code_quiz, generation_hash
from quiz_backend.quiz.engine import QuizEngine
from quiz_backend.quiz.term_quiz import generate_wrong_answers
from quiz_backend.services.cloud import request_json as cloud_request
from quiz_backend.services.ollama import request_json as ollama_request
from quiz_backend.services.sandbox import RunResult


class GenerationContextTests(unittest.TestCase):
    def test_ollama_discards_returned_context_between_items(self):
        settings = Settings(ollama_model='test-model')
        first_prompt = 'PYTHON_PROMPT_SENTINEL: Define a loop.'
        second_prompt = 'BIOLOGY_PROMPT_SENTINEL: Define a ribosome.'
        response = Mock()
        response.read.side_effect = [
            json.dumps({'response': '{"answer": "PYTHON_RESPONSE_SENTINEL"}',
                        'context': [918273, 456789]}).encode(),
            json.dumps({'response': '{"answer": "BIOLOGY_RESPONSE"}',
                        'context': [123456]}).encode(),
        ]
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch('quiz_backend.services.ollama.build_opener', return_value=opener):
            self.assertEqual(ollama_request(settings, first_prompt, {}),
                             {'answer': 'PYTHON_RESPONSE_SENTINEL'})
            self.assertEqual(ollama_request(settings, second_prompt, {}),
                             {'answer': 'BIOLOGY_RESPONSE'})
        payloads = [json.loads(call.args[0].data) for call in opener.open.call_args_list]
        self.assertEqual([payload['context'] for payload in payloads], [[], []])
        self.assertEqual([payload['prompt'] for payload in payloads], [first_prompt, second_prompt])
        for payload in payloads:
            self.assertTrue(payload['system'].strip())
        serialized = json.dumps(payloads[1])
        self.assertNotIn('PYTHON_PROMPT_SENTINEL', serialized)
        self.assertNotIn('PYTHON_RESPONSE_SENTINEL', serialized)
        self.assertNotIn('918273', serialized)
        self.assertNotIn('456789', serialized)

    def test_cloud_messages_are_fresh_when_switching_from_python_to_biology(self):
        settings = Settings()
        settings.api_key = 'test-key'
        settings.api_url = 'https://provider.test/v1'
        settings.api_key_url = settings.api_url
        settings.api_model = 'test-model'
        first_prompt = 'PYTHON_PROMPT_SENTINEL: Define a loop.'
        second_prompt = 'BIOLOGY_PROMPT_SENTINEL: Define a ribosome.'
        response = Mock()
        response.read.side_effect = [
            json.dumps({'choices': [{'message': {'content': '{"answer": "PYTHON_RESPONSE_SENTINEL"}'}}]}).encode(),
            json.dumps({'choices': [{'message': {'content': '{"answer": "BIOLOGY_RESPONSE"}'}}]}).encode(),
        ]
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch('quiz_backend.services.cloud.build_opener', return_value=opener):
            cloud_request(settings, first_prompt, {'type': 'object'})
            cloud_request(settings, second_prompt, {'type': 'object'})
        payloads = [json.loads(call.args[0].data) for call in opener.open.call_args_list]
        for payload, prompt in zip(payloads, (first_prompt, second_prompt)):
            self.assertEqual([message['role'] for message in payload['messages']], ['system', 'user'])
            self.assertTrue(payload['messages'][0]['content'].strip())
            self.assertEqual(payload['messages'][1]['content'], prompt)
        self.assertNotIn('PYTHON_PROMPT_SENTINEL', json.dumps(payloads[1]))
        self.assertNotIn('PYTHON_RESPONSE_SENTINEL', json.dumps(payloads[1]))

    def test_term_regeneration_omits_cached_answers_and_other_item_history(self):
        settings = Settings()
        first = dict(term='Loop', definition='Repeats Python code.', tags=['Python'])
        second = dict(term='Ribosome', definition='A structure that builds proteins.', tags=['Biology'],
                      wrong_answers=['OLD_ANSWER_SENTINEL'],
                      history=[{'question': 'PYTHON_HISTORY_SENTINEL'}], mastery=4)
        request = Mock(return_value={'wrong_answers': ['Wrong definition A', 'Wrong definition B', 'Wrong definition C']})
        generate_wrong_answers(first, settings, request=request)
        generate_wrong_answers(second, settings, request=request)
        prompt = request.call_args_list[1].args[1]
        self.assertIn('Ribosome', prompt)
        self.assertIn('A structure that builds proteins.', prompt)
        self.assertIn('Biology', prompt)
        for sentinel in ('Loop', 'Repeats Python code.', 'Python', 'OLD_ANSWER_SENTINEL',
                         'PYTHON_HISTORY_SENTINEL', 'Wrong definition A'):
            self.assertNotIn(sentinel, prompt)
        self.assertEqual(second['mastery'], 4)
        self.assertEqual(second['history'], [{'question': 'PYTHON_HISTORY_SENTINEL'}])

    def test_code_regeneration_uses_source_only_and_keeps_retries_isolated(self):
        previous = 'print("STALE_GENERATED_CODE_SENTINEL")'
        old_hash = generation_hash(previous)
        duplicate_hash = generation_hash('print(2)')
        record = dict(source_id='code-1', original_code='print(1)', generated_code=previous,
                      generation_hash=old_hash, previous_generation_hashes=[duplicate_hash],
                      mastery=5, history=[{'question': 'UNRELATED_HISTORY_SENTINEL'}])
        request = Mock(side_effect=[{'generated_code': 'print(2)'}, {'generated_code': 'print(3)'}])
        runner = Mock(return_value=RunResult(stdout='3\n', exit_code=0))
        generate_code_quiz(record, Settings(), request=request, runner=runner)
        prompts = [call.args[1] for call in request.call_args_list]
        self.assertEqual(len(prompts), 2)
        self.assertEqual(prompts[0], prompts[1])
        self.assertIn('print(1)', prompts[0])
        self.assertIn('"source"', prompts[0])
        for sentinel in ('STALE_GENERATED_CODE_SENTINEL', 'UNRELATED_HISTORY_SENTINEL',
                         '"previous"', old_hash, duplicate_hash, 'Previous attempt failed validation'):
            self.assertNotIn(sentinel, prompts[0])
        self.assertEqual(record['generated_code'], 'print(3)')
        self.assertIn(old_hash, record['previous_generation_hashes'])
        self.assertIn(duplicate_hash, record['previous_generation_hashes'])
        self.assertEqual(record['mastery'], 5)
        self.assertEqual(runner.call_count, 2, 'Rejected duplicate must not reach the sandbox.')

    def test_duplicate_code_hashes_still_reject_a_generation_without_mutating_progress(self):
        for generated in ('print(1)', 'print(2)', 'print(3)'):
            with self.subTest(generated=generated):
                record = dict(source_id='code-1', original_code='print(1)', generated_code='print(2)',
                              generation_hash=generation_hash('print(2)'),
                              previous_generation_hashes=[generation_hash('print(3)')], mastery=4)
                before = deepcopy(record)
                request = Mock(return_value={'generated_code': generated})
                runner = Mock()
                with self.assertRaisesRegex(ValueError, 'duplicates'):
                    generate_code_quiz(record, Settings(), request=request, runner=runner)
                self.assertEqual(record, before)
                self.assertEqual(request.call_count, 3)
                self.assertEqual(len({call.args[1] for call in request.call_args_list}), 1)
                runner.assert_not_called()

    def test_engine_regenerates_only_current_term_without_resetting_other_state(self):
        with TemporaryDirectory() as directory:
            backend = QuizBackend(Settings(data_path=directory))
            parsed, _ = parse_markdown('#quiz #Biology\nRibosome:: Builds proteins.\n'
                                       '#quiz #Python\nLoop:: Repeats code.', 'Lesson.md')
            backend.terms = sync_terms([], parsed)
            for index, row in enumerate(backend.terms):
                row.update(wrong_answers=['Cached answer A', 'Cached answer B', 'Cached answer C'],
                           mastery=index + 2, history=[{'previous': index}])
            target, unrelated = backend.terms
            model = Mock(return_value={'wrong_answers': ['Fresh answer A', 'Fresh answer B', 'Fresh answer C']})
            regenerate = Mock(side_effect=lambda row, settings: generate_wrong_answers(row, settings, request=model))
            with patch.object(backend, 'rescan'), patch('quiz_backend.backend.generate_wrong_answers', regenerate):
                engine = QuizEngine(backend)
                state = engine.start(dict(direction='forward', length=1, question_ids=[target['source_id']]))
                before_unrelated = deepcopy(unrelated)
                progress_keys = ('mastery', 'correct_count', 'incorrect_count', 'last_seen', 'next_review', 'history')
                before_progress = {key: deepcopy(target[key]) for key in progress_keys}
                state = engine.operate('regenerate', dict(session_id=state['session_id']))
            regenerate.assert_called_once_with(target, backend.settings)
            model.assert_called_once()
            self.assertEqual(unrelated, before_unrelated)
            self.assertEqual({key: target[key] for key in progress_keys}, before_progress)
            self.assertEqual(state['question']['source_id'], target['source_id'])
            self.assertEqual({answer['text'] for answer in state['question']['answers']},
                             {'Builds proteins.', 'Fresh answer A', 'Fresh answer B', 'Fresh answer C'})
            self.assertNotIn('Loop', model.call_args.args[1])


if __name__ == '__main__':
    unittest.main()
