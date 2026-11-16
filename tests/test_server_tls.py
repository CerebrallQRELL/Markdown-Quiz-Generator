"""Verify HTTPS at the real HTTP boundary without Docker or Ollama."""
import io
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from quiz_backend.api import main


class ServerTLSTests(unittest.TestCase):
    def test_certificate_and_key_must_be_supplied_together(self):
        for option in ('--tls-cert', '--tls-key'):
            with self.subTest(option=option), patch('sys.stderr', new_callable=io.StringIO):
                with self.assertRaises(SystemExit) as error:
                    main([option, 'unused.pem'])
                self.assertEqual(error.exception.code, 2)

    @unittest.skipUnless(shutil.which('openssl'), 'Requires OpenSSL')
    def test_https_verifies_certificate_and_requires_token(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            cert, key = root / 'server.crt', root / 'server.key'
            subprocess.run([
                'openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes',
                '-days', '1', '-subj', '/CN=localhost',
                '-addext', 'subjectAltName=DNS:localhost,IP:127.0.0.1',
                '-keyout', str(key), '-out', str(cert),
            ], check=True, capture_output=True, timeout=30)
            serve_forever = ThreadingHTTPServer.serve_forever

            def verify(server):
                self.assertIsInstance(server.socket, ssl.SSLSocket)
                self.assertEqual(server.socket.context.minimum_version, ssl.TLSVersion.TLSv1_2)
                worker = threading.Thread(target=serve_forever, args=(server,), daemon=True)
                worker.start()
                try:
                    base = f'https://127.0.0.1:{server.server_port}'
                    context = ssl.create_default_context(cafile=str(cert))
                    # An unfinished TLS handshake must not block other clients.
                    with socket.create_connection(('127.0.0.1', server.server_port), timeout=3):
                        req = Request(base + '/vault/connect', data=b'{"vault_key":"test"}',
                            headers={'Content-Type': 'application/json'})
                        with self.assertRaises(HTTPError) as error:
                            urlopen(req, context=context, timeout=3)
                        self.assertEqual(error.exception.code, 401)
                        req.add_header('Authorization', 'Bearer ' + 'a' * 64)
                        with urlopen(req, context=context, timeout=3) as response:
                            self.assertTrue(json.load(response)['vault_id'])
                        with self.assertRaises(URLError) as error:
                            urlopen(req, timeout=3)
                        self.assertIsInstance(error.exception.reason, ssl.SSLCertVerificationError)
                finally:
                    server.shutdown()
                    worker.join(timeout=3)

            with patch.dict(os.environ, {'QUIZ_API_TOKEN': 'a' * 64, 'DATA_PATH': str(root / 'data')}), \
                    patch.object(ThreadingHTTPServer, 'serve_forever', verify), \
                    patch('sys.stdout', new_callable=io.StringIO):
                main(['--managed', '--port', '0', '--tls-cert', str(cert), '--tls-key', str(key)])
