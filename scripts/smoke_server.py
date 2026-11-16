"""Smoke-test the running Compose HTTPS backend without exposing its token."""
import argparse
import json
from pathlib import Path
import ssl
import subprocess
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, HTTPSHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ai', action='store_true', help='Also request uncached Ollama distractors')
    args = parser.parse_args()
    with TemporaryDirectory() as temporary:
        ca = Path(temporary) / 'ca.crt'
        subprocess.run(['docker', 'compose', 'cp', 'backend:/certs/ca.crt', str(ca)],
                       cwd=ROOT, check=True, capture_output=True, timeout=30)
        token = subprocess.check_output(['docker', 'compose', 'exec', '-T', 'backend',
            'cat', '/certs/token'], cwd=ROOT, text=True, timeout=30).strip()
        opener = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context(cafile=str(ca))))
        identity = ''

        def call(path, body=None, auth=token):
            request = Request('https://127.0.0.1:8765' + path,
                data=None if body is None else json.dumps(body).encode(),
                headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + auth,
                         'X-Quiz-Vault': identity})
            with opener.open(request, timeout=180) as response:
                return json.load(response)

        health = call('/health')
        assert health['managed'] and health['sandbox'] and health['ollama'], health
        try:
            call('/health', auth='')
            raise AssertionError('Unauthenticated access succeeded')
        except HTTPError as error:
            assert error.code == 401
        identity = call('/vault/connect', {'vault_key': 'm4-compose-smoke'})['vault_id']
        content = '#quiz\nVariable:: A name referring to a value.\nLoop:: Repeated execution of a block.\nFunction:: A reusable block of code.\nList:: An ordered mutable collection.\n```python\nprint(1 + 2)\n```'
        call('/sync/file', {'source_file': 'M4 smoke.md', 'content': content})
        session = call('/quiz/start', {'quiz_type': 'multiple-choice', 'length': 1, 'direction': 'reverse'})
        assert len(session['question']['answers']) == 4
        coding = call('/quiz/start', {'quiz_type': 'coding', 'length': 1, 'difficulty': 'easy'})
        assert coding['question'] and coding['question']['expected_output'].strip()
        if args.ai:
            generated = call('/quiz/start', {'quiz_type': 'multiple-choice', 'length': 1, 'direction': 'forward'})
            assert generated['question'], generated.get('preparation_error')
            assert len(generated['question']['answers']) == 4
        print('PASS: Compose HTTPS certificate verification, 401 rejection, uploaded notes, MC, real coding sandbox' +
              (', live Ollama distractors.' if args.ai else '.'))


if __name__ == '__main__':
    main()
