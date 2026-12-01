"""Exercise backend requests and check their session replies and saved state."""
# Load json.
import json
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
# Use HTTPError from urllib.error.
from urllib.error import HTTPError
# Use Request, urlopen from urllib.request.
from urllib.request import Request, urlopen

# Use APIError, QuizAPI, make_handler from quiz_backend.api.
from quiz_backend.api import APIError, QuizAPI, make_handler
# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use parse_markdown, digest, normalize_code from quiz_backend.notes.parser.
from quiz_backend.notes.parser import parse_markdown, digest, normalize_code


# Define APITests.
class APITests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        self.enterContext(patch('quiz_backend.quiz.term_quiz.request_json',
                                return_value={'verdict': 'pass', 'wrong_answers': ['Alternative A', 'Alternative B', 'Alternative C']}))
        # Use TemporaryDirectory() to obtain temp.
        self.temp = TemporaryDirectory()
        # Register temp cleanup for test cleanup.
        self.addCleanup(self.temp.cleanup)
        # Resolve the path for root.
        self.root = Path(self.temp.name)
        # Set note from self.root / 'note.md'.
        self.note = self.root / 'note.md'
        # Write the text to note.
        self.note.write_text('#quiz #Study\nOne:: First\nTwo:: Second\nThree:: Third\nFour:: Fourth\n'
                             '```python\nprint(1)\n```\n```python\nprint(1)\n```', encoding='utf-8')  # Supply encoding.
        # Use QuizAPI(…) to obtain api.
        self.api = QuizAPI(QuizBackend(Settings(vault_path=str(self.root), data_path=str(self.root / 'data'))))
        # Call call with '/sync'.
        self.call('/sync')

    # Call.
    def call(self, path, data=None):
        # Return self.api.dispatch('POST', path, data or {}).
        return self.api.dispatch('POST', path, data or {})

    def test_ollama_health_distinguishes_offline_missing_model_and_ready(self):
        configured = self.api.regeneration_settings().ollama_model
        self.api.backend.settings.ollama_model = 'session-specific-model'
        with (
            patch.object(self.api, 'installed_models', side_effect=[OSError(), [], [configured + ':latest']]),
            patch('quiz_backend.api.check_sandbox_available'),
            patch('quiz_backend.api.time.monotonic', side_effect=[0, 6, 6, 12, 12]),
        ):
            self.assertEqual(self.api.health()['ollama_status'], 'offline')
            self.assertEqual(self.api.health()['ollama_status'], 'model_missing')
            health = self.api.health()
            self.assertTrue(health['ollama'])
            self.assertEqual(health['ollama_status'], 'ready')
            self.assertEqual(health['ollama_model'], configured)

    # Verify that library settings persist and failed install keeps previous image.
    def test_library_settings_persist_and_failed_install_keeps_previous_image(self):
        # Keep patch(…) active for this block.
        with patch('quiz_backend.api.install_libraries', return_value=('quiz:test', 'numpy')):
            # Verify self.call('/libraries', {'packages': 'numpy'}) matches {'packages': 'numpy'}.
            self.assertEqual(self.call('/libraries', {'packages': 'numpy'}), {'packages': 'numpy'})
        # Verify self.api.backend.settings.sandbox_image matches 'quiz:test'.
        self.assertEqual(self.api.backend.settings.sandbox_image, 'quiz:test')
        # Verify self.api.dispatch('GET', '/libraries', {}) matches {'packages': 'numpy'}.
        self.assertEqual(self.api.dispatch('GET', '/libraries', {}), {'packages': 'numpy'})
        # Keep patch(…) active for this block.
        with patch('quiz_backend.api.install_libraries', side_effect=RuntimeError('No matching distribution')):
            # Keep self.assertRaisesRegex(APIError, 'No matching distribution') active for this block.
            with self.assertRaisesRegex(APIError, 'No matching distribution'):
                # Call call with '/libraries'.
                self.call('/libraries', {'packages': 'badpackage'})
        # Verify self.api.backend.settings.sandbox_image matches 'quiz:test'.
        self.assertEqual(self.api.backend.settings.sandbox_image, 'quiz:test')
        # Decode the JSON into saved.
        saved = json.loads((self.root / 'data/settings.json').read_text())
        # Verify saved['python_libraries'] matches 'numpy'.
        self.assertEqual(saved['python_libraries'], 'numpy')

    # Verify that term session keys idempotency and completion.
    def test_term_session_keys_idempotency_and_completion(self):
        # Use self.call('/quiz/start', dict(direction='reverse', length=1)) to obtain start.
        start = self.call('/quiz/start', dict(direction='reverse', length=1))
        # Check Not In for 'correct_index'.
        self.assertNotIn('correct_index', start['question'])
        # Set session from self.api.sessions[start['session_id']].
        session = self.api.sessions[start['session_id']]
        # Build the mapping for payload.
        payload = dict(session_id=start['session_id'], question_id=start['question']['question_id'],
                       request_id='grade', answer_id=session['question']['answers'][session['question']['correct_index']]['id'])  # Supply index.
        # Use self.call('/quiz/answer', payload) to obtain answer.
        answer = self.call('/quiz/answer', payload)
        # Verify answer entry for 'correct'.
        self.assertTrue(answer['result']['correct'])
        # Verify answer matches self.call('/quiz/answer', payload).
        self.assertEqual(answer, self.call('/quiz/answer', payload))
        # Verify self.api.stats()['correct'] matches 1.
        self.assertEqual(self.api.stats()['correct'], 1)
        # Use self.call('/quiz/next', dict(session_id=start['session_id'])) to obtain end.
        end = self.call('/quiz/next', dict(session_id=start['session_id']))
        # Verify end entry for 'complete'.
        self.assertTrue(end['complete'])
        # Verify end['progress']['percent'] matches 100.
        self.assertEqual(end['progress']['percent'], 100)

    # Verify that no repeats and due filter.
    def test_no_repeats_and_due_filter(self):
        # Use self.call('/quiz/start', dict(direction='reverse', length='all')) to obtain start.
        start = self.call('/quiz/start', dict(direction='reverse', length='all'))
        # Collect distinct items in seen.
        seen = set()
        # Repeat while not start['complete'].
        while not start['complete']:
            # Set question from start['question'].
            question = start['question']
            # Check Not In for question entry for 'source_id'.
            self.assertNotIn(question['source_id'], seen)
            # Call seen.add with question['source_id'].
            seen.add(question['source_id'])
            # Set private from self.api.sessions[start['session_id']]['question'].
            private = self.api.sessions[start['session_id']]['question']
            # Call call with '/quiz/answer'.
            self.call('/quiz/answer', dict(session_id=start['session_id'], question_id=question['question_id'], request_id=question['question_id'], answer_id=private['answers'][private['correct_index']]['id']))
            # Use self.call('/quiz/next', dict(session_id=start['session_id'])) to obtain start.
            start = self.call('/quiz/next', dict(session_id=start['session_id']))
        # Verify len(seen) matches 4.
        self.assertEqual(len(seen), 4)
        # Keep self.assertRaisesRegex(APIError, 'No due') active for this block.
        with self.assertRaisesRegex(APIError, 'No due'):
            # Call call with '/quiz/start'.
            self.call('/quiz/start', dict(due_only=True))

    # Verify that modified and deleted sources invalidate question.
    def test_modified_and_deleted_sources_invalidate_question(self):
        # Use self.call('/quiz/start', dict(direction='reverse')) to obtain start.
        start = self.call('/quiz/start', dict(direction='reverse'))
        # Set question from start['question'].
        question = start['question']
        # Write 'Unrelated:: New' to note.
        self.note.write_text('Unrelated:: New', encoding='utf-8')
        # Keep self.assertRaisesRegex(APIError, 'changed or was deleted') active for this block.
        with self.assertRaisesRegex(APIError, 'changed or was deleted'):
            # Call call with '/quiz/answer'.
            self.call('/quiz/answer', dict(session_id=start['session_id'], question_id=question['question_id'], request_id='grade', answer_id='stale'))
        # Unlink note.
        self.note.unlink()
        # Call call with '/sync/file'.
        self.call('/sync/file', dict(source_file='note.md', content=self.note.read_text() if self.note.exists() else None))
        # Verify self.api.stats()['total'] matches 0.
        self.assertEqual(self.api.stats()['total'], 0)

    # Verify that rename preserves mastery and duplicate code occurrences.
    def test_rename_preserves_mastery_and_duplicate_code_occurrences(self):
        # Set self.api.backend.terms[0]['mastery'] to 4.
        self.api.backend.terms[0]['mastery'] = 4
        # Set self.api.backend.codes[1]['mastery'] to 3.
        self.api.backend.codes[1]['mastery'] = 3
        # Verify len(self.api.backend.codes) matches 2.
        self.assertEqual(len(self.api.backend.codes), 2)
        # Call assertNotEqual with *[r['source_id'] for r in self.api.backend.codes].
        self.assertNotEqual(*[r['source_id'] for r in self.api.backend.codes])
        # Call self.note.rename with self.root / 'renamed.md'.
        self.note.rename(self.root / 'renamed.md')
        # Call call with '/sync/file'.
        self.call('/sync/file', dict(source_file='renamed.md', old_path='note.md', content=(self.root / 'renamed.md').read_text()))
        # Verify self.api.backend.terms[0]['mastery'] matches 4.
        self.assertEqual(self.api.backend.terms[0]['mastery'], 4)
        # Verify self.api.backend.codes[1]['mastery'] matches 3.
        self.assertEqual(self.api.backend.codes[1]['mastery'], 3)
        # Call assertTrue with all((r['source_file'] == 'renamed.md' for r in self.api.backend.codes)).
        self.assertTrue(all(r['source_file'] == 'renamed.md' for r in self.api.backend.codes))

    # Verify that paths and no generation during sync.
    def test_paths_and_no_generation_during_sync(self):
        # Read each value from ('../outside.md', '/absolute.md', 'C:/secret.md', 'folder\\note.md').
        for value in ('../outside.md', '/absolute.md', 'C:/secret.md', 'folder\\note.md'):
            # Keep self.assertRaises(APIError) active for this block.
            with self.assertRaises(APIError):
                # Call call with '/sync/file'.
                self.call('/sync/file', dict(source_file=value))
        # Write 'One:: Changed' to note.
        self.note.write_text('One:: Changed', encoding='utf-8')
        # Keep patch('quiz_backend.backend.generate_wrong_answers') active for this block.
        with patch('quiz_backend.backend.generate_wrong_answers') as generate:
            # Call call with '/sync/file'.
            self.call('/sync/file', dict(source_file='note.md', content=self.note.read_text() if self.note.exists() else None))
            # Confirm generate received no calls.
            generate.assert_not_called()

    # Verify that code cache and stale question.
    def test_code_cache_and_stale_question(self):
        # Set row from self.api.backend.codes[0].
        row = self.api.backend.codes[0]
        # Call row.update().
        row.update(generated_code='print(2)', blank_code='print(<BLANK>)', answer='2',
                   expected_output='2\n', generation_hash='hash', difficulty='medium')  # Supply expected_output, generation_hash, difficulty.
        # Call self.api.backend.save with 'code'.
        self.api.backend.save('code')
        # Keep patch(…), patch('quiz_backend.backend.generate_code_quiz') active for this block.
        with patch('quiz_backend.quiz.questions.run_in_sandbox', return_value=__import__('quiz_backend.services.sandbox', fromlist=['RunResult']).RunResult(stdout='2\n', exit_code=0)), patch('quiz_backend.backend.generate_code_quiz') as generate:
            # Use call(…) to obtain question.
            session = self.call('/quiz/start', dict(quiz_type='coding', length=1, source_file='note.md', code_hash=digest(normalize_code('print(1)')), occurrence=1))
            # Confirm generate received no calls.
            generate.assert_not_called()
        # Check Not In for 'answer'.
        question = session['question']
        self.assertNotIn('answer', question)
        # Write 'No code here.' to note.
        self.note.write_text('No code here.', encoding='utf-8')
        # Keep self.assertRaisesRegex(APIError, 'question changed') active for this block.
        with self.assertRaisesRegex(APIError, 'question changed'):
            # Call call with '/quiz/code/answer'.
            self.call('/quiz/answer', dict(session_id=session['session_id'], question_id=question['question_id'], request_id='grade', answers={}))

    # Verify that quiz marker include exclude dates and auto tags.
    def test_quiz_marker_include_exclude_dates_and_auto_tags(self):
        # Write the text to note.
        self.note.write_text('#quiz #Python #2026-10-14\nA:: Alpha\n'
                             '#quiz #Other #2026-10-15\nB:: Beta\n'  # Complete the inputs for self.note.write_text.
                             '#Python\nHidden:: Hidden definition\n'  # Complete the inputs for self.note.write_text.
                             'C:: Gamma #quiz #date/2026-10-16\n', encoding='utf-8')  # Supply encoding.
        # Call call with '/sync'.
        self.call('/sync')
        # Verify self.api.stats()['total'] matches 3.
        self.assertEqual(self.api.stats()['total'], 3)
        # Check Not In for 'quiz'.
        self.assertNotIn('quiz', self.api.dispatch('GET', '/tags', {})['tags'])
        # Verify the values of r, dict, self matches ['A', 'C'].
        self.assertEqual([r['term'] for r in self.api.matching(dict(tags=['Python'], exclude_tags=['Other']))], ['A', 'C'])
        # Verify the values of r, dict, self matches ['A', 'B'].
        self.assertEqual([r['term'] for r in self.api.matching(dict(date_from='2026-10-14', date_to='2026-10-15'))], ['A', 'B'])
        # Verify [r['term'] for r in self.api.matching(dict(date_from='2026-10-16'))] matches ['C'].
        self.assertEqual([r['term'] for r in self.api.matching(dict(date_from='2026-10-16'))], ['C'])
        # Verify len(self.api.matching(dict(exclude_tags=['quiz']))) matches 3.
        self.assertEqual(len(self.api.matching(dict(exclude_tags=['quiz']))), 3)
        # Keep self.assertRaisesRegex(APIError, 'Start date') active for this block.
        with self.assertRaisesRegex(APIError, 'Start date'):
            # Call self.api.matching with dict(date_from='2026-10-16', date_to='2026-10-14').
            self.api.matching(dict(date_from='2026-10-16', date_to='2026-10-14'))

    # Verify that frontmatter and label tags.
    def test_frontmatter_and_label_tags(self):
        # Use parse_markdown(…) to obtain (terms, _).
        terms, _ = parse_markdown('---\ntags:\n  - quiz\n  - date/2026-10-14\n---\nA:: Alpha\n#Other\nB:: Beta', 'tags.md')
        # Call assertTrue with all(('quiz' in row['tags'] for row in terms)).
        self.assertTrue(all('quiz' in row['tags'] for row in terms))
        # Verify terms[0]['source_line'] matches 6.
        self.assertEqual(terms[0]['source_line'], 6)
        # Use parse_markdown('**Term:** A #quiz\n**Definition:** Alpha #Python', 'tags.md') to obtain (terms, _).
        terms, _ = parse_markdown('**Term:** A #quiz\n**Definition:** Alpha #Python', 'tags.md')
        # Verify terms[0]['tags'] matches ['quiz', 'Python'].
        self.assertEqual(terms[0]['tags'], ['quiz', 'Python'])
        # Verify terms[0]['term'] matches 'A'.
        self.assertEqual(terms[0]['term'], 'A')

    # Verify that two connected vaults do not use default folder.
    def test_two_connected_vaults_do_not_use_default_folder(self):
        # Prepare roots for this operation.
        roots = [self.root / 'real-a', self.root / 'real-b']
        # Prepare ids for this operation.
        ids = []
        # Read each (index, root) from enumerate(roots).
        for index, root in enumerate(roots):
            # Call root.mkdir().
            root.mkdir()
            # Write the formatted text to the combined value.
            (root / 'note.md').write_text(f'#quiz\nReal{index}:: From Obsidian\n```python\nprint({index + 10})\n```', encoding='utf-8')
            # Use self.api.connect_vault(dict(vault_key=str(root))) to obtain connected.
            connected = self.api.connect_vault(dict(vault_key=str(root)))
            # Append connected['vault_id'] to ids.
            ids.append(connected['vault_id'])
            # Set target from self.api.vaults[ids[-1]].
            target = self.api.vaults[ids[-1]]
            # Call target.dispatch with 'POST'.
            for note in root.glob('*.md'):
                target.dispatch('POST', '/sync/file', {'source_file': note.name, 'content': note.read_text()})
            # Verify [r['term'] for r in target.eligible()] matches [f'Real{index}'].
            self.assertEqual([r['term'] for r in target.eligible()], [f'Real{index}'])
            # Verify target.backend.codes[0]['original_code'] matches f'print({index + 10})'.
            self.assertEqual(target.backend.codes[0]['original_code'], f'print({index + 10})')
        # Call assertNotEqual with ids[0].
        self.assertNotEqual(ids[0], ids[1])
        # Call assertNotEqual with self.api.vaults[ids[0]].backend.settings.data_path.
        self.assertNotEqual(self.api.vaults[ids[0]].backend.settings.data_path, self.api.vaults[ids[1]].backend.settings.data_path)
        # Verify self.api.stats()['total'] matches 4.
        self.assertEqual(self.api.stats()['total'], 4)
        # Verify self.api.connect_vault(dict(vault_key=str(roots[0])))['vault_id'] matches ids[0].
        self.assertEqual(self.api.connect_vault(dict(vault_key=str(roots[0])))['vault_id'], ids[0])

    def test_copied_settings_can_only_claim_existing_progress_once(self):
        from uuid import uuid4
        old = self.api.connect_vault({'vault_key': '/config/vault'})
        vault = self.api.vaults[old['vault_id']]
        vault.sync_file({'source_file': 'same.md', 'content': '#quiz\nOriginal:: Existing study data'})
        original = {'vault_key': '/config/vault', 'client_key': str(uuid4())}
        clone = {**original, 'client_key': str(uuid4())}
        first = self.api.activate_client(original)['vault_id']
        self.assertIs(self.api.request_target(first), vault)
        second = self.api.activate_client(clone)['vault_id']
        self.assertEqual(self.api.request_target(second).stats()['total'], 0)
        self.assertIs(self.api.request_target(first, passive=True), vault)
        self.assertEqual(self.api.active_lease, second)
        with self.assertRaises(APIError):
            self.api.request_target(first)
        restored = QuizAPI(QuizBackend(self.api.backend.settings))
        second = restored.activate_client(clone)['vault_id']
        self.assertEqual(restored.request_target(second).stats()['total'], 0)
        first = restored.activate_client(original)['vault_id']
        self.assertEqual(restored.request_target(first).stats()['total'], 1)

    def test_expired_vault_and_origin(self):
        from quiz_backend.credentials import Credentials
        credentials = Credentials(self.root)
        import base64
        token = base64.b64encode(f'{credentials.username}:{credentials.password}'.encode()).decode()
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.api, credentials))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}/api/v1/tags'
        for headers, status in [({'X-Quiz-Vault': 'expired'}, 409), ({'Origin': 'https://untrusted.example'}, 403)]:
            with self.assertRaises(HTTPError) as caught:
                urlopen(Request(url, headers={**headers, 'Authorization': 'Basic ' + token}))
            self.assertEqual(caught.exception.code, status)
