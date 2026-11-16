"""Start a real API process and verify a saved quiz survives a restart."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]


def main():
    with TemporaryDirectory(prefix='quiz-smoke-') as temporary:
        token = secrets.token_hex(32)
        env = dict(os.environ, QUIZ_API_TOKEN=token, DATA_PATH=temporary)
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        base = f'http://127.0.0.1:{port}'
        opener = build_opener(ProxyHandler({}))
        identity = ''

        def launch():
            return subprocess.Popen([sys.executable, '-m', 'quiz_backend.api', '--managed', '--port', str(port)],
                cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                **({'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}))

        def call(path, data=None, auth=token):
            request = Request(base + path, data=None if data is None else json.dumps(data).encode(),
                headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + auth,
                         'X-Quiz-Vault': identity})
            with opener.open(request, timeout=5) as response:
                return json.load(response)

        def connect(process):
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError('Smoke-test backend exited before becoming ready.')
                try:
                    return call('/vault/connect', {'vault_key': 'smoke-vault'})['vault_id']
                except OSError:
                    time.sleep(.1)
            raise RuntimeError('Smoke-test backend startup timed out.')

        process = launch()
        try:
            identity = connect(process)
            try:
                call('/stats', auth='')
                raise AssertionError('Unauthenticated request succeeded.')
            except HTTPError as error:
                assert error.code == 401
            try:
                call('/sync/file', {'source_file': '../escape.md', 'content': 'bad'})
                raise AssertionError('Path traversal succeeded.')
            except HTTPError as error:
                assert error.code == 400
            terms = {'Alpha': 'A', 'Beta': 'B', 'Gamma': 'C', 'Delta': 'D'}
            content = '#quiz\n' + '\n'.join(f'{term}:: {definition}' for definition, term in terms.items())
            call('/sync/file', {'source_file': 'lesson.md', 'content': content})
            session = call('/quiz/start', {'quiz_type': 'multiple-choice', 'direction': 'reverse', 'length': 1})
            question = session['question']
            correct = terms[question['prompt'].split('\n')[-1]]
            answer = next(a for a in question['answers'] if a['text'] == correct)
            answered = call('/quiz/answer', {'session_id': session['session_id'],
                'question_id': question['question_id'], 'request_id': 'smoke-answer', 'answer_id': answer['id']})
            assert answered['result']['correct']
            process.terminate()
            process.wait(timeout=10)
            process = launch()
            identity = connect(process)
            resumed = call('/quiz/resume', {'session_id': session['session_id']})
            assert resumed['question'] == answered['question']
            assert call('/stats')['correct'] == 1
            completed = call('/quiz/next', {'session_id': session['session_id']})
            assert completed['complete']
            print('PASS: real HTTP startup, 401/400 errors, upload, quiz, answer, JSON persistence, restart/resume.')
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == '__main__':
    main()
