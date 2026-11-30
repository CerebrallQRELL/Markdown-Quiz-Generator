"""Model downloads expose progress without blocking quiz operations."""
# Load io.
import io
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
# Use MagicMock, patch from unittest.mock.
from unittest.mock import MagicMock, patch
# Use HTTPError, URLError from urllib.error.
from urllib.error import HTTPError, URLError

# Use APIError, QuizAPI from quiz_backend.api.
from quiz_backend.api import APIError, QuizAPI
# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use DownloadNotFoundError, MAX_LINE, ModelDownloads from quiz_backend.services.model_downloads.
from quiz_backend.services.model_downloads import (
    DownloadNotFoundError, MAX_LINE, ModelDownloads,
)


# Set SERVICE to 'http://ollama.test:11434'.
SERVICE = 'http://ollama.test:11434'


# Progress line.
def progress_line(**fields):
    # Return json.dumps(fields).encode() + b'\n'.
    return json.dumps(fields).encode() + b'\n'


# Define Model Download Tests.
class ModelDownloadTests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        # Use ModelDownloads() to obtain downloads.
        self.downloads = ModelDownloads()

    # Start without worker.
    def start_without_worker(self, model='qwen3.5:9b'):
        # Keep patch('quiz_backend.services.model_downloads.threading.Thread') active for this block.
        with patch('quiz_backend.services.model_downloads.threading.Thread'):
            # Return self.downloads.start(SERVICE, model).
            return self.downloads.start(SERVICE, model)

    # Run stream.
    def run_stream(self, stream, model='qwen3.5:9b'):
        # Use self.start_without_worker(model) to obtain job.
        job = self.start_without_worker(model)
        # Use MagicMock() to obtain response.
        response = MagicMock()
        # Set response.readline.side_effect from io.BytesIO(stream).readline.
        response.readline.side_effect = io.BytesIO(stream).readline
        # Use MagicMock() to obtain opener.
        opener = MagicMock()
        # Set opener.open.return_value.__enter__.return_value from response.
        opener.open.return_value.__enter__.return_value = response
        # Keep patch(…) active for this block.
        with patch('quiz_backend.services.model_downloads.build_opener', return_value=opener):
            # Call self.downloads._run with SERVICE.
            self.downloads._run(SERVICE, job['download_id'], job['model'])
        # Return (self.downloads.get(SERVICE, job['download_id']), opener).
        return self.downloads.get(SERVICE, job['download_id']), opener

    # Verify that stream reports aggregate layer progress and completion.
    def test_stream_reports_aggregate_layer_progress_and_completion(self):
        # Use self.start_without_worker() to obtain job.
        job = self.start_without_worker()
        # Use iter(…) to obtain lines.
        lines = iter([
            progress_line(status='pulling manifest'),  # Supply status.
            progress_line(status='pulling layer a', digest='sha256:a', total=10, completed=5),  # Supply status, digest, total, completed.
            progress_line(status='pulling layer a', digest='sha256:a', completed=10),  # Supply status, digest, completed.
            progress_line(status='pulling layer b', digest='sha256:b', total=20, completed=4),  # Supply status, digest, total, completed.
            progress_line(status='pulling layer b', digest='sha256:b', completed=20),  # Supply status, digest, completed.
            progress_line(status='success'),  # Supply status.
        ])
        # Prepare snapshots for this operation.
        snapshots = []

        # Readline.
        def readline(limit):
            # Append self.downloads.get(SERVICE, job['download_id']) to snapshots.
            snapshots.append(self.downloads.get(SERVICE, job['download_id']))
            # Return next(lines, b'').
            return next(lines, b'')

        # Use MagicMock() to obtain opener.
        opener = MagicMock()
        # Set opener.open.return_value.__enter__.return_value.readline.side_effect from readline.
        opener.open.return_value.__enter__.return_value.readline.side_effect = readline
        # Keep patch(…) active for this block.
        with patch('quiz_backend.services.model_downloads.build_opener', return_value=opener):
            # Call self.downloads._run with SERVICE.
            self.downloads._run(SERVICE, job['download_id'], job['model'])
        # Call assertIn with (14, 30).
        self.assertIn((14, 30), [(row['completed'], row['total']) for row in snapshots])
        # Use self.downloads.get(SERVICE, job['download_id']) to obtain result.
        result = self.downloads.get(SERVICE, job['download_id'])
        # Verify result['status'] matches 'complete'.
        self.assertEqual(result['status'], 'complete')
        # Verify (result['completed'], result['total']) matches (30, 30).
        self.assertEqual((result['completed'], result['total']), (30, 30))
        # Set request from opener.open.call_args.args[0].
        request = opener.open.call_args.args[0]
        # Verify request.full_url matches SERVICE + '/api/pull'.
        self.assertEqual(request.full_url, SERVICE + '/api/pull')
        # Verify json.loads(request.data) matches {'model': 'qwen3.5:9b', 'stream': True}.
        self.assertEqual(json.loads(request.data), {'model': 'qwen3.5:9b', 'stream': True})
        # Status callers cannot mutate the worker's saved state.
        result['status'] = 'error'
        # Verify self.downloads.get(SERVICE, job['download_id'])['status'] matches 'complete'.
        self.assertEqual(self.downloads.get(SERVICE, job['download_id'])['status'], 'complete')

    # Verify that error eof and malformed or oversize streams finish with retryable error.
    def test_error_eof_and_malformed_or_oversize_streams_finish_with_retryable_error(self):
        # Prepare cases for this operation.
        cases = [
            (progress_line(error='model not found'), 'model not found'),  # Supply error.
            (progress_line(status='pulling manifest'), 'before confirming success'),  # Supply status.
            (b'not JSON\n', ''),  # Complete the inputs for cases.
            (b'[]\n', 'invalid download progress'),  # Complete the inputs for cases.
            (b'x' * (MAX_LINE + 1), 'size limit'),  # Complete the inputs for cases.
            (progress_line(status='pulling', digest='layer', total=100, completed=-1), 'byte counts'),  # Supply status, digest, total, completed.
            (progress_line(status='pulling', digest='layer', total=100, completed=101), 'byte counts'),  # Supply status, digest, total, completed.
            (progress_line(status='pulling', digest='layer', total=True, completed=0), 'byte counts'),  # Supply status, digest, total, completed.
        ]
        # Read each (stream, message) from cases.
        for stream, message in cases:
            # Keep self.subTest(message=message, stream=stream[:80]) active for this block.
            with self.subTest(message=message, stream=stream[:80]):
                # Use ModelDownloads() to obtain downloads.
                self.downloads = ModelDownloads()
                # Use self.run_stream(stream) to obtain (result, _).
                result, _ = self.run_stream(stream)
                # Verify result['status'] matches 'error'.
                self.assertEqual(result['status'], 'error')
                # Call assertTrue with result['error'].
                self.assertTrue(result['error'])
                # Call assertIn with message.
                self.assertIn(message, result['error'])
                # Use self.start_without_worker() to obtain retried.
                retried = self.start_without_worker()
                # Call assertNotEqual with retried['download_id'].
                self.assertNotEqual(retried['download_id'], result['download_id'])
                # Verify retried['status'] matches 'downloading'.
                self.assertEqual(retried['status'], 'downloading')

    # Verify that http and connection errors release active download.
    def test_http_and_connection_errors_release_active_download(self):
        # Prepare errors for this operation.
        errors = [
            (HTTPError(SERVICE, 404, 'Not Found', {}, io.BytesIO(b'{"error":"unknown model"}')), '404'),  # Complete the inputs for errors.
            (URLError('connection refused'), 'disconnected or timed out'),  # Complete the inputs for errors.
        ]
        # Read each (failure, message) from errors.
        for failure, message in errors:
            # Keep self.subTest(message=message) active for this block.
            with self.subTest(message=message):
                # Use ModelDownloads() to obtain downloads.
                self.downloads = ModelDownloads()
                # Use self.start_without_worker() to obtain job.
                job = self.start_without_worker()
                # Use MagicMock() to obtain opener.
                opener = MagicMock()
                # Set opener.open.side_effect from failure.
                opener.open.side_effect = failure
                # Keep patch(…) active for this block.
                with patch('quiz_backend.services.model_downloads.build_opener', return_value=opener):
                    # Call self.downloads._run with SERVICE.
                    self.downloads._run(SERVICE, job['download_id'], job['model'])
                # Use self.downloads.get(SERVICE, job['download_id']) to obtain result.
                result = self.downloads.get(SERVICE, job['download_id'])
                # Verify result['status'] matches 'error'.
                self.assertEqual(result['status'], 'error')
                # Call assertIn with message.
                self.assertIn(message, result['error'])
                # Call assertNotEqual with self.start_without_worker()['download_id'].
                self.assertNotEqual(self.start_without_worker()['download_id'], result['download_id'])

    # Verify that same active model is normalized and deduplicated.
    def test_same_active_model_is_normalized_and_deduplicated(self):
        # Keep patch('quiz_backend.services.model_downloads.threading.Thread') active for this block.
        with patch('quiz_backend.services.model_downloads.threading.Thread') as worker:
            # Use self.downloads.start(SERVICE + '/', '  qwen3.5  ') to obtain first.
            first = self.downloads.start(SERVICE + '/', '  qwen3.5  ')
            # Use self.downloads.start(SERVICE, 'qwen3.5:latest') to obtain second.
            second = self.downloads.start(SERVICE, 'qwen3.5:latest')
        # Verify first['download_id'] matches second['download_id'].
        self.assertEqual(first['download_id'], second['download_id'])
        # Verify second['model'] matches 'qwen3.5:latest'.
        self.assertEqual(second['model'], 'qwen3.5:latest')
        # Call worker.assert_called_once().
        worker.assert_called_once()
        # Check the single call to worker.return_value.start and its arguments.
        worker.return_value.start.assert_called_once_with()

    # Verify that api returns busy 409 and unknown download 404.
    def test_api_returns_busy_409_and_unknown_download_404(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use QuizAPI(…) to obtain api.
            api = QuizAPI(QuizBackend(Settings(data_path=directory, ollama_url=SERVICE)),
                          downloads=self.downloads)  # Supply downloads.
            # Keep patch('quiz_backend.services.model_downloads.threading.Thread') active for this block.
            with patch('quiz_backend.services.model_downloads.threading.Thread'):
                # Use api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'}) to obtain job.
                job = api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'})
                # Verify api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'}) matches job.
                self.assertEqual(api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'}), job)
                # Keep self.assertRaises(APIError) active for this block.
                with self.assertRaises(APIError) as busy:
                    # Call api.dispatch with 'POST'.
                    api.dispatch('POST', '/models/pull', {'model': 'other-model:7b'})
                # Verify busy.exception.status matches 409.
                self.assertEqual(busy.exception.status, 409)
            # Verify api.dispatch('GET', '/models/pull/' + job['download_id'], {})['status'] matches 'downloading'.
            self.assertEqual(api.dispatch('GET', '/models/pull/' + job['download_id'], {})['status'],
                             'downloading')  # Complete the inputs for self.assertEqual.
            # Keep self.assertRaises(APIError) active for this block.
            with self.assertRaises(APIError) as missing:
                # Call api.dispatch with 'GET'.
                api.dispatch('GET', '/models/pull/unknown', {})
            # Verify missing.exception.status matches 404.
            self.assertEqual(missing.exception.status, 404)
            # Keep self.assertRaises(DownloadNotFoundError) active for this block.
            with self.assertRaises(DownloadNotFoundError):
                # Call self.downloads.get with 'http://different-ollama.test:11434'.
                self.downloads.get('http://different-ollama.test:11434', job['download_id'])

    # Verify that api rejects invalid model names without starting a worker.
    def test_api_rejects_invalid_model_names_without_starting_a_worker(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use QuizAPI(…) to obtain api.
            api = QuizAPI(QuizBackend(Settings(data_path=directory, ollama_url=SERVICE)),
                          downloads=self.downloads)  # Supply downloads.
            # Keep patch('quiz_backend.services.model_downloads.threading.Thread') active for this block.
            with patch('quiz_backend.services.model_downloads.threading.Thread') as worker:
                # Read each model from the supplied literal.
                for model in ('', ' ', 'http://models.test/qwen', '../model', 'model name', ';command', 123):
                    # Keep self.subTest(model=model), self.assertRaises(APIError) active for this block.
                    with self.subTest(model=model), self.assertRaises(APIError) as invalid:
                        # Call api.dispatch with 'POST'.
                        api.dispatch('POST', '/models/pull', {'model': model})
                    # Verify invalid.exception.status matches 400.
                    self.assertEqual(invalid.exception.status, 400)
                # Confirm worker received no calls.
                worker.assert_not_called()

    # Verify that connected vaults share one download manager.
    def test_connected_vaults_share_one_download_manager(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Use QuizAPI(…) to obtain api.
            api = QuizAPI(QuizBackend(Settings(data_path=str(root / 'data'), ollama_url=SERVICE)),
                          downloads=self.downloads)  # Supply downloads.
            # Prepare children for this operation.
            children = []
            # Read each name from ('first', 'second').
            for name in ('first', 'second'):
                # Set vault from root / name.
                vault = root / name
                # Call vault.mkdir().
                vault.mkdir()
                # Use api.connect_vault({'vault_key': str(vault)}) to obtain connection.
                connection = api.connect_vault({'vault_key': str(vault)})
                # Append api.vaults[connection['vault_id']] to children.
                children.append(api.vaults[connection['vault_id']])
            # Check Is for children entry for 0 model downloads.
            self.assertIs(children[0].model_downloads, self.downloads)
            # Check Is for children entry for 1 model downloads.
            self.assertIs(children[1].model_downloads, self.downloads)
            # Keep patch('quiz_backend.services.model_downloads.threading.Thread') active for this block.
            with patch('quiz_backend.services.model_downloads.threading.Thread') as worker:
                # Use children[0].dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'}) to obtain first.
                first = children[0].dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'})
                # Use children[1].dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'}) to obtain second.
                second = children[1].dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'})
            # Verify first['download_id'] matches second['download_id'].
            self.assertEqual(first['download_id'], second['download_id'])
            # Call worker.assert_called_once().
            worker.assert_called_once()

    # Verify that streaming download does not block quiz lock or status polling.
    def test_streaming_download_does_not_block_quiz_lock_or_status_polling(self):
        # Collect (reading, release, finished, stats_done) from range(4).
        reading, release, finished, stats_done = (threading.Event() for _ in range(4))

        # Define Blocking Response.
        class BlockingResponse:
            # Enter.
            def __enter__(self):
                # Return self.
                return self

            # Exit.
            def __exit__(self, *_):
                # Set on finished.
                finished.set()

            # Readline.
            def readline(self, limit):
                # Set on reading.
                reading.set()
                # Take this branch when not release.wait(5).
                if not release.wait(5):
                    # Return progress_line(error='Test release timed out').
                    return progress_line(error='Test release timed out')
                # Return progress_line(status='success').
                return progress_line(status='success')

        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use QuizAPI(…) to obtain api.
            api = QuizAPI(QuizBackend(Settings(data_path=directory, ollama_url=SERVICE)),
                          downloads=self.downloads)  # Supply downloads.
            # Use MagicMock() to obtain opener.
            opener = MagicMock()
            # Use BlockingResponse() to obtain opener.open.return_value.
            opener.open.return_value = BlockingResponse()
            # Keep patch(…) active for this block.
            with patch('quiz_backend.services.model_downloads.build_opener', return_value=opener):
                # Use api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'}) to obtain job.
                job = api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'})
                # Ensure cleanup runs on every exit.
                try:
                    # Call assertTrue with reading.wait(2).
                    self.assertTrue(reading.wait(2), 'Download worker did not start reading the stream.')
                    # Verify api.dispatch('GET', '/models/pull/' + job['download_id'], {})['status'] matches 'downloading'.
                    self.assertEqual(api.dispatch('GET', '/models/pull/' + job['download_id'], {})['status'],
                                     'downloading')  # Complete the inputs for self.assertEqual.
                    # Prepare result for this operation.
                    result = []

                    # Read stats.
                    def read_stats():
                        # Append api.dispatch('GET', '/stats', {}) to result.
                        result.append(api.dispatch('GET', '/stats', {}))
                        # Set on stats done.
                        stats_done.set()

                    # Use threading.Thread(target=read_stats, daemon=True) to obtain stats_thread.
                    stats_thread = threading.Thread(target=read_stats, daemon=True)
                    # Start stats thread.
                    stats_thread.start()
                    # Call assertTrue with stats_done.wait(2).
                    self.assertTrue(stats_done.wait(2), 'Download held the quiz/database lock.')
                    # Verify result[0]['total'] matches 0.
                    self.assertEqual(result[0]['total'], 0)
                    # Join stats thread.
                    stats_thread.join(timeout=1)
                finally:  # Finish cleanup even if the operation raises an exception.
                    # Set on release.
                    release.set()
                    # Call assertTrue with finished.wait(2).
                    self.assertTrue(finished.wait(2), 'Download worker did not finish after release.')
            # Verify self.downloads.get(SERVICE, job['download_id'])['status'] matches 'complete'.
            self.assertEqual(self.downloads.get(SERVICE, job['download_id'])['status'], 'complete')


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main on unittest.
    unittest.main()
