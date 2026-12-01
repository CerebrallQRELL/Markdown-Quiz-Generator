"""Exercise provider requests, endpoint selection and handling of credentials and errors."""
# Load json.
import json
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch
# Use HTTPError from urllib.error.
from urllib.error import HTTPError

# Use QuizAPI, APIError from quiz_backend.api.
from quiz_backend.api import QuizAPI, APIError
# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings, save_settings from quiz_backend.config.
from quiz_backend.config import Settings, save_settings
# Use request_json, validate_endpoint from quiz_backend.services.cloud.
from quiz_backend.services.cloud import request_json, validate_endpoint
# Use RunResult from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult


# Define Service Tests.
class ServiceTests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        self.enterContext(patch('quiz_backend.quiz.term_quiz.request_json',
                                return_value={'verdict': 'pass', 'wrong_answers': ['Alternative A', 'Alternative B', 'Alternative C']}))
        # Use TemporaryDirectory() to obtain temp.
        temp = TemporaryDirectory()
        # Register temp cleanup for test cleanup.
        self.addCleanup(temp.cleanup)
        # Resolve the path for root.
        self.root = Path(temp.name)
        # Use Settings(vault_path=temp.name, data_path=str(self.root / 'data')) to obtain settings.
        self.settings = Settings(vault_path=temp.name, data_path=str(self.root / 'data'))
        # Set self.settings.api_key to 'test-secret'.
        # Write the text to the combined value.
        (self.root / 'note.md').write_text('#quiz\nOne:: First\nTwo:: Second\nThree:: Third\nFour:: Fourth\n')
        # Use QuizAPI(QuizBackend(self.settings)) to obtain api.
        with patch.dict('os.environ', {'QUIZ_CLOUD_HOSTS': 'provider.test,api.openai.com'}):
            self.api = QuizAPI(QuizBackend(self.settings))
        self.settings = self.api.backend.settings
        self.settings.api_key = 'test-secret'
        # Set self.settings.api_url to 'https://provider.test/v1'.
        self.settings.api_url = 'https://provider.test/v1'
        # Set self.settings.api_key_url from self.settings.api_url.
        self.settings.api_key_url = self.settings.api_url
        # Set self.settings.api_model to 'test-model'.
        self.settings.api_model = 'test-model'
        # Call self.api.dispatch with 'POST'.
        self.api.dispatch('POST', '/sync', {})

    # Verify that api request and safe errors.
    @patch('quiz_backend.services.cloud.build_opener')
    def test_api_request_and_safe_errors(self, opener):
        # Use json.dumps({'choices': [{'message': {'content': '{"wrong_answers": ["a", "b", "c"]}'}}]}).encode(…) to obtain opener.return_value.open.return_value.__enter__.return_value.read.return_value.
        opener.return_value.open.return_value.__enter__.return_value.read.return_value = json.dumps(
            {'choices': [{'message': {'content': '{"wrong_answers": ["a", "b", "c"]}'}}]}).encode()  # Supply choices, message, content.
        # Verify request_json(self.settings, 'quiz', {})['wrong_answers'] matches ['a', 'b', 'c'].
        self.assertEqual(request_json(self.settings, 'quiz', {})['wrong_answers'], ['a', 'b', 'c'])
        # Set request from opener.return_value.open.call_args.args[0].
        request = opener.return_value.open.call_args.args[0]
        # Verify request.full_url matches 'https://provider.test/v1/chat/completions'.
        self.assertEqual(request.full_url, 'https://provider.test/v1/chat/completions')
        # Verify request.get_header('Authorization') matches 'Bearer test-secret'.
        self.assertEqual(request.get_header('Authorization'), 'Bearer test-secret')
        # Use HTTPError(request.full_url, 401, 'test-secret', {}, None) to obtain opener.return_value.open.side_effect.
        opener.return_value.open.side_effect = HTTPError(request.full_url, 401, 'test-secret', {}, None)
        # Keep self.assertRaisesRegex(RuntimeError, 'HTTP 401') active for this block.
        with self.assertRaisesRegex(RuntimeError, 'HTTP 401') as caught:
            # Call request_json with settings.
            request_json(self.settings, 'quiz', {})
        # Check Not In for 'test-secret'.
        self.assertNotIn('test-secret', str(caught.exception))

    # Verify that endpoint and credential binding.
    def test_endpoint_and_credential_binding(self):
        # Read each url from the supplied literal.
        for url in ('http://provider.test', 'https://user:pass@provider.test', 'https://provider.test?key=abc'):
            # Keep self.assertRaises(ValueError) active for this block.
            with self.assertRaises(ValueError):
                # Call validate_endpoint with url.
                validate_endpoint(url)
        # Set self.settings.api_key_url to 'https://different.test/v1'.
        self.settings.api_key_url = 'https://different.test/v1'
        # Keep self.assertRaisesRegex(ValueError, 'different API provider') active for this block.
        with self.assertRaisesRegex(ValueError, 'different API provider'):
            # Call request_json with settings.
            request_json(self.settings, 'quiz', {})

    # Verify that keys not persisted and cleared on failure.
    def test_keys_not_persisted_and_cleared_on_failure(self):
        # Build the mapping for body.
        body = dict(direction='reverse', length=1, provider='api', api_url=self.settings.api_url,
                    api_model='test-model', api_key='test-secret', api_key_url=self.settings.api_url)  # Supply api_model, api_key, api_key_url.
        # Use self.api.dispatch('POST', '/quiz/start', body) to obtain state.
        state = self.api.dispatch('POST', '/quiz/start', body)
        # Call save_settings with settings.
        save_settings(self.settings)
        # Read each path from (self.root / 'data').glob('*.json').
        for path in (self.root / 'data').glob('*.json'):
            # Check Not In for 'test-secret'.
            self.assertNotIn('test-secret', path.read_text())
            # Check Not In for 'api_key'.
            self.assertNotIn('api_key', path.read_text())
        # Verify self.settings.api_key matches ''.
        self.assertEqual(self.settings.api_key, '')
        # Set session from self.api.sessions[state['session_id']].
        session = self.api.sessions[state['session_id']]
        # Verify session['filters']['provider'] matches 'api'.
        self.assertEqual(session['filters']['provider'], 'api')
        # Keep patch.object(self.api.engine, 'operate', side_effect=RuntimeError('failure')) active for this block.
        with patch.object(self.api.engine, 'operate', side_effect=RuntimeError('failure')):
            # Keep self.assertRaises(RuntimeError) active for this block.
            with self.assertRaises(RuntimeError):
                # Call self.api.dispatch with 'POST'.
                self.api.dispatch('POST', '/quiz/next', dict(session_id=state['session_id'], api_key='test-secret'))
        # Verify self.settings.api_key matches ''.
        self.assertEqual(self.settings.api_key, '')

    # Verify that provider is session specific.
    def test_provider_is_session_specific(self):
        # Call self.api.engine.apply_session_model with {'filters': {'provider': 'api', 'api_model': 'cloud'}}.
        self.api.engine.apply_session_model({'filters': {'provider': 'api', 'api_model': 'cloud'}})
        # Verify self.settings.generation_provider matches 'api'.
        self.assertEqual(self.settings.generation_provider, 'api')
        # Call self.api.engine.apply_session_model with {'filters': {'model': 'local'}}.
        self.api.engine.apply_session_model({'filters': {'model': 'local'}})
        # Verify self.settings.generation_provider matches 'ollama'.
        self.assertEqual(self.settings.generation_provider, 'ollama')

    # Verify that server reset keeps sessions.
    def test_server_reset_keeps_sessions(self):
        # Use self.api.dispatch('POST', '/quiz/start', dict(direction='reverse', length=1)) to obtain state.
        state = self.api.dispatch('POST', '/quiz/start', dict(direction='reverse', length=1))
        # Call self.api.dispatch with 'POST'.
        self.api.dispatch('POST', '/admin/reset', dict(target='server'))
        # Call assertIn with state['session_id'].
        self.assertIn(state['session_id'], self.api.sessions)
        # Verify len(self.api.backend.terms) matches 4.
        self.assertEqual(len(self.api.backend.terms), 4)
        # Keep self.assertRaises(APIError) active for this block.
        with self.assertRaises(APIError):
            # Call self.api.dispatch with 'POST'.
            self.api.dispatch('POST', '/admin/reset', dict(target='unknown'))

    # Verify that sandbox reset commits only after verification.
    @patch('quiz_backend.api.run_in_sandbox')
    @patch('quiz_backend.api.check_sandbox_available')
    @patch('quiz_backend.api.install_libraries', return_value=('new-image', 'numpy'))
    def test_sandbox_reset_commits_only_after_verification(self, install, check, run):
        # Set original from self.settings.sandbox_image.
        original = self.settings.sandbox_image
        # Use RunResult(exit_code=1) to obtain run.return_value.
        run.return_value = RunResult(exit_code=1)
        # Keep self.assertRaises(APIError) active for this block.
        with self.assertRaises(APIError):
            # Call self.api.dispatch with 'POST'.
            self.api.dispatch('POST', '/admin/reset', dict(target='sandbox'))
        # Verify self.settings.sandbox_image matches original.
        self.assertEqual(self.settings.sandbox_image, original)
        # Use RunResult(stdout='sandbox-ready\n', exit_code=0) to obtain run.return_value.
        run.return_value = RunResult(stdout='sandbox-ready\n', exit_code=0)
        # Call self.api.dispatch with 'POST'.
        self.api.dispatch('POST', '/admin/reset', dict(target='sandbox'))
        # Verify self.settings.sandbox_image matches 'new-image'.
        self.assertEqual(self.settings.sandbox_image, 'new-image')

    # Verify that ollama reset only unloads requested model.
    @patch('quiz_backend.api.build_opener')
    def test_ollama_reset_only_unloads_requested_model(self, opener):
        # Call self.api.dispatch with 'POST'.
        self.api.dispatch('POST', '/admin/reset', dict(target='ollama', model='local-model'))
        # Set request from opener.return_value.open.call_args.args[0].
        request = opener.return_value.open.call_args.args[0]
        # Verify json.loads(request.data) matches dict(model='local-model', keep_alive=0, stream=False).
        self.assertEqual(json.loads(request.data), dict(model='local-model', keep_alive=0, stream=False))
