"""Exercise the Docker image on an ephemeral loopback port with private test data."""
import json
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def docker(*args):
    return subprocess.check_output(['docker', *args], cwd=ROOT, text=True, timeout=180).strip()


def main():
    name = 'markdown-quiz-test-' + secrets.token_hex(6)
    image = 'markdown-quiz-refactor-check'
    docker('build', '-q', '-f', 'deployment/Dockerfile', '--target', 'backend', '-t', image, '.')
    container_test = Path('/.dockerenv').exists()
    network = ['--network', 'container:' + socket.gethostname()] if container_test else ['-p', '127.0.0.1::8765']
    docker('run', '-d', '--name', name, '-e', 'DATA_PATH=/data', *network, image)
    def address():
        host = '127.0.0.1:8765' if container_test else docker('port', name, '8765/tcp')
        return 'https://' + host + '/api/v1'
    try:
        base = address()
        def wait_code():
            for _ in range(120):
                lines = docker('logs', name).splitlines()
                codes = [line.split()[-1] for line in lines if line.startswith('Pairing code')]
                if codes:
                    return codes[-1]
                time.sleep(0.25)
            raise RuntimeError('Container did not initialize TLS')
        code = wait_code()
        with TemporaryDirectory() as temp:
            ca = Path(temp) / 'ca.crt'
            docker('cp', name + ':/certs/ca.crt', str(ca))
            context = ssl.create_default_context(cafile=str(ca))
        token = ''
        vault = ''
        def call(route, body=None):
            req = Request(base + route, data=None if body is None else json.dumps(body).encode(),
                          headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token,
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
        ready()
        try:
            urlopen(base + '/ready', timeout=5)
        except URLError as error:
            assert isinstance(error.reason, ssl.SSLCertVerificationError)
        else:
            raise AssertionError('Untrusted CA was accepted')
        check_status(401, '/health')
        token = call('/auth/pair', {'code': code})['credential']
        check_status(403, '/auth/pair', {'code': code})
        vault = call('/vault/connect', {'vault_key': name})['vault_id']
        call('/sync/file', {'source_file': 'lesson.md', 'content': '#quiz\nA:: One\nB:: Two\nC:: Three\nD:: Four'})
        state = call('/quiz/start', {'direction': 'reverse', 'quiz_type': 'multiple-choice', 'length': 1})
        assert len(state['question']['answers']) == 4
        token = call('/auth/renew', {})['credential']
        docker('restart', name)
        base = address()
        ready()
        check_status(409, '/tags')
        assert vault == call('/vault/connect', {'vault_key': name})['vault_id']
        assert call('/quiz/resume', {'session_id': state['session_id']})['question'] == state['question']
        call('/auth/revoke', {})
        check_status(401, '/tags')
        print('Passed Docker HTTPS, pairing, revocation, vault sync and persisted session recovery.')
    finally:
        docker('rm', '-f', '-v', name)


if __name__ == '__main__':
    main()
