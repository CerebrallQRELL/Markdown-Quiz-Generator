"""Exercise the Docker image on an ephemeral loopback port with private test data."""
import base64
import json
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def docker(*args):
    return subprocess.check_output(['docker', *args], cwd=ROOT, text=True, timeout=180).strip()


def main():
    name = 'markdown-quiz-test-' + secrets.token_hex(6)
    image = 'markdown-quiz-refactor-check'
    docker('build', '-q', '-f', 'deployment/images/Dockerfile', '--target', 'backend', '-t', image, '.')
    container_test = Path('/.dockerenv').exists()
    network = ['--network', 'container:' + socket.gethostname()] if container_test else ['-p', '127.0.0.1::8765']
    docker('run', '-d', '--name', name, '-e', 'DATA_PATH=/data', '-e', 'OLLAMA_URL=http://127.0.0.1:11434', *network, image)
    def address():
        host = '127.0.0.1:8765' if container_test else docker('port', name, '8765/tcp')
        return 'https://' + host + '/api/v1'
    try:
        base = address()
        for _ in range(120):
            if 'Quiz API https://' in docker('logs', name):
                break
            time.sleep(.25)
        else:
            raise RuntimeError('Container did not initialize TLS')
        login = json.loads(docker('exec', name, 'python', '-m', 'quiz_backend.credentials', '--show-login'))
        with TemporaryDirectory() as temp:
            ca = Path(temp) / 'ca.crt'
            docker('cp', name + ':/certs/ca.crt', str(ca))
            context = ssl.create_default_context(cafile=str(ca))
        authorization = ''
        vault = ''
        def call(route, body=None):
            req = Request(base + route, data=None if body is None else json.dumps(body).encode(),
                          headers={'Content-Type': 'application/json', 'Authorization': authorization,
                                   'X-Quiz-Vault': vault})
            with urlopen(req, context=context, timeout=5) as reply:
                return json.load(reply)
        def check_status(status, route, body=None):
            try:
                call(route, body)
            except HTTPError as error:
                assert error.code == status, error.code
            else:
                raise AssertionError(f'Expected HTTP {status} for {route}')
        def ready():
            for _ in range(60):
                try:
                    if call('/ready')['ready']:
                        return
                except (URLError, OSError):
                    time.sleep(.25)
            raise RuntimeError('Backend did not become ready')
        # Exercise the reverse-question HTTP path without downloading a model in CI.
        with TemporaryDirectory() as temp:
            stub = Path(temp) / 'model.py'
            stub.write_text("""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
class Model(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_response(200)
        self.end_headers()
        reply = {'verdict': 'pass'} if 'verdict' in request['format']['properties'] else {'wrong_answers': ['X', 'Y', 'Z']}
        self.wfile.write(json.dumps({'response': json.dumps(reply)}).encode())
HTTPServer(('127.0.0.1', 11434), Model).serve_forever()
""", encoding='utf-8')
            docker('cp', str(stub), name + ':/tmp/model.py')
        docker('exec', '-d', name, 'python', '/tmp/model.py')
        for _ in range(20):
            probe = subprocess.run(['docker', 'exec', name, 'python', '-c',
                "import socket; socket.create_connection(('127.0.0.1', 11434), timeout=1).close()"],
                capture_output=True, timeout=5)
            if probe.returncode == 0:
                break
            time.sleep(.1)
        else:
            raise RuntimeError('The test model did not start')
        ready()
        try:
            urlopen(base + '/ready', timeout=5)
        except URLError as error:
            assert isinstance(error.reason, ssl.SSLCertVerificationError)
        else:
            raise AssertionError('Untrusted CA was accepted')
        check_status(401, '/health')
        authorization = 'Basic ' + base64.b64encode((login['username'] + ':' + login['password']).encode()).decode()
        gui = {'vault_key': name, 'client_key': str(uuid4())}
        laptop = {**gui, 'client_key': str(uuid4())}
        vault = call('/vault/connect', gui)['vault_id']
        call('/sync/file', {'source_file': 'lesson.md', 'content': '#quiz\nA:: One\nB:: Two\nC:: Three\nD:: Four'})
        state = call('/quiz/start', {'direction': 'reverse', 'quiz_type': 'multiple-choice', 'length': 1})
        assert state['question'], state.get('preparation_error') or 'Question generation failed'
        assert len(state['question']['answers']) == 4
        vault = call('/vault/connect', laptop)['vault_id']
        assert call('/stats')['total'] == 0
        call('/sync/file', {'source_file': 'lesson.md', 'content': '#quiz #Laptop\nPersonal:: A laptop note'})
        assert 'Laptop' in call('/tags')['tags']
        docker('restart', name)
        base = address()
        ready()
        check_status(409, '/tags')
        vault = call('/vault/connect', gui)['vault_id']
        assert 'Laptop' not in call('/tags')['tags']
        assert call('/quiz/resume', {'session_id': state['session_id']})['question'] == state['question']
        print('Passed Docker HTTPS login, client switching, separate vaults and persisted session recovery.')
    finally:
        docker('rm', '-f', '-v', name)


if __name__ == '__main__':
    main()
