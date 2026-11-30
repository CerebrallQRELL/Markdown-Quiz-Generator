"""Check how server-mode vaults receive uploaded notes and keep their settings separate."""
# Load json.
import json
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load threading.
import threading
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch
# Use ThreadingHTTPServer from http.server.
from http.server import ThreadingHTTPServer
# Use Request, urlopen from urllib.request.
from urllib.request import Request, urlopen
# Use HTTPError from urllib.error.
from urllib.error import HTTPError

# Use APIError, QuizAPI, make_handler from quiz_backend.api.
from quiz_backend.api import APIError, QuizAPI, make_handler
# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use questions from quiz_backend.quiz.
from quiz_backend.quiz import questions
# Use RunResult from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult


# Define Deployment Tests.
class DeploymentTests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        # Use TemporaryDirectory() to obtain tmp.
        self.tmp = TemporaryDirectory()
        # Register tmp cleanup for test cleanup.
        self.addCleanup(self.tmp.cleanup)
        # Resolve the path for root.
        self.root = Path(self.tmp.name)
        # Use Settings(vault_path=str(self.root), data_path=str(self.root / 'data')) to obtain settings.
        self.settings = Settings(vault_path=str(self.root), data_path=str(self.root / 'data'))
        # Use QuizAPI(QuizBackend(self.settings)) to obtain api.
        self.api = QuizAPI(QuizBackend(self.settings))
        # Use self.api.connect_vault({'vault_key': 'my-private-key'}) to obtain connection.
        self.connection = self.api.connect_vault({'vault_key': 'my-private-key'})
        # Set vault from self.api.vaults[self.connection['vault_id']].
        self.vault = self.api.vaults[self.connection['vault_id']]

    # Upload.
    def upload(self, path='note.md', content='#quiz\nOne:: First', **extra):
        # Return self.vault.dispatch(…).
        return self.vault.dispatch('POST', '/sync/file', dict(source_file=path, content=content, **extra))

    # Verify that vault libraries restore without affecting other vaults.
    def test_vault_libraries_restore_without_affecting_other_vaults(self):
        # Keep patch(…) active for this block.
        with patch('quiz_backend.api.install_libraries', return_value=('quiz:custom', 'numpy')):
            # Call self.vault.dispatch with 'POST'.
            self.vault.dispatch('POST', '/libraries', {'packages': 'numpy'})
        # Use QuizAPI(QuizBackend(self.settings)) to obtain restored.
        restored = QuizAPI(QuizBackend(self.settings))
        # Use restored.connect_vault({'vault_key': 'my-private-key'}) to obtain connection.
        connection = restored.connect_vault({'vault_key': 'my-private-key'})
        # Verify restored.vaults[connection['vault_id']].backend.settings.sandbox_image matches 'quiz:custom'.
        self.assertEqual(restored.vaults[connection['vault_id']].backend.settings.sandbox_image, 'quiz:custom')
        # Use restored.connect_vault({'vault_key': 'another-vault'}) to obtain other.
        other = restored.connect_vault({'vault_key': 'another-vault'})
        # Verify restored.vaults[other['vault_id']].backend.settings.python_libraries matches ''.
        self.assertEqual(restored.vaults[other['vault_id']].backend.settings.python_libraries, '')

    # Verify that remote uses uploaded notes and stable identity.
    def test_remote_uses_uploaded_notes_and_stable_identity(self):
        # Keep self.assertRaises(APIError) active for this block.
        with self.assertRaises(APIError):
            # Call self.api.connect_vault with {'vault_path': str(self.root)}.
            self.api.connect_vault({'vault_path': str(self.root)})
        # Upload.
        self.upload()
        # Verify self.vault.stats()['total'] matches 1.
        self.assertEqual(self.vault.stats()['total'], 1)
        # Call assertFalse with (self.root / 'note.md').exists().
        self.assertFalse((self.root / 'note.md').exists())
        # Verify connection matches self.api.connect_vault({'vault_key': 'my-private-key'}).
        self.assertEqual(self.connection, self.api.connect_vault({'vault_key': 'my-private-key'}))
        # Use self.api.connect_vault({'vault_key': 'other'}) to obtain other.
        other = self.api.connect_vault({'vault_key': 'other'})
        # Verify self.api.vaults[other['vault_id']].stats()['total'] matches 0.
        self.assertEqual(self.api.vaults[other['vault_id']].stats()['total'], 0)

    # Verify that upload paths manifest and rename.
    def test_upload_paths_manifest_and_rename(self):
        # Read each path from ('../outside.md', 'C:/note.md', '/tmp/a.md', '.obsidian/config.md').
        for path in ('../outside.md', 'C:/note.md', '/tmp/a.md', '.obsidian/config.md'):
            # Keep self.assertRaises(APIError) active for this block.
            with self.assertRaises(APIError): self.upload(path)
        # Upload.
        self.upload()
        # Set self.vault.backend.terms[0]['mastery'] to 4.
        self.vault.backend.terms[0]['mastery'] = 4
        # Call upload with 'renamed.md'.
        self.upload('renamed.md', old_path='note.md')
        # Verify self.vault.backend.terms[0]['mastery'] matches 4.
        self.assertEqual(self.vault.backend.terms[0]['mastery'], 4)
        # Keep self.assertRaises(APIError) active for this block.
        with self.assertRaises(APIError): self.upload('renamed.md', old_path='renamed.md')
        # Call upload with 'folder/second.md'.
        self.upload('folder/second.md', '#quiz\nTwo:: Second')
        # Call self.vault.dispatch with 'POST'.
        self.vault.dispatch('POST', '/sync/manifest', {'files': ['renamed.md']})
        # Verify self.vault.stats()['total'] matches 1.
        self.assertEqual(self.vault.stats()['total'], 1)
        # Call upload with 'renamed.md'.
        self.upload('renamed.md', None)
        # Verify self.vault.stats()['total'] matches 0.
        self.assertEqual(self.vault.stats()['total'], 0)

    # Verify that model survives reconnect.
    def test_model_survives_reconnect(self):
        # Call self.vault.dispatch with 'POST'.
        self.vault.dispatch('POST', '/model', {'model': 'example:model'})
        # Use QuizAPI(QuizBackend(self.settings)) to obtain restarted.
        restarted = QuizAPI(QuizBackend(self.settings))
        # Use restarted.connect_vault({'vault_key': 'my-private-key'}) to obtain connected.
        connected = restarted.connect_vault({'vault_key': 'my-private-key'})
        # Verify restarted.vaults[connected['vault_id']].backend.settings.ollama_model matches 'example:model'.
        self.assertEqual(restarted.vaults[connected['vault_id']].backend.settings.ollama_model, 'example:model')

    # Verify that http auth and server restart protection.
    def test_http_auth_and_server_restart_protection(self):
        # Use ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.api, 'secret')) to obtain server.
        from quiz_backend.credentials import Credentials
        credentials = Credentials(self.root)
        import base64
        token = base64.b64encode(f'{credentials.username}:{credentials.password}'.encode()).decode()
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.api, credentials))
        # Use threading.Thread(target=server.serve_forever, daemon=True) to obtain thread.
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        # Register server server close for test cleanup.
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        # Set base from f'http://127.0.0.1:{server.server_port}'.
        base = f'http://127.0.0.1:{server.server_port}/api/v1'
        # Read each (route, token, expected) from the list of values.
        for route, token, expected in [('/vault/connect', '', 401), ('/admin/restart', token, 403), ('/sync', token, 403)]:
            # Use Request(…) to obtain req.
            req = Request(base + route, data=b'{}', headers={'Content-Type': 'application/json', 'Authorization': 'Basic ' + token})
            # Keep self.assertRaises(HTTPError) active for this block.
            with self.assertRaises(HTTPError) as error: urlopen(req)
            # Verify error.exception.code matches expected.
            self.assertEqual(error.exception.code, expected)

    # Verify that cached json avoids ollama.
    def test_cached_json_avoids_ollama(self):
        # Upload.
        self.upload()
        # Set row from self.vault.backend.terms[0].
        row = self.vault.backend.terms[0]
        # Prepare row['wrong_answers'] for this operation.
        row['wrong_answers'] = ['Wrong one', 'Wrong two', 'Wrong three']
        # Call self.vault.backend.save with 'term'.
        self.vault.backend.save('term')
        # Use QuizBackend(self.vault.backend.settings) to obtain reloaded.
        reloaded = QuizBackend(self.vault.backend.settings)
        # Keep patch(…) active for this block.
        with patch('quiz_backend.quiz.term_quiz.generate_wrong_answers', side_effect=AssertionError('Should use JSON')):
            # Use reloaded.term_question(reloaded.terms[0], 'forward') to obtain question.
            question = reloaded.term_question(reloaded.terms[0], 'forward')
        # Verify len(question['choices']) matches 4.
        self.assertEqual(len(question['choices']), 4)

    # Verify that expression output and actionable errors.
    def test_expression_output_and_actionable_errors(self):
        # Prepare observed for this operation.
        observed = []
        # Runner.
        def runner(code, settings):
            # Append code to observed.
            observed.append(code)
            # Return RunResult(stdout='3\n', exit_code=0).
            return RunResult(stdout='3\n', exit_code=0)
        # Use questions.coding_instance(…) to obtain q.
        q = questions.coding_instance({'original_code': '1 + 2'}, self.settings, 'easy', runner=runner)
        # Verify '1 + 2' matches observed[0].
        self.assertEqual('1 + 2', observed[0])
        # Verify q['expected_output'] matches '3\n'.
        self.assertEqual(q['expected_output'], '3\n')
        # Read each (result, message) from the list of values.
        for result, message in [(RunResult(exit_code=0), 'produces no output'),
                (RunResult(timed_out=True), 'time limit'),  # Supply timed_out.
                (RunResult(stderr='NameError: missing', exit_code=1), 'NameError: missing')]:  # Supply stderr, exit_code.
            # Keep self.assertRaisesRegex(ValueError, message) active for this block.
            with self.assertRaisesRegex(ValueError, message):
                # Call questions.coding_instance with {'original_code': 'print(1)'}.
                questions.coding_instance({'original_code': 'print(1)'}, self.settings, 'easy', runner=lambda *_: result)

    # Verify that expression real sandbox.
    @unittest.skipUnless(os.getenv('RUN_DOCKER_TESTS') == '1', 'Requires Docker')
    def test_expression_real_sandbox(self):
        # Use questions.coding_instance(…) to obtain q.
        q = questions.coding_instance({'original_code': 'print(1 + 2)'}, self.settings, 'easy')
        # Verify q['expected_output'] matches '3\n'.
        self.assertEqual(q['expected_output'], '3\n')
        # Call assertTrue with questions.grade_coding(q, q['solutions'], self.settings)['correct'].
        self.assertTrue(questions.grade_coding(q, q['solutions'], self.settings)['correct'])

