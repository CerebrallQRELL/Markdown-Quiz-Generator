"""The reusable, server-generated plugin login lives on the private security volume."""
import argparse
import base64
from contextlib import closing
import hmac
import json
import os
from pathlib import Path
import secrets
import sqlite3


class Credentials:
    def __init__(self, directory):
        self.directory = Path(directory)
        configured = os.environ.get('QUIZ_LOGIN_PASSWORD')
        if configured is not None:
            if not configured:
                raise ValueError('QUIZ_LOGIN_PASSWORD must contain the configured desktop password.')
            self.username = os.environ.get('QUIZ_LOGIN_USERNAME', 'obsidian')
            self.password = configured
        else:
            self.username, self.password = self._stored_account()
        encoded = base64.b64encode(f'{self.username}:{self.password}'.encode())
        self._authorization = b'Basic ' + encoded

    def _stored_account(self):
        path = self.directory / 'login.sqlite3'
        with closing(sqlite3.connect(path)) as db, db:
            path.chmod(0o600)
            db.execute("CREATE TABLE IF NOT EXISTS account "
                       "(id INTEGER PRIMARY KEY CHECK(id=1), username TEXT, password TEXT)")
            db.execute("INSERT OR IGNORE INTO account VALUES (1, ?, ?)", ('quiz', secrets.token_urlsafe(32)))
            return db.execute("SELECT username, password FROM account").fetchone()

    def authorized(self, header):
        return hmac.compare_digest(header.encode('utf-8'), self._authorization)

    def authority(self):
        # Safe to publish: the random server password authenticates the public CA.
        ca = (self.directory / 'ca.crt').read_text(encoding='ascii')
        signature = hmac.digest(self.password.encode(), ca.encode('ascii'), 'sha256').hex()
        return {'ca': ca, 'signature': signature}

    def login(self):
        return {'username': self.username, 'password': self.password}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Read the plugin login on the Docker host.')
    parser.add_argument('--show-login', action='store_true', required=True)
    parser.parse_args()
    print(json.dumps(Credentials('/certs').login()))
