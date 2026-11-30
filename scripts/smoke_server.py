"""Smoke-test the running Compose HTTPS backend without exposing its token."""
# Load argparse.
import argparse
# Load json.
import json
# Use Path from pathlib.
from pathlib import Path
# Load ssl.
import ssl
# Load subprocess.
import subprocess
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Use HTTPError from urllib.error.
from urllib.error import HTTPError
# Use ProxyHandler, HTTPSHandler, Request, build_opener from urllib.request.
from urllib.request import ProxyHandler, HTTPSHandler, Request, build_opener

# Set ROOT from Path(__file__).resolve().parents[1].
ROOT = Path(__file__).resolve().parents[1]


# Run the smoke server entry point.
def main():
    # Use argparse.ArgumentParser(description=__doc__) to obtain parser.
    parser = argparse.ArgumentParser(description=__doc__)
    # Call parser.add_argument with '--ai'.
    parser.add_argument('--ai', action='store_true', help='Also request uncached Ollama distractors')
    # Use parser.parse_args() to obtain args.
    args = parser.parse_args()
    # Keep TemporaryDirectory() active for this block.
    with TemporaryDirectory() as temporary:
        # Set ca from Path(temporary) / 'ca.crt'.
        ca = Path(temporary) / 'ca.crt'
        # Call subprocess.run with ['docker', 'compose', 'cp', 'backend:/certs/ca.crt', str(ca)].
        subprocess.run(['docker', 'compose', 'cp', 'backend:/certs/ca.crt', str(ca)],
                       cwd=ROOT, check=True, capture_output=True, timeout=30)  # Supply cwd, check, capture_output, timeout.
        # Use subprocess.check_output(['docker', 'compose', 'exec', '-T', 'backend', 'cat', '/certs/token'], cwd=ROOT, text=True, timeout=30).strip(…) to obtain token.
        output = subprocess.check_output(['docker', 'compose', 'exec', '-T', 'backend', 'python',
                                          '/app/bootstrap_server.py', '--pair'], cwd=ROOT, text=True, timeout=30)
        code = output.strip().splitlines()[-1].split()[-1]
        token = ''
        opener = build_opener(ProxyHandler({}), HTTPSHandler(context=ssl.create_default_context(cafile=str(ca))))
        # Set identity to ''.
        identity = ''

        # Call.
        def call(path, body=None, auth=None):
            # Use Request(…) to obtain request.
            request = Request('https://127.0.0.1:8765/api/v1' + path,
                data=None if body is None else json.dumps(body).encode(),  # Supply data.
                headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + (token if auth is None else auth),  # Supply headers, Content-Type, Authorization.
                         'X-Quiz-Vault': identity})  # Supply X-Quiz-Vault.
            # Keep opener.open(request, timeout=180) active for this block.
            with opener.open(request, timeout=180) as response:
                # Return json.load(response).
                return json.load(response)

        # Use call('/health') to obtain health.
        token = call('/auth/pair', {'code': code})['credential']
        health = call('/health')
        # Require the expression.
        assert health['sandbox'] and health['ollama'], health
        # Handle HTTPError during this operation.
        try:
            # Call call with '/health'.
            call('/health', auth='')
            # Report Assertion Error.
            raise AssertionError('Unauthenticated access succeeded')
        except HTTPError as error:  # Handle HTTPError from the preceding operation.
            # Require error code equals 401.
            assert error.code == 401
        # Set identity from call('/vault/connect', {'vault_key': 'm4-compose-smoke'})['vault_id'].
        identity = call('/vault/connect', {'vault_key': 'm4-compose-smoke'})['vault_id']
        # Set content to the supplied text.
        content = '#quiz\nVariable:: A name referring to a value.\nLoop:: Repeated execution of a block.\nFunction:: A reusable block of code.\nList:: An ordered mutable collection.\n```python\nprint(1 + 2)\n```'
        # Call call with '/sync/file'.
        call('/sync/file', {'source_file': 'M4 smoke.md', 'content': content})
        # Use call(…) to obtain session.
        session = call('/quiz/start', {'quiz_type': 'multiple-choice', 'length': 1, 'direction': 'reverse'})
        # Require len result equals 4.
        assert len(session['question']['answers']) == 4
        # Use call(…) to obtain coding.
        coding = call('/quiz/start', {'quiz_type': 'coding', 'length': 1, 'difficulty': 'easy'})
        # Require the expression.
        assert coding['question'] and coding['question']['expected_output'].strip()
        # Take this branch when args.ai.
        if args.ai:
            # Use call(…) to obtain generated.
            generated = call('/quiz/start', {'quiz_type': 'multiple-choice', 'length': 1, 'direction': 'forward'})
            # Require generated entry for 'question'.
            assert generated['question'], generated.get('preparation_error')
            # Require len result equals 4.
            assert len(generated['question']['answers']) == 4
        # Show the values of args in the terminal.
        call('/auth/revoke', {})
        print('PASS: Compose HTTPS certificate verification, 401 rejection, uploaded notes, MC, real coding sandbox' +
              (', live Ollama distractors.' if args.ai else '.'))  # Complete the inputs for print.


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main.
    main()
