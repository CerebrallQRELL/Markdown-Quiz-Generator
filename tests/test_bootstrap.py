"""Persistent pairing, revocation, expiration, and server certificate tests."""
import os
import shutil
import ssl
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from deployment.bootstrap_server import prepare_security
from quiz_backend.credentials import Credentials


class BootstrapTests(unittest.TestCase):
    def test_pairing_and_rotation(self):
        with TemporaryDirectory() as folder:
            store = Credentials(folder)
            code = store.issue_code()
            with ThreadPoolExecutor(4) as pool:
                tokens = list(filter(None, pool.map(store.pair, [code] * 4)))
            self.assertEqual(len(tokens), 1)
            token = tokens[0]
            self.assertTrue(Credentials(folder).authorized(token))
            second = store.pair(store.issue_code())
            renewed = store.disconnect(token, renew=True)
            self.assertFalse(store.authorized(token))
            self.assertTrue(store.authorized(renewed))
            self.assertTrue(store.disconnect(renewed))
            self.assertFalse(store.authorized(renewed))
            self.assertTrue(store.authorized(second))
            self.assertNotIn(token.encode(), store.path.read_bytes())

    def test_local_client_preserves_outstanding_pairing_code(self):
        with TemporaryDirectory() as folder:
            store = Credentials(folder)
            code = store.issue_code()
            local = store.issue_local_client()
            self.assertTrue(store.authorized(local))
            self.assertTrue(store.authorized(store.pair(code)))
            self.assertNotIn(local.encode(), store.path.read_bytes())

    def test_expired_or_locked_code(self):
        with TemporaryDirectory() as folder:
            store = Credentials(folder)
            with patch('quiz_backend.credentials.time.time', return_value=0):
                code = store.issue_code()
            self.assertIsNone(store.pair(code))
            code = store.issue_code()
            for _ in range(8):
                self.assertIsNone(store.pair('incorrect'))
            self.assertIsNone(store.pair(code))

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
