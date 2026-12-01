"""Exercise terminal quiz commands and the Ollama client, including unreadable notes and provider failures."""
# Load io.
import io
# Load json.
import json
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use Mock, patch from unittest.mock.
from unittest.mock import Mock, patch
# Use HTTPError, URLError from urllib.error.
from urllib.error import HTTPError, URLError

# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use main from quiz_backend.main.
from quiz_backend.main import main
# Use request_json from quiz_backend.services.ollama.
from quiz_backend.services.ollama import request_json


# Define CLITests.
class CLITests(unittest.TestCase):
    # Verify that scan tags and reverse quiz progress.
    def test_scan_tags_and_reverse_quiz_progress(self):
        # Keep TemporaryDirectory(), patch.dict('os.environ', {}, clear=True) active for this block.
        with TemporaryDirectory() as directory, patch.dict('os.environ', {}, clear=True):
            # Resolve the path for root.
            root = Path(directory)
            # Set note from root / 'notes.md'.
            note = root / 'notes.md'
            # Write the text to note.
            note.write_text('#Study\nOne:: First\nTwo:: Second\nThree:: Third\nFour:: Fourth', encoding='utf-8')
            # Prepare args for this operation.
            args = ['--vault', str(root), '--data', str(root / 'data')]
            # Keep patch('sys.stdout', new_callable=io.StringIO) active for this block.
            with patch('sys.stdout', new_callable=io.StringIO) as output:
                # Verify main([*args, 'rescan']) matches 0.
                self.assertEqual(main([*args, 'rescan']), 0)
                # Call assertIn with '4 active terms'.
                self.assertIn('4 active terms', output.getvalue())
            # Keep patch('sys.stdout', new_callable=io.StringIO) active for this block.
            with patch('sys.stdout', new_callable=io.StringIO) as output:
                # Verify main([*args, 'tags']) matches 0.
                self.assertEqual(main([*args, 'tags']), 0)
                # Call assertIn with 'Study'.
                self.assertIn('Study', output.getvalue())
            self.enterContext(patch("quiz_backend.quiz.term_quiz.request_json",
                                    return_value={"verdict": "pass", "wrong_answers": ["X", "Y", "Z"]}))
            # Term quiz, all tags, reverse mode, one question, answer A, exit.
            with patch('builtins.input', side_effect=['1', '', '3', '1', 'A', '6']), patch('sys.stdout', new_callable=io.StringIO):
                # Verify main(args) matches 0.
                self.assertEqual(main(args), 0)
            # Decode the JSON into rows.
            rows = json.loads((root / 'data' / 'terms.json').read_text())
            # Verify sum((r['correct_count'] + r['incorrect_count'] for r in rows)) matches 1.
            self.assertEqual(sum(r['correct_count'] + r['incorrect_count'] for r in rows), 1)
            # Verify sum((len(r['history']) for r in rows)) matches 1.
            self.assertEqual(sum(len(r['history']) for r in rows), 1)

    # Verify that missing vault and corrupt json.
    def test_missing_vault_and_corrupt_json(self):
        # Keep TemporaryDirectory(), patch.dict('os.environ', {}, clear=True), patch('sys.stdout', new_callable=io.StringIO) active for this block.
        with TemporaryDirectory() as directory, patch.dict('os.environ', {}, clear=True), patch('sys.stdout', new_callable=io.StringIO):
            # Verify main(['--data', directory, '--vault', directory + '/missing', 'rescan']) matches 1.
            self.assertEqual(main(['--data', directory, '--vault', directory + '/missing', 'rescan']), 1)
            # Set path from Path(directory) / 'terms.json'.
            path = Path(directory) / 'terms.json'
            # Write '{bad' to path.
            path.write_text('{bad')
            # Verify main(['--data', directory, 'terms']) matches 1.
            self.assertEqual(main(['--data', directory, 'terms']), 1)
            # Verify path.read_text() matches '{bad'.
            self.assertEqual(path.read_text(), '{bad')


# Define Ollama Tests.
class OllamaTests(unittest.TestCase):
    # Verify that structured local request.
    def test_structured_local_request(self):
        # Create a test double for response.
        response = Mock()
        # Use json.dumps({'response': '{"wrong_answers": ["a", "b", "c"]}'}).encode() to obtain response.read.return_value.
        response.read.return_value = json.dumps({'response': '{"wrong_answers": ["a", "b", "c"]}'}).encode()
        # Create a test double for opener.
        opener = Mock()
        # Create a test double for opener.open.return_value.__enter__.
        opener.open.return_value.__enter__ = Mock(return_value=response)
        # Create a test double for opener.open.return_value.__exit__.
        opener.open.return_value.__exit__ = Mock(return_value=False)
        # Keep patch('quiz_backend.services.ollama.build_opener', return_value=opener) active for this block.
        with patch('quiz_backend.services.ollama.build_opener', return_value=opener):
            # Use request_json(…) to obtain result.
            result = request_json(Settings(ollama_model='local-model'), 'prompt', {'type': 'object'})
        # Verify result['wrong_answers'] matches ['a', 'b', 'c'].
        self.assertEqual(result['wrong_answers'], ['a', 'b', 'c'])
        # Set request from opener.open.call_args.args[0].
        request = opener.open.call_args.args[0]
        # Decode the JSON into payload.
        payload = json.loads(request.data)
        # Verify payload['model'] matches 'local-model'.
        self.assertEqual(payload['model'], 'local-model')
        # Verify payload['format'] matches {'type': 'object'}.
        self.assertEqual(payload['format'], {'type': 'object'})
        # Call assertFalse with payload['stream'].
        self.assertFalse(payload['stream'])

    # Verify that unavailable.
    def test_unavailable(self):
        # Keep patch('quiz_backend.services.ollama.build_opener') active for this block.
        with patch('quiz_backend.services.ollama.build_opener') as opener:
            # Use URLError('offline') to obtain opener.return_value.open.side_effect.
            opener.return_value.open.side_effect = URLError('offline')
            # Keep self.assertRaisesRegex(RuntimeError, 'Ollama unavailable') active for this block.
            with self.assertRaisesRegex(RuntimeError, 'Ollama unavailable'):
                # Call request_json with Settings().
                request_json(Settings(), 'prompt', {})

    # Verify that missing model shows server error and recovery.
    def test_missing_model_shows_server_error_and_recovery(self):
        # Keep patch('quiz_backend.services.ollama.build_opener') active for this block.
        with patch('quiz_backend.services.ollama.build_opener') as opener:
            # Use HTTPError(…) to obtain opener.return_value.open.side_effect.
            opener.return_value.open.side_effect = HTTPError('http://localhost:11434', 404,
                'Not Found', {}, io.BytesIO(b'{"error":"model qwen3 not found"}'))  # Complete the inputs for opener.return_value.open.side_effect.
            # Keep assertRaisesRegex(…) active for this block.
            with self.assertRaisesRegex(RuntimeError, 'model qwen3 not found.*ollama pull qwen3'):
                # Call request_json with Settings().
                request_json(Settings(), 'prompt', {})


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main on unittest.
    unittest.main()
