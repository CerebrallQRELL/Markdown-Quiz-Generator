"""Persistent server login and TLS bootstrap tests."""
import os
import shutil
import ssl
import subprocess
import unittest
import base64
import hmac
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from deployment.images.bootstrap_server import prepare_security
from quiz_backend.credentials import Credentials


class BootstrapTests(unittest.TestCase):
    def test_shared_login_overrides_existing_generated_account(self):
        with TemporaryDirectory() as folder:
            original = Credentials(folder).login()
            with patch.dict(os.environ, {'QUIZ_LOGIN_PASSWORD': 'fixture-password'}):
                self.assertEqual(Credentials(folder).login(), {'username': 'obsidian', 'password': 'fixture-password'})
            self.assertEqual(Credentials(folder).login(), original)

    def test_server_creation_and_restarts_keep_one_random_login(self):
        with TemporaryDirectory() as folder, TemporaryDirectory() as other:
            with ThreadPoolExecutor(4) as pool:
                accounts = list(pool.map(Credentials, [folder] * 4))
            store = accounts[0]
            self.assertTrue(all(a.login() == store.login() for a in accounts))
            self.assertNotEqual(store.password, Credentials(other).password)
            header = 'Basic ' + base64.b64encode(f'{store.username}:{store.password}'.encode()).decode()
            self.assertTrue(store.authorized(header))
            self.assertFalse(store.authorized(header[:-1]))
            self.assertFalse(store.authorized(''))
            Path(folder, 'ca.crt').write_text('public CA')
            authority = store.authority()
            self.assertEqual(authority['signature'], hmac.digest(store.password.encode(),
                             authority['ca'].encode(), 'sha256').hex())
            self.assertNotIn(store.password, str(authority))

    @unittest.skipUnless(shutil.which('openssl'), 'Requires OpenSSL')
    def test_certificates_persist_and_match_hostname(self):
        previous = os.umask(0o077)
        self.addCleanup(os.umask, previous)
        with TemporaryDirectory() as folder, patch.dict(os.environ, {'QUIZ_HOSTNAME': 'quiz.example.test'}):
            root = Path(folder)
            prepare_security(root)
            original = (root / 'server.crt').read_bytes()
            prepare_security(root)
            self.assertEqual(original, (root / 'server.crt').read_bytes())
            subprocess.run(['openssl', 'verify', '-CAfile', str(root / 'ca.crt'), '-verify_hostname',
                            'quiz.example.test', str(root / 'server.crt')], check=True, capture_output=True)
            ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(root / 'server.crt', root / 'server.key')
