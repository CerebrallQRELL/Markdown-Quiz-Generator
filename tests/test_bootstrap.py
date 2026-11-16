import os
from pathlib import Path
import shutil
import ssl
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from deployment.bootstrap_server import prepare_security


class BootstrapTests(unittest.TestCase):
    def setUp(self):
        previous = os.umask(0o077)
        self.addCleanup(os.umask, previous)

    def test_rejects_weak_or_invalid_supplied_tokens(self):
        with TemporaryDirectory() as directory:
            for token in ('short', 'x' * 31, 'x ' * 32, 'é' * 64):
                with self.subTest(token_length=len(token)), patch.dict(os.environ, {'QUIZ_API_TOKEN': token}):
                    with self.assertRaises(ValueError):
                        prepare_security(directory)

    @unittest.skipUnless(shutil.which('openssl'), 'Requires OpenSSL')
    def test_generated_credentials_are_valid_and_preserved_on_rerun(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {'QUIZ_API_TOKEN': ''}):
            root = Path(directory)
            token = prepare_security(root)
            self.assertEqual(len(token), 64)
            original = {p.name: p.read_bytes() for p in root.iterdir()}
            self.assertEqual(prepare_security(root), token)
            self.assertEqual(original, {p.name: p.read_bytes() for p in root.iterdir()})
            subprocess.run(['openssl', 'verify', '-CAfile', str(root / 'ca.crt'),
                '-verify_hostname', 'localhost', str(root / 'server.crt')], check=True, capture_output=True)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(root / 'server.crt', root / 'server.key')
            with patch.dict(os.environ, {'QUIZ_API_TOKEN': 'z' * 64}):
                self.assertEqual(prepare_security(root), 'z' * 64)
            self.assertEqual((root / 'token').read_text().strip(), 'z' * 64)
