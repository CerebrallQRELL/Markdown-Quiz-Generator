"""Verify HTTPS at the real HTTP boundary without Docker or Ollama."""
# Load io.
import io
# Load json.
import json
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Load shutil.
import shutil
# Load socket.
import socket
# Load ssl.
import ssl
# Load subprocess.
import subprocess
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
# Use HTTPError, URLError from urllib.error.
from urllib.error import HTTPError, URLError
# Use Request, urlopen from urllib.request.
from urllib.request import Request, urlopen

# Use main from quiz_backend.api.
from quiz_backend.api import main


# Define Server TLSTests.
class ServerTLSTests(unittest.TestCase):
    # Verify that certificate and key must be supplied together.
    def test_certificate_and_key_must_be_supplied_together(self):
        # Read each option from ('--tls-cert', '--tls-key').
        for option in ('--tls-cert', '--tls-key'):
            # Keep self.subTest(option=option), patch('sys.stderr', new_callable=io.StringIO) active for this block.
            with self.subTest(option=option), patch('sys.stderr', new_callable=io.StringIO):
                # Keep self.assertRaises(SystemExit) active for this block.
                with self.assertRaises(SystemExit) as error:
                    # Call main with [option, 'unused.pem'].
                    main([option, 'unused.pem'])
                # Verify error.exception.code matches 2.
                self.assertEqual(error.exception.code, 2)

    # Verify that https verifies certificate and requires token.
    @unittest.skipUnless(shutil.which('openssl'), 'Requires OpenSSL')
    def test_https_verifies_certificate_and_requires_token(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Prepare (cert, key) for this operation.
            cert, key = root / 'server.crt', root / 'server.key'
            # Call subprocess.run with the list of values.
            subprocess.run([
                'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',  # Complete the inputs for subprocess.run.
                '-days', '1', '-subj', '/CN=localhost',  # Complete the inputs for subprocess.run.
                '-addext', 'subjectAltName=DNS:localhost,IP:127.0.0.1',  # Complete the inputs for subprocess.run.
                '-keyout', str(key), '-out', str(cert),  # Complete the inputs for subprocess.run.
            ], check=True, capture_output=True, timeout=30)  # Supply check, capture_output, timeout.
            # Set serve_forever from ThreadingHTTPServer.serve_forever.
            serve_forever = ThreadingHTTPServer.serve_forever

            # Verify.
            def verify(server):
                # Check Is Instance for server socket.
                self.assertIsInstance(server.socket, ssl.SSLSocket)
                # Verify server.socket.context.minimum_version matches ssl.TLSVersion.TLSv1_2.
                self.assertEqual(server.socket.context.minimum_version, ssl.TLSVersion.TLSv1_2)
                # Use threading.Thread(target=serve_forever, args=(server,), daemon=True) to obtain worker.
                worker = threading.Thread(target=serve_forever, args=(server,), daemon=True)
                # Start worker.
                worker.start()
                # Ensure cleanup runs on every exit.
                try:
                    # Set base from f'https://127.0.0.1:{server.server_port}'.
                    base = f'https://127.0.0.1:{server.server_port}/api/v1'
                    # Use ssl.create_default_context(cafile=str(cert)) to obtain context.
                    context = ssl.create_default_context(cafile=str(cert))
                    # An unfinished TLS handshake must not block other clients.
                    with socket.create_connection(('127.0.0.1', server.server_port), timeout=3):
                        # Use Request(…) to obtain req.
                        req = Request(base + '/vault/connect', data=b'{"vault_key":"test"}',
                            headers={'Content-Type': 'application/json'})  # Supply headers, Content-Type.
                        # Keep self.assertRaises(HTTPError) active for this block.
                        with self.assertRaises(HTTPError) as error:
                            # Call urlopen with req.
                            urlopen(req, context=context, timeout=3)
                        # Verify error.exception.code matches 401.
                        self.assertEqual(error.exception.code, 401)
                        # Call req.add_header with 'Authorization'.
                        from quiz_backend.credentials import Credentials
                        code = Credentials(root).issue_code()
                        pair = Request(base + '/auth/pair', data=json.dumps({'code': code}).encode(),
                                       headers={'Content-Type': 'application/json'})
                        with urlopen(pair, context=context, timeout=3) as response:
                            token = json.load(response)['credential']
                        req.add_header('Authorization', 'Bearer ' + token)
                        # Keep urlopen(req, context=context, timeout=3) active for this block.
                        with urlopen(req, context=context, timeout=3) as response:
                            # Call assertTrue with json.load(response)['vault_id'].
                            self.assertTrue(json.load(response)['vault_id'])
                        # Keep self.assertRaises(URLError) active for this block.
                        with self.assertRaises(URLError) as error:
                            # Call urlopen with req.
                            urlopen(req, timeout=3)
                        # Check Is Instance for error exception reason.
                        self.assertIsInstance(error.exception.reason, ssl.SSLCertVerificationError)
                finally:  # Finish cleanup even if the operation raises an exception.
                    # Shutdown on server.
                    server.shutdown()
                    # Join worker.
                    worker.join(timeout=3)

            # Keep patch.dict(…), patch.object(ThreadingHTTPServer, 'serve_forever', verify), patch('sys.stdout', new_callable=io.StringIO) active for this block.
            with patch.dict(os.environ, {'QUIZ_API_TOKEN': 'a' * 64, 'DATA_PATH': str(root / 'data')}), \
                    patch.object(ThreadingHTTPServer, 'serve_forever', verify), \
                    patch('sys.stdout', new_callable=io.StringIO):  # Supply new_callable.
                # Call main with ['--managed', '--port', '0', '--tls-cert', str(cert), '--tls-key', str(key)].
                main([ '--port', '0', '--tls-cert', str(cert), '--tls-key', str(key)])
