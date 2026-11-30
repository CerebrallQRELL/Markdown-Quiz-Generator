"""Single-use pairing and hashed client credentials on the security volume."""
import hashlib
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Credentials:
    def __init__(self, directory):
        self.path = Path(directory) / 'clients.sqlite3'
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS pairing
                    (id INTEGER PRIMARY KEY CHECK(id=1), hash TEXT, expires INTEGER, attempts INTEGER);
                CREATE TABLE IF NOT EXISTS clients (hash TEXT PRIMARY KEY);
            """)
        self.path.chmod(0o600)

    def issue_code(self):
        code = secrets.token_hex(6)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO pairing VALUES (1, ?, ?, 0)",
                       (digest(code), time.time() + 600))
        return code

    def pair(self, code):
        if not isinstance(code, str) or len(code) > 64:
            return None
        with closing(sqlite3.connect(self.path)) as db, db:
            # Write first so concurrent attempts serialize before checking the code.
            attempted = db.execute("UPDATE pairing SET attempts=attempts+1 WHERE expires>? AND attempts<8",
                                   (time.time(),)).rowcount
            if attempted and db.execute("DELETE FROM pairing WHERE hash=?", (digest(code),)).rowcount:
                return self._create(db)
        return None

    def issue_local_client(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            return self._create(db)

    def _create(self, db):
        credential = secrets.token_urlsafe(32)
        db.execute("INSERT INTO clients VALUES (?)", (digest(credential),))
        return credential

    def authorized(self, credential):
        with closing(sqlite3.connect(self.path)) as db:
            return bool(db.execute("SELECT 1 FROM clients WHERE hash=?", (digest(credential),)).fetchone())

    def disconnect(self, credential, renew=False):
        with closing(sqlite3.connect(self.path)) as db, db:
            if not db.execute("DELETE FROM clients WHERE hash=?", (digest(credential),)).rowcount:
                return None
            return self._create(db) if renew else True

if __name__ == '__main__':
    import argparse

    import json

    parser = argparse.ArgumentParser(description='Manage backend client credentials.')
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--revoke-all', action='store_true')
    actions.add_argument('--desktop-client', action='store_true')
    args = parser.parse_args()
    store = Credentials('/certs')
    if args.desktop_client:
        ca = Path('/certs/ca.crt').read_text()
        print(json.dumps({'ca': ca, 'credential': store.issue_local_client()}))
        raise SystemExit(0)
    with closing(sqlite3.connect(store.path)) as db, db:
        db.execute('DELETE FROM clients')
        db.execute('DELETE FROM pairing')
    print('All credentials and pairing codes revoked.')
