"""Model downloads expose progress without blocking quiz operations."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError

from quiz_backend.api import APIError, QuizAPI
from quiz_backend.backend import QuizBackend
from quiz_backend.config import Settings
from quiz_backend.services.model_downloads import (
    DownloadNotFoundError, MAX_LINE, ModelDownloads,
)


SERVICE = 'http://ollama.test:11434'


def progress_line(**fields):
    return json.dumps(fields).encode() + b'\n'


class ModelDownloadTests(unittest.TestCase):
    def setUp(self):
        self.downloads = ModelDownloads()

    def start_without_worker(self, model='qwen3.5:9b'):
        with patch('quiz_backend.services.model_downloads.threading.Thread'):
            return self.downloads.start(SERVICE, model)

    def run_stream(self, stream, model='qwen3.5:9b'):
        job = self.start_without_worker(model)
        response = MagicMock()
        response.readline.side_effect = io.BytesIO(stream).readline
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch('quiz_backend.services.model_downloads.build_opener', return_value=opener):
            self.downloads._run(SERVICE, job['download_id'], job['model'])
        return self.downloads.get(SERVICE, job['download_id']), opener

    def test_stream_reports_aggregate_layer_progress_and_completion(self):
        job = self.start_without_worker()
        lines = iter([
            progress_line(status='pulling manifest'),
            progress_line(status='pulling layer a', digest='sha256:a', total=10, completed=5),
            progress_line(status='pulling layer a', digest='sha256:a', completed=10),
            progress_line(status='pulling layer b', digest='sha256:b', total=20, completed=4),
            progress_line(status='pulling layer b', digest='sha256:b', completed=20),
            progress_line(status='success'),
        ])
        snapshots = []

        def readline(limit):
            snapshots.append(self.downloads.get(SERVICE, job['download_id']))
            return next(lines, b'')

        opener = MagicMock()
        opener.open.return_value.__enter__.return_value.readline.side_effect = readline
        with patch('quiz_backend.services.model_downloads.build_opener', return_value=opener):
            self.downloads._run(SERVICE, job['download_id'], job['model'])
        self.assertIn((14, 30), [(row['completed'], row['total']) for row in snapshots])
        result = self.downloads.get(SERVICE, job['download_id'])
        self.assertEqual(result['status'], 'complete')
        self.assertEqual((result['completed'], result['total']), (30, 30))
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, SERVICE + '/api/pull')
        self.assertEqual(json.loads(request.data), {'model': 'qwen3.5:9b', 'stream': True})
        # Status callers cannot mutate the worker's saved state.
        result['status'] = 'error'
        self.assertEqual(self.downloads.get(SERVICE, job['download_id'])['status'], 'complete')

    def test_error_eof_and_malformed_or_oversize_streams_finish_with_retryable_error(self):
        cases = [
            (progress_line(error='model not found'), 'model not found'),
            (progress_line(status='pulling manifest'), 'before confirming success'),
            (b'not JSON\n', ''),
            (b'[]\n', 'invalid download progress'),
            (b'x' * (MAX_LINE + 1), 'size limit'),
            (progress_line(status='pulling', digest='layer', total=100, completed=-1), 'byte counts'),
            (progress_line(status='pulling', digest='layer', total=100, completed=101), 'byte counts'),
            (progress_line(status='pulling', digest='layer', total=True, completed=0), 'byte counts'),
        ]
        for stream, message in cases:
            with self.subTest(message=message, stream=stream[:80]):
                self.downloads = ModelDownloads()
                result, _ = self.run_stream(stream)
                self.assertEqual(result['status'], 'error')
                self.assertTrue(result['error'])
                self.assertIn(message, result['error'])
                retried = self.start_without_worker()
                self.assertNotEqual(retried['download_id'], result['download_id'])
                self.assertEqual(retried['status'], 'downloading')

    def test_http_and_connection_errors_release_active_download(self):
        errors = [
            (HTTPError(SERVICE, 404, 'Not Found', {}, io.BytesIO(b'{"error":"unknown model"}')), '404'),
            (URLError('connection refused'), 'disconnected or timed out'),
        ]
        for failure, message in errors:
            with self.subTest(message=message):
                self.downloads = ModelDownloads()
                job = self.start_without_worker()
                opener = MagicMock()
                opener.open.side_effect = failure
                with patch('quiz_backend.services.model_downloads.build_opener', return_value=opener):
                    self.downloads._run(SERVICE, job['download_id'], job['model'])
                result = self.downloads.get(SERVICE, job['download_id'])
                self.assertEqual(result['status'], 'error')
                self.assertIn(message, result['error'])
                self.assertNotEqual(self.start_without_worker()['download_id'], result['download_id'])

    def test_same_active_model_is_normalized_and_deduplicated(self):
        with patch('quiz_backend.services.model_downloads.threading.Thread') as worker:
            first = self.downloads.start(SERVICE + '/', '  qwen3.5  ')
            second = self.downloads.start(SERVICE, 'qwen3.5:latest')
        self.assertEqual(first['download_id'], second['download_id'])
        self.assertEqual(second['model'], 'qwen3.5:latest')
        worker.assert_called_once()
        worker.return_value.start.assert_called_once_with()

    def test_api_returns_busy_409_and_unknown_download_404(self):
        with TemporaryDirectory() as directory:
            api = QuizAPI(QuizBackend(Settings(data_path=directory, ollama_url=SERVICE)),
                          downloads=self.downloads)
            with patch('quiz_backend.services.model_downloads.threading.Thread'):
                job = api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'})
                self.assertEqual(api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'}), job)
                with self.assertRaises(APIError) as busy:
                    api.dispatch('POST', '/models/pull', {'model': 'other-model:7b'})
                self.assertEqual(busy.exception.status, 409)
            self.assertEqual(api.dispatch('GET', '/models/pull/' + job['download_id'], {})['status'],
                             'downloading')
            with self.assertRaises(APIError) as missing:
                api.dispatch('GET', '/models/pull/unknown', {})
            self.assertEqual(missing.exception.status, 404)
            with self.assertRaises(DownloadNotFoundError):
                self.downloads.get('http://different-ollama.test:11434', job['download_id'])

    def test_api_rejects_invalid_model_names_without_starting_a_worker(self):
        with TemporaryDirectory() as directory:
            api = QuizAPI(QuizBackend(Settings(data_path=directory, ollama_url=SERVICE)),
                          downloads=self.downloads)
            with patch('quiz_backend.services.model_downloads.threading.Thread') as worker:
                for model in ('', ' ', 'http://models.test/qwen', '../model', 'model name', ';command', 123):
                    with self.subTest(model=model), self.assertRaises(APIError) as invalid:
                        api.dispatch('POST', '/models/pull', {'model': model})
                    self.assertEqual(invalid.exception.status, 400)
                worker.assert_not_called()

    def test_connected_vaults_share_one_download_manager(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            api = QuizAPI(QuizBackend(Settings(data_path=str(root / 'data'), ollama_url=SERVICE)),
                          downloads=self.downloads)
            children = []
            for name in ('first', 'second'):
                vault = root / name
                vault.mkdir()
                connection = api.connect_vault({'vault_path': str(vault)})
                children.append(api.vaults[connection['vault_id']])
            self.assertIs(children[0].model_downloads, self.downloads)
            self.assertIs(children[1].model_downloads, self.downloads)
            with patch('quiz_backend.services.model_downloads.threading.Thread') as worker:
                first = children[0].dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'})
                second = children[1].dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'})
            self.assertEqual(first['download_id'], second['download_id'])
            worker.assert_called_once()

    def test_streaming_download_does_not_block_quiz_lock_or_status_polling(self):
        reading, release, finished, stats_done = (threading.Event() for _ in range(4))

        class BlockingResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                finished.set()

            def readline(self, limit):
                reading.set()
                if not release.wait(5):
                    return progress_line(error='Test release timed out')
                return progress_line(status='success')

        with TemporaryDirectory() as directory:
            api = QuizAPI(QuizBackend(Settings(data_path=directory, ollama_url=SERVICE)),
                          downloads=self.downloads)
            opener = MagicMock()
            opener.open.return_value = BlockingResponse()
            with patch('quiz_backend.services.model_downloads.build_opener', return_value=opener):
                job = api.dispatch('POST', '/models/pull', {'model': 'qwen3.5:9b'})
                try:
                    self.assertTrue(reading.wait(2), 'Download worker did not start reading the stream.')
                    self.assertEqual(api.dispatch('GET', '/models/pull/' + job['download_id'], {})['status'],
                                     'downloading')
                    result = []

                    def read_stats():
                        result.append(api.dispatch('GET', '/stats', {}))
                        stats_done.set()

                    stats_thread = threading.Thread(target=read_stats, daemon=True)
                    stats_thread.start()
                    self.assertTrue(stats_done.wait(2), 'Download held the quiz/database lock.')
                    self.assertEqual(result[0]['total'], 0)
                    stats_thread.join(timeout=1)
                finally:
                    release.set()
                    self.assertTrue(finished.wait(2), 'Download worker did not finish after release.')
            self.assertEqual(self.downloads.get(SERVICE, job['download_id'])['status'], 'complete')


if __name__ == '__main__':
    unittest.main()
