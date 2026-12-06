"""Local HTTP bridge. All study logic stays in the existing Python modules.

One lock serializes database mutations. Question keys stay on the server, with
bounded, persisted sessions and idempotent answer submission within a session.
"""
# Load argparse.
import argparse
# Use deepcopy from copy.
from copy import deepcopy
# Use replace from dataclasses.
from dataclasses import replace
# Load hmac.

# Use BaseHTTPRequestHandler, ThreadingHTTPServer from http.server.
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
# Load json.
import json
# Load logging.
import logging
# Load os.
import os
# Use Path, PurePosixPath from pathlib.
from pathlib import Path, PurePosixPath
# Load ssl.
import ssl
import secrets
import sqlite3
from contextlib import closing
from uuid import UUID
# Load tempfile.
import tempfile
# Load threading.
import threading
# Load time.
import time
# Use urlsplit from urllib.parse.
from urllib.parse import urlsplit
# Use ProxyHandler, build_opener, Request from urllib.request.
from urllib.request import ProxyHandler, build_opener, Request

# Use QuizBackend from backend.
from .backend import QuizBackend
# Use QuizEngine from quiz.engine.
from .quiz.engine import QuizEngine
# Use RegenerationQueue from quiz.regeneration.
from .quiz.regeneration import RegenerationQueue
# Use eligible, filter_questions from quiz.selection.
from .quiz.selection import eligible, filter_questions
# Use load_settings, save_settings from config.
from .config import load_settings, save_settings
# Use digest from notes.parser.
from .notes.parser import digest
# Use check_sandbox_available, run_in_sandbox from services.sandbox.
from .services.sandbox import check_sandbox_available, run_in_sandbox
# Use install_libraries from services.libraries.
from .services.libraries import install_libraries
# Use ModelDownloads, DownloadBusyError, DownloadNotFoundError from services.model_downloads.
from .services.model_downloads import ModelDownloads, DownloadBusyError, DownloadNotFoundError
# Use read_json, write_json from notes.storage.
from .notes.storage import read_json, write_json

# Set VERSION to '1.4.1'.
VERSION = '1.4.1'
# Set MAX_SYNC_REVISION from 2 ** 53 - 1.
MAX_SYNC_REVISION = 2**53 - 1  # Largest integer the JavaScript client round-trips exactly.
# Use logging.getLogger(__name__) to obtain log.
log = logging.getLogger(__name__)


# Define APIError.
class APIError(Exception):
    # Initialize the state used by this instance.
    def __init__(self, message, status=400):
        # Call super().__init__ with message.
        super().__init__(message)
        # Set status from status.
        self.status = status


# String.
def string(data, key, default=None, limit=10000):
    # Use data.get(key, default) to obtain value.
    value = data.get(key, default)
    # Take this branch when not isinstance(value, str) or len(value) > limit.
    if not isinstance(value, str) or len(value) > limit:
        # Report APIError.
        raise APIError(f'Invalid {key}.')
    # Return value.
    return value


def write_uploaded_note(path: Path, content: bytes) -> None:
    """Replace a managed note atomically, preserving its UTF-8 bytes and line endings."""
    # Call path.parent.mkdir().
    path.parent.mkdir(parents=True, exist_ok=True)
    # Use tempfile.mkstemp(prefix='.note-', suffix='.tmp', dir=path.parent) to obtain (descriptor, temporary).
    descriptor, temporary = tempfile.mkstemp(prefix='.note-', suffix='.tmp', dir=path.parent)
    # Ensure cleanup runs on every exit.
    try:
        # Keep os.fdopen(descriptor, 'wb') active for this block.
        with os.fdopen(descriptor, 'wb') as file:
            # Write content to file.
            file.write(content)
            # Flush file.
            file.flush()
            # Call os.fsync with file.fileno().
            os.fsync(file.fileno())
        # Call os.replace with temporary.
        os.replace(temporary, path)
    finally:  # Finish cleanup even if the operation raises an exception.
        # Call Path(temporary).unlink().
        Path(temporary).unlink(missing_ok=True)


# Define Quiz API.
class QuizAPI:
    # Initialize the state used by this instance.
    def __init__(self, backend, downloads=None, regeneration=None):
        # Set backend from backend.
        self.backend = backend
        hosts = os.getenv('QUIZ_CLOUD_HOSTS', 'api.openai.com').split(',')
        self.backend.settings = replace(backend.settings, managed_execution=True,
                                        cloud_hosts=tuple(host.strip().lower() for host in hosts if host.strip()))
        # Prepare vaults for this operation.
        self.vaults = {}
        self.connections = {}
        self.lease_id = None
        self.active_lease = None
        # Use threading.RLock() to obtain lock.
        self.lock = threading.RLock()
        # Use QuizEngine(backend) to obtain engine.
        self.engine = QuizEngine(backend)
        # Prepare _indexed_uploads for this operation.
        self._indexed_uploads: dict[str, str] = {}
        # Set health_cache to None.
        self.health_cache = None
        # Set health_at to 0.
        self.health_at = 0
        # Choose model_downloads based on downloads is not None.
        self.model_downloads = downloads if downloads is not None else ModelDownloads()
        # Choose regeneration based on regeneration is not None.
        self.regeneration = regeneration if regeneration is not None else RegenerationQueue()
        # Set _regeneration_model from backend.settings.ollama_model.
        self._regeneration_model = backend.settings.ollama_model

    # Regeneration settings.
    def regeneration_settings(self):
        # Session generation can carry a user-provided model, endpoint, and API key.
        # A background job receives a fresh Settings instance with the vault's saved Ollama model.
        return replace(self.backend.settings, ollama_model=self._regeneration_model)

    # Connect vault.
    def connect_vault(self, data):
        key = string(data, 'vault_key', limit=200)
        if not key.strip():
            raise APIError('A stable vault key is required.')
        identity = digest(key)
        return self._open_vault(identity)

    def activate_client(self, data):
        client_key = string(data, 'client_key', limit=36)
        try:
            client = UUID(client_key)
        except ValueError:
            raise APIError('Invalid plugin installation ID.') from None
        if client.version != 4 or str(client) != client_key:
            raise APIError('Invalid plugin installation ID.')
        device = digest(client_key)
        legacy = digest(string(data, 'vault_key', limit=200))
        folder = Path(self.backend.settings.data_path)
        with self.lock:
            # The first installation upgrading an existing workspace retains its progress.
            # A copied plugin configuration on another device gets its own workspace.
            with closing(sqlite3.connect(folder / 'workspaces.sqlite3')) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS workspaces (device TEXT PRIMARY KEY, vault TEXT UNIQUE)")
                row = db.execute("SELECT vault FROM workspaces WHERE device=?", (device,)).fetchone()
                if row:
                    identity = row[0]
                else:
                    identity = digest('installation:' + client_key)
                    if (folder / 'vaults' / legacy).is_dir() and not db.execute(
                            "SELECT 1 FROM workspaces WHERE vault=?", (legacy,)).fetchone():
                        identity = legacy
                    db.execute("INSERT INTO workspaces VALUES (?, ?)", (device, identity))
            connection = self._open_vault(identity)
            target = self.vaults[identity]
            if target.lease_id is None:
                target.lease_id = secrets.token_urlsafe(32)
                self.connections[target.lease_id] = target
            self.active_lease = target.lease_id
            return {**connection, 'vault_id': target.lease_id}

    def request_target(self, lease, reconnect=False, passive=False):
        with self.lock:
            if not lease:
                raise APIError('Connect a vault first.', 403)
            target = self.connections.get(lease)
            if target is None or (lease != self.active_lease and not (reconnect or passive)):
                raise APIError('Vault connection expired. Reconnect the plugin.', 409)
            # Another client may have connected between a retry's handshake and its
            # request. Select this verified lease and capture its target atomically.
            if not passive:
                self.active_lease = lease
            return target

    def _open_vault(self, identity):
        root = Path(self.backend.settings.data_path) / 'notes' / identity
        root.mkdir(parents=True, exist_ok=True)
        # Keep lock active for this block.
        with self.lock:
            # Take this branch when identity not in self.vaults.
            if identity not in self.vaults:
                # Set data_path from Path(self.backend.settings.data_path) / 'vaults' / identity.
                data_path = Path(self.backend.settings.data_path) / 'vaults' / identity
                # Read stored JSON into saved.
                saved = read_json(data_path / 'settings.json', dict)
                # Use replace(â€¦) to obtain settings.
                settings = replace(self.backend.settings, vault_path=str(root), data_path=str(data_path),
                    ollama_model=saved.get('ollama_model', self._regeneration_model),  # Supply ollama_model.
                    sandbox_image=saved.get('sandbox_image', self.backend.settings.sandbox_image),  # Supply sandbox_image.
                    python_libraries=saved.get('python_libraries', self.backend.settings.python_libraries))  # Supply python_libraries.
                # Use QuizAPI(â€¦) to obtain self.vaults[identity].
                self.vaults[identity] = QuizAPI(QuizBackend(settings),
                    downloads=self.model_downloads, regeneration=self.regeneration)  # Supply downloads, regeneration.
        # Return dict(vault_id=identity, vault_path=str(root)).
        return dict(vault_id=identity, vault_path=str(root))

    # Sessions.
    @property
    def sessions(self):
        # Return self.engine.sessions.
        return self.engine.sessions

    # Eligible.
    def eligible(self):
        # Return eligible(self.backend).
        return eligible(self.backend)

    # Path.
    def path(self, value):
        # Enforce the following requirement: Use a vault-relative Markdown path.
        if not isinstance(value, str) or not value or '\\' in value or ':' in value:
            # Report APIError.
            raise APIError('Use a vault-relative Markdown path.')
        # Use PurePosixPath(value) to obtain relative.
        relative = PurePosixPath(value)
        # Use Path(self.backend.settings.vault_path).resolve() to obtain root.
        root = Path(self.backend.settings.vault_path).resolve()
        # Enforce the following requirement: Hidden folders cannot be uploaded.
        if any(part.startswith('.') for part in relative.parts):
            # Report APIError.
            raise APIError('Hidden folders cannot be uploaded.')
        # Enforce the following requirement: Use a vault-relative Markdown path.
        if relative.is_absolute() or '..' in relative.parts or relative.suffix.lower() != '.md':
            # Report APIError.
            raise APIError('Use a vault-relative Markdown path.')
        # Enforce the following requirement: Source path is outside the configured vault.
        if not (root / value).resolve().is_relative_to(root):
            # Report APIError.
            raise APIError('Source path is outside the configured vault.')
        # Return relative.as_posix().
        return relative.as_posix()

    # Installed models.
    def installed_models(self, timeout):
        # Set url from self.backend.settings.ollama_url.rstrip('/') + '/api/tags'.
        url = self.backend.settings.ollama_url.rstrip('/') + '/api/tags'
        # Keep build_opener(ProxyHandler({})).open(url, timeout=timeout) active for this block.
        with build_opener(ProxyHandler({})).open(url, timeout=timeout) as response:
            # Use json.loads(response.read(1000000)).get('models', []) to obtain models.
            models = json.loads(response.read(1_000_000)).get('models', [])
        # Return [row['name'] for row in models if isinstance(row.get('name'), str)].
        return [row['name'] for row in models if isinstance(row.get('name'), str)]

    # Health.
    def health(self):
        if self.health_cache and time.monotonic() - self.health_at < (30 if self.health_cache['ollama'] else 5):
            # Return health_cache.
            return self.health_cache
        # Set settings from self.backend.settings.
        settings = self.backend.settings
        model = self._regeneration_model
        ollama_status = 'offline'
        sandbox = False
        # Handle OSError, Value Error, Attribute Error during this operation.
        try:
            installed = self.installed_models(timeout=3)
            ollama_status = 'ready' if model in installed or model + ':latest' in installed else 'model_missing'
        except (OSError, ValueError, AttributeError):  # Handle (OSError, ValueError, AttributeError) from the preceding operation.
            # Leave the current state unchanged.
            pass
        # Handle Runtime Error during this operation.
        try:
            # Call check_sandbox_available with settings.
            check_sandbox_available(settings)
            # Set sandbox to True.
            sandbox = True
        except RuntimeError:  # Handle RuntimeError from the preceding operation.
            # Leave the current state unchanged.
            pass
        # Build the mapping for health_cache.
        self.health_cache = dict(status='ok', version=VERSION, api_version=1, capabilities=['shared-sessions-v2', 'managed-vault-sync', 'note-sync-revisions-v1', 'note-regeneration-v1', 'stdin-v1', 'skip-no-output', 'quiz-model-selection', 'session-models', 'python-libraries'], service='markdown-quiz-generator',
                                 ollama=ollama_status == 'ready', ollama_status=ollama_status, ollama_model=model, sandbox=sandbox)
        # Use time.monotonic() to obtain health_at.
        self.health_at = time.monotonic()
        # Return health_cache.
        return self.health_cache

    # Stats.
    def stats(self):
        # Return self.engine.statistics(self.eligible()).
        return self.engine.statistics(self.eligible())

    # Matching.
    def matching(self, filters):
        # Handle Value Error during this operation.
        try:
            # Return filter_questions(self.backend, filters).
            return filter_questions(self.backend, filters)
        except ValueError as exc:  # Handle ValueError from the preceding operation.
            # Report APIError.
            raise APIError(str(exc)) from exc

    def quiz(self, path, data):
        """Old endpoints are adapters into the same session engine."""
        # Make an independent copy for payload.
        payload = deepcopy(data)
        # Use string(payload, 'api_key', '', limit=4096) to obtain api_key.
        api_key = string(payload, 'api_key', '', limit=4096)
        # Use string(payload, 'api_key_url', '', limit=2000) to obtain key_url.
        key_url = string(payload, 'api_key_url', '', limit=2000)
        # Remove 'api_key' from payload.
        payload.pop('api_key', None)
        # Remove 'api_key_url' from payload.
        payload.pop('api_key_url', None)
        # Enforce the following requirement: Choose Ollama or API.
        if payload.get('provider', 'ollama') not in ('ollama', 'api'):
            # Report APIError.
            raise APIError('Choose Ollama or API.')
        # Take this branch when payload.get('provider') == 'api'.
        if payload.get('provider') == 'api':
            # Use validate_endpoint from services.cloud.
            from .services.cloud import validate_endpoint
            # Handle Value Error during this operation.
            try:
                # Call validate_endpoint with string(payload, 'api_url', limit=2000).
                validate_endpoint(string(payload, 'api_url', limit=2000),
                                  allowed_hosts=self.backend.settings.cloud_hosts)  # Supply allowed_hosts.
            except ValueError as exc:  # Handle ValueError from the preceding operation.
                # Report APIError.
                raise APIError(str(exc)) from exc
            # Enforce the following requirement: Enter an API model name.
            if not string(payload, 'api_model', limit=200).strip():
                # Report APIError.
                raise APIError('Enter an API model name.')
        if path.count('/') != 2:
            raise APIError('Unknown quiz endpoint.', 404)
        action = path.rsplit('/', 1)[-1]
        # Take this branch when payload.get('source_file').
        if payload.get('source_file'):
            # Use self.path(payload['source_file']) to obtain payload['source_file'].
            payload['source_file'] = self.path(payload['source_file'])
        # Take this branch when action in ('start', 'get').
        if action in ('start', 'get'):
            # Rescan on backend.
            self.backend.rescan(regenerate_changed=False)
        # Take this branch when action in ('start', 'regenerate') and 'model' in payload.
        if action in ('start', 'regenerate') and 'model' in payload:
            # Use string(payload, 'model', limit=200).strip() to obtain model.
            model = string(payload, 'model', limit=200).strip()
            # Enforce the following requirement: Choose an Ollama model.
            if not model:
                # Report APIError.
                raise APIError('Choose an Ollama model.')
            # Set self.backend.settings.ollama_model from model.
            self.backend.settings.ollama_model = model
            # Call save_settings with self.backend.settings.
            save_settings(self.backend.settings)
            # Set health_cache to None.
            self.health_cache = None
        # Handle Value Error during this operation.
        try:
            # Set self.backend.settings.api_key from api_key.
            self.backend.settings.api_key = api_key
            # Set self.backend.settings.api_key_url from key_url.
            self.backend.settings.api_key_url = key_url
            # Use self.engine.operate(action, payload) to obtain response.
            response = self.engine.operate(action, payload)
        except ValueError as exc:  # Handle ValueError from the preceding operation.
            # Report APIError.
            raise APIError(str(exc), 409 if 'changed' in str(exc) else 400) from exc
        finally:  # Finish cleanup even if the operation raises an exception.
            # Set self.backend.settings.api_key to ''.
            self.backend.settings.api_key = ''
            # Set self.backend.settings.api_key_url to ''.
            self.backend.settings.api_key_url = ''
        # Return response.
        return response

    # Reset service.
    def reset_service(self, data):
        # Use string(data, 'target', limit=20) to obtain target.
        target = string(data, 'target', limit=20)
        # Take this branch when target == 'server'.
        if target == 'server':
            # Use QuizBackend(self.backend.settings) to obtain backend.
            self.backend = QuizBackend(self.backend.settings)
            # Use QuizEngine(self.backend) to obtain engine.
            self.engine = QuizEngine(self.backend)
            # Set message to the supplied text.
            message = 'Server vault state reloaded. Study progress preserved.'
        # Take this branch when target == 'sandbox'.
        elif target == 'sandbox':
            # Use install_libraries(â€¦) to obtain (image, _).
            image, _ = install_libraries(self.backend.settings.python_libraries,
                                         managed=self.backend.settings.managed_execution)  # Supply managed.
            # Use replace(self.backend.settings, sandbox_image=image) to obtain settings.
            settings = replace(self.backend.settings, sandbox_image=image)
            # Call check_sandbox_available with settings.
            check_sandbox_available(settings)
            # Use run_in_sandbox('print("sandbox-ready")', settings) to obtain result.
            result = run_in_sandbox('print("sandbox-ready")', settings)
            # Enforce the following requirement: Sandbox test failed. Check Docker and retry.
            if not result.successful or result.stdout.strip() != 'sandbox-ready':
                # Report APIError.
                raise APIError('Sandbox test failed. Check Docker and retry.', 503)
            # Set self.backend.settings.sandbox_image from image.
            self.backend.settings.sandbox_image = image
            # Call save_settings with self.backend.settings.
            save_settings(self.backend.settings)
            # Set message to the supplied text.
            message = 'Sandbox reset and fresh execution verified.'
        # Take this branch when target == 'ollama'.
        elif target == 'ollama':
            # Use string(data, 'model', self.backend.settings.ollama_model, limit=200) to obtain model.
            model = string(data, 'model', self.backend.settings.ollama_model, limit=200)
            # Use Request(â€¦) to obtain request.
            request = Request(self.backend.settings.ollama_url.rstrip('/') + '/api/generate',
                data=json.dumps(dict(model=model, keep_alive=0, stream=False)).encode(),  # Supply data, model, keep_alive, stream.
                headers={'Content-Type': 'application/json'})  # Supply headers, Content-Type.
            # Keep build_opener(ProxyHandler({})).open(request, timeout=30) active for this block.
            with build_opener(ProxyHandler({})).open(request, timeout=30) as response:
                # Call response.read with 100000.
                response.read(100000)
            # Set message to the supplied text.
            message = 'Ollama model unloaded. It will reload on the next generation.'
        else:  # Use the alternative path when the preceding condition does not apply.
            # Report APIError.
            raise APIError('Unknown reset target.')
        # Set health_cache to None.
        self.health_cache = None
        # Return dict(ok=True, message=message).
        return dict(ok=True, message=message)

    # Sync revision file.
    @property
    def _sync_revision_file(self) -> Path:
        # Return Path(self.backend.settings.data_path) / 'sync-revision.json'.
        return Path(self.backend.settings.data_path) / 'sync-revision.json'

    # Sync revision.
    def _sync_revision(self, data):
        # Use read_json(self._sync_revision_file, dict).get('revision', 0) to obtain revision.
        revision = read_json(self._sync_revision_file, dict).get('revision', 0)
        # Enforce the following requirement: Managed vault sync revision is unavailable.
        if type(revision) is not int or not 0 <= revision < MAX_SYNC_REVISION:
            # Report APIError.
            raise APIError('Managed vault sync revision is unavailable.', 503)
        # Take this branch when 'expected_revision' in data.
        if 'expected_revision' in data:
            # Set expected from data['expected_revision'].
            expected = data['expected_revision']
            # Enforce the following requirement: Invalid expected_revision.
            if type(expected) is not int or not 0 <= expected < MAX_SYNC_REVISION:
                # Report APIError.
                raise APIError('Invalid expected_revision.')
            # Enforce the following requirement: Managed vault changed during sync. Retry with a current revision.
            if expected != revision:
                # Report APIError.
                raise APIError('Managed vault changed during sync. Retry with a current revision.', 409)
        # Return revision.
        return revision

    # Advance sync revision.
    def _advance_sync_revision(self, revision):
        # Invalidate stale requests before touching note files. A failed mutation may
        # leave the revision ahead of the index, so its retry must rescan the source.
        revision += 1
        # Call write_json with _sync_revision_file.
        write_json(self._sync_revision_file, {'revision': revision})
        # Return revision.
        return revision

    def sync_manifest(self, data):
        """Reconcile a managed snapshot at the revision observed by its uploader."""
        # Use data.get('files') to obtain files.
        files = data.get('files')
        # Enforce the following requirement: Invalid Markdown manifest.
        if not isinstance(files, list) or len(files) > 20000:
            # Report APIError.
            raise APIError('Invalid Markdown manifest.')
        # Collect keep from files.
        keep = {self.path(value) for value in files}
        # Use self._sync_revision(data) to obtain revision.
        revision = self._sync_revision(data)
        # Resolve the path for root.
        root = Path(self.backend.settings.vault_path)
        # Prepare removed for this operation.
        removed = []
        # Read each note from root.rglob('*').
        for note in root.rglob('*'):
            # Use note.relative_to(root) to obtain relative.
            relative = note.relative_to(root)
            # Take this branch when the values of keep, note, any, relative.
            if (note.is_file() and note.suffix.lower() == '.md'
                    and not any(part.startswith('.') for part in relative.parts)
                    and relative.as_posix() not in keep):
                # Append relative.as_posix() to removed.
                removed.append(relative.as_posix())
        # Collect indexed_missing from (self.backend.terms, self.backend.codes).
        indexed_missing = {
            row['source_file'] for rows in (self.backend.terms, self.backend.codes) for row in rows  # Complete the inputs for indexed_missing.
            if row.get('active', True) and not (root / row['source_file']).is_file()  # Complete the inputs for indexed_missing.
        }
        # Take this branch when removed or indexed_missing.
        if removed or indexed_missing:
            # Use self._advance_sync_revision(revision) to obtain revision.
            revision = self._advance_sync_revision(revision)
        # Read each source from removed.
        for source in removed:
            # Remove source from indexed uploads.
            self._indexed_uploads.pop(source, None)
            # Unlink the combined value.
            (root / source).unlink(missing_ok=True)
        # Take this branch when 'expected_revision' not in data.
        if 'expected_revision' not in data:
            # Rescan on backend.
            self.backend.rescan(regenerate_changed=False)
        # Take this branch when removed or indexed_missing.
        elif removed or indexed_missing:
            # Call self.backend.rescan with sorted(indexed_missing.union(removed)).
            self.backend.rescan(sorted(indexed_missing.union(removed)), regenerate_changed=False)
        # Return dict(ok=True, sync_revision=revision).
        return dict(ok=True, sync_revision=revision)

    def sync_file(self, data):
        """Apply one file event and retain persisted progress across renames."""
        # Use self.path(data.get('source_file')) to obtain source.
        source = self.path(data.get('source_file'))
        # Choose old based on data.get('old_path').
        old = self.path(data['old_path']) if data.get('old_path') else None
        # Enforce the following requirement: Rename source and destination must differ.
        if old == source:
            # Report APIError.
            raise APIError('Rename source and destination must differ.')
        # Use Path(self.backend.settings.vault_path).resolve() to obtain root.
        root = Path(self.backend.settings.vault_path).resolve()
        if 'content' not in data:
            raise APIError('Include note content or null for deletion.')
        return self._sync_uploaded_file(data, root, source, old)

    def _sync_uploaded_file(self, data, root, source, old):
        # Use self._sync_revision(data) to obtain revision.
        revision = self._sync_revision(data)
        # Use data.get('content') to obtain content.
        content = data.get('content')
        # Set destination from root / source.
        destination = root / source
        # Set encoded to None.
        encoded = None
        # Set fingerprint to None.
        fingerprint = None
        # Set unchanged to False.
        unchanged = False
        # Take this branch when content is not None.
        if content is not None:
            # Enforce the following requirement: Note exceeds the 800 KB upload limit.
            if not isinstance(content, str) or len(content) > 800000:
                # Report APIError.
                raise APIError('Note exceeds the 800 KB upload limit.')
            # Handle Unicode Error during this operation.
            try:
                # Use content.encode('utf-8') to obtain encoded.
                encoded = content.encode('utf-8')
            except UnicodeError as exc:  # Handle UnicodeError from the preceding operation.
                # Report APIError.
                raise APIError('Note content must be valid UTF-8 text.') from exc
            # Enforce the following requirement: Note exceeds the 800 KB upload limit.
            if len(encoded) > 800000:
                # Report APIError.
                raise APIError('Note exceeds the 800 KB upload limit.')
            # Use digest(content) to obtain fingerprint.
            fingerprint = digest(content)
            # Take this branch when destination.is_file().
            if destination.is_file():
                # Keep destination.open('rb') active for this block.
                with destination.open('rb') as file:
                    # Set unchanged from file.read(len(encoded) + 1) == encoded.
                    unchanged = file.read(len(encoded) + 1) == encoded
            # Take this branch when the values of unchanged, old, fingerprint, source.
            if unchanged and old is None and self._indexed_uploads.get(source) == fingerprint:
                # Return dict(ok=True, sync_revision=revision).
                return dict(ok=True, sync_revision=revision)

        # Use self._advance_sync_revision(revision) to obtain revision.
        revision = self._advance_sync_revision(revision)
        # Remove source from indexed uploads.
        self._indexed_uploads.pop(source, None)
        # Take this branch when encoded is None.
        if encoded is None:
            # Unlink destination.
            destination.unlink(missing_ok=True)
        # Take this branch when not unchanged.
        elif not unchanged:
            # Call write_uploaded_note with destination.
            write_uploaded_note(destination, encoded)
        # Take this branch when old.
        if old:
            # Remove old from indexed uploads.
            self._indexed_uploads.pop(old, None)
            # Unlink the combined value.
            (root / old).unlink(missing_ok=True)
        # Take this branch when old and encoded is not None.
        if old and encoded is not None:
            # Use self.backend.rename_source(old, source) to obtain errors.
            errors = self.backend.rename_source(old, source)
        else:  # Use the alternative path when the preceding condition does not apply.
            # Use self.backend.rescan(â€¦) to obtain errors.
            errors = self.backend.rescan([old, source] if old else [source], regenerate_changed=False)
        # Take this branch when fingerprint is not None and (not errors).
        if fingerprint is not None and not errors:
            # Set self._indexed_uploads[source] from fingerprint.
            self._indexed_uploads[source] = fingerprint
        # Return dict(ok=True, sync_revision=revision).
        return dict(ok=True, sync_revision=revision)

    def _note_revisions(self, paths: set[str]) -> dict[tuple, str]:
        """Compare study content across a file event, including a note rename."""
        # Collect revisions from eligible(self.backend).
        revisions = {
            ('term', row['term_hash'], row['definition_hash']): row['source_id']  # Complete the inputs for revisions.
            for row in eligible(self.backend) if row['source_file'] in paths  # Complete the inputs for revisions.
        }
        # Call revisions.update with the values of row, eligible, paths, self.
        revisions.update({
            ('code', row['code_hash'], row.get('occurrence', 1)): row['source_id']  # Complete the inputs for revisions.update.
            for row in eligible(self.backend, 'coding') if row['source_file'] in paths  # Complete the inputs for revisions.update.
        })
        # Return revisions.
        return revisions

    # Dispatch.
    def dispatch(self, method, path, data):
        # Health checks do not read or mutate quiz collections.
        if method == 'GET' and path == '/health':
            # Return self.health().
            return self.health()
        # Take this branch when method == 'GET' and path == '/sync/status'.
        if method == 'GET' and path == '/sync/status':
            # Return self.regeneration.status(self).
            return self.regeneration.status(self)
        # Take this branch when method == 'POST' and path == '/sync/retry'.
        if method == 'POST' and path == '/sync/retry':
            # Return dict(queued=self.regeneration.submit(self, retry_failed=True)).
            return dict(queued=self.regeneration.submit(self, retry_failed=True))
        # Model pulls use their own short progress lock, never the quiz lock.
        if method == 'POST' and path == '/models/pull':
            # Handle Value Error, Download Busy Error during this operation.
            try:
                # Use self.model_downloads.start(â€¦) to obtain result.
                result = self.model_downloads.start(self.backend.settings.ollama_url, string(data, 'model', limit=200))
            except ValueError as exc:  # Handle ValueError from the preceding operation.
                # Report APIError.
                raise APIError(str(exc)) from exc
            except DownloadBusyError as exc:  # Handle DownloadBusyError from the preceding operation.
                # Report APIError.
                raise APIError(str(exc), 409) from exc
            # Set health_cache to None.
            self.health_cache = None
            # Return result.
            return result
        # Take this branch when method == 'GET' and path.startswith('/models/pull/').
        if method == 'GET' and path.startswith('/models/pull/'):
            # Handle Download Not Found Error during this operation.
            try:
                # Use self.model_downloads.get(â€¦) to obtain result.
                result = self.model_downloads.get(self.backend.settings.ollama_url, path.removeprefix('/models/pull/'))
            except DownloadNotFoundError as exc:  # Handle DownloadNotFoundError from the preceding operation.
                # Report APIError.
                raise APIError(str(exc), 404) from exc
            # Take this branch when result['status'] == 'complete'.
            if result['status'] == 'complete':
                # Set health_cache to None.
                self.health_cache = None
            # Return result.
            return result
        # Keep lock active for this block.
        with self.lock:
            # Recover attempt on engine.
            self.engine.recover_attempt()
            # Take this branch when method == 'GET' and path == '/tags'.
            if method == 'GET' and path == '/tags':
                # Return dict(tags=self.engine.catalog({})['tags']).
                return dict(tags=self.engine.catalog({})['tags'])
            # Take this branch when method == 'GET' and path == '/sync/revision'.
            if method == 'GET' and path == '/sync/revision':
                # Return dict(sync_revision=self._sync_revision(data)).
                return dict(sync_revision=self._sync_revision(data))
            # Take this branch when method == 'GET' and path == '/stats'.
            if method == 'GET' and path == '/stats':
                # Return self.stats().
                return self.stats()
            # Take this branch when method == 'GET' and path == '/models'.
            if method == 'GET' and path == '/models':
                # Return dict(models=self.installed_models(timeout=5)).
                return dict(models=self.installed_models(timeout=5))
            # Take this branch when method == 'POST' and path == '/model'.
            if method == 'POST' and path == '/model':
                # Use string(data, 'model', limit=200) to obtain _regeneration_model.
                self._regeneration_model = string(data, 'model', limit=200)
                # Set self.backend.settings.ollama_model from _regeneration_model.
                self.backend.settings.ollama_model = self._regeneration_model
                # Call save_settings with self.backend.settings.
                save_settings(self.backend.settings)
                # Set health_cache to None.
                self.health_cache = None
                # Return dict(ok=True).
                return dict(ok=True)
            # Take this branch when method == 'GET' and path == '/libraries'.
            if method == 'GET' and path == '/libraries':
                # Return dict(packages=self.backend.settings.python_libraries).
                return dict(packages=self.backend.settings.python_libraries)
            # Take this branch when method == 'POST' and path == '/libraries'.
            if method == 'POST' and path == '/libraries':
                # Handle Value Error, Runtime Error during this operation.
                try:
                    # Use install_libraries(â€¦) to obtain (image, packages).
                    image, packages = install_libraries(string(data, 'packages', limit=2000),
                                                        managed=self.backend.settings.managed_execution)  # Supply managed.
                except ValueError as exc:  # Handle ValueError from the preceding operation.
                    # Report APIError.
                    raise APIError(str(exc)) from exc
                except RuntimeError as exc:  # Handle RuntimeError from the preceding operation.
                    # Report APIError.
                    raise APIError(str(exc), 503) from exc
                # Set self.backend.settings.sandbox_image from image.
                self.backend.settings.sandbox_image = image
                # Set self.backend.settings.python_libraries from packages.
                self.backend.settings.python_libraries = packages
                # Call save_settings with self.backend.settings.
                save_settings(self.backend.settings)
                # Set health_cache to None.
                self.health_cache = None
                # Return dict(packages=packages).
                return dict(packages=packages)
            # Enforce the following requirement: Endpoint not found.
            if method != 'POST':
                # Report APIError.
                raise APIError('Endpoint not found.', 404)
            # Take this branch when path == '/admin/reset'.
            if path == '/admin/reset':
                # Return self.reset_service(data).
                return self.reset_service(data)
            # Take this branch when path == '/sync/manifest'.
            if path == '/sync/manifest':
                # Use self.sync_manifest(data) to obtain result.
                result = self.sync_manifest(data)
                # Take this branch when data.get('regenerate') is True.
                if data.get('regenerate') is True:
                    # Call self.regeneration.submit with self.
                    self.regeneration.submit(self, retry_failed=True)
                # Return result.
                return result
            # Take this branch when path == '/sync'.
            if path == '/sync':
                # Use self.backend.rescan(regenerate_changed=False) to obtain errors.
                errors = self.backend.rescan(regenerate_changed=False)
                # Take this branch when data.get('regenerate') is True.
                if data.get('regenerate') is True:
                    # Call self.regeneration.submit with self.
                    self.regeneration.submit(self, retry_failed=True)
                # Return dict(ok=True, skipped=len(errors), stats=self.stats()).
                return dict(ok=True, skipped=len(errors), stats=self.stats())
            # Take this branch when path == '/sync/file'.
            if path == '/sync/file':
                # Take this branch when data.get('regenerate') is not True.
                if data.get('regenerate') is not True:
                    # Return self.sync_file(data).
                    return self.sync_file(data)
                # Use self.path(data.get('source_file')) to obtain source.
                source = self.path(data.get('source_file'))
                # Prepare paths for this operation.
                paths = {source}
                # Take this branch when data.get('old_path').
                if data.get('old_path'):
                    # Call paths.add with self.path(data['old_path']).
                    paths.add(self.path(data['old_path']))
                # Use self._note_revisions(paths) to obtain before.
                before = self._note_revisions(paths)
                # Use self.sync_file(data) to obtain result.
                result = self.sync_file(data)
                # Use self._note_revisions({source}) to obtain after.
                after = self._note_revisions({source})
                # Use frozenset((after[key] for key in after.keys() - before.keys())) to obtain changed.
                changed = frozenset(after[key] for key in after.keys() - before.keys())
                # Take this branch when changed.
                if changed:
                    # Call self.regeneration.submit with self.
                    self.regeneration.submit(self, source_ids=changed)
                # Tell open clients exactly which displayed snapshots need replacing.
                result['stale_questions'] = self.engine.synced_questions(paths, source, changed)
                # Return result.
                return result
            # Take this branch when path.startswith('/quiz/').
            if path.startswith('/quiz/'):
                # Return self.quiz(path, data).
                return self.quiz(path, data)
            # Report APIError.
            raise APIError('Endpoint not found.', 404)


# Make handler.
def make_handler(api, credentials):
    # Define Handler.
    class Handler(BaseHTTPRequestHandler):
        # Setup.
        def setup(self):
            # Call super().setup().
            super().setup()
            # Call self.connection.settimeout with 15.
            self.connection.settimeout(15)

        # Handle.
        def handle(self):
            # Handle ssl SSLError during this operation.
            try:
                # Call super().handle().
                super().handle()
            except ssl.SSLError as exc:  # Handle ssl.SSLError from the preceding operation.
                # Call log.info with 'TLS connection rejected: %s'.
                log.info('TLS connection rejected: %s', exc)

        # Do GET.
        def do_GET(self):
            # Call respond with 'GET'.
            self.respond('GET')

        # Do POST.
        def do_POST(self):
            # Call respond with 'POST'.
            self.respond('POST')

        # Respond.
        def respond(self, method):
            # Set status to 200.
            status = 200
            # Handle APIError, Value Error, Runtime Error, OSError, Exception during this operation.
            try:
                # Use self.headers.get('Authorization', '') to obtain authorization.
                route = urlsplit(self.path).path
                if not route.startswith('/api/v1/'):
                    raise APIError('Use /api/v1.', 404)
                route = route[len('/api/v1'):]
                public = method == 'GET' and route in ('/ready', '/auth/authority')
                if not public and not credentials.authorized(self.headers.get('Authorization', '')):
                    raise APIError('Incorrect server username or password.', 401)
                if self.headers.get('Origin') not in (None, 'app://obsidian.md'):
                    # Report APIError.
                    raise APIError('Browser origin is not allowed.', 403)
                data = {}
                # Take this branch when method == 'POST'.
                if method == 'POST':
                    # Enforce the following requirement: Expected application/json.
                    if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                        # Report APIError.
                        raise APIError('Expected application/json.', 415)
                    # Handle Value Error during this operation.
                    try:
                        # Convert the value to an integer for length.
                        length = int(self.headers.get('Content-Length', '0'))
                    except ValueError:  # Handle ValueError from the preceding operation.
                        # Report APIError.
                        raise APIError('Invalid request length.')
                    # Enforce the following requirement: Request is empty or too large.
                    if not 0 < length <= 1_000_000:
                        # Report APIError.
                        raise APIError('Request is empty or too large.', 413)
                    # Handle Value Error, Unicode Error during this operation.
                    try:
                        # Decode the JSON into data.
                        data = json.loads(self.rfile.read(length))
                    except (ValueError, UnicodeError):  # Handle (ValueError, UnicodeError) from the preceding operation.
                        # Report APIError.
                        raise APIError('Invalid JSON.')
                    # Enforce the following requirement: Expected a JSON object.
                    if not isinstance(data, dict):
                        # Report APIError.
                        raise APIError('Expected a JSON object.')
                if method == 'GET' and route == '/ready':
                    result = dict(ready=True, api_version=1)
                elif method == 'GET' and route == '/auth/authority':
                    result = credentials.authority()
                elif method == 'POST' and route == '/vault/connect':
                    result = api.activate_client(data)
                elif method == 'GET' and route == '/health' and not self.headers.get('X-Quiz-Vault'):
                    # Passive status probes must never activate a different client.
                    result = api.dispatch(method, route, data)
                else:
                    status_probe = method == 'GET' and (route in ('/health', '/sync/status')
                                                         or route.startswith('/models/pull/'))
                    target = api.request_target(self.headers.get('X-Quiz-Vault'), passive=status_probe,
                                                reconnect=self.headers.get('X-Quiz-Reconnect') == '1')
                    result = target.dispatch(method, route, data)
            except APIError as exc:  # Handle APIError from the preceding operation.
                # Prepare (status, result) for this operation.
                status, result = exc.status, dict(error=str(exc))
            except (ValueError, RuntimeError, OSError) as exc:  # Handle (ValueError, RuntimeError, OSError) from the preceding operation.
                # Call log.exception with 'Backend operation failed'.
                log.exception('Backend operation failed')
                # Convert the value to text for text.
                text = str(exc)
                # Take this branch when 'Docker' in text or 'sandbox' in text.lower() or 'runner' in text.lower().
                if 'Docker' in text or 'sandbox' in text.lower() or 'runner' in text.lower():
                    message = 'Sandbox unavailable. Check the execution runner service.'
                elif 'Ollama' in text or 'wrong answers' in text:
                    # Set message to the supplied text.
                    message = 'Ollama could not generate a question. Check the local model and retry.'
                else:  # Use the alternative path when the preceding condition does not apply.
                    # Set message to the supplied text.
                    message = 'The operation could not finish. Retry or check the backend terminal.'
                # Prepare (status, result) for this operation.
                status, result = 503, dict(error=message)
            except Exception:  # Handle Exception from the preceding operation.
                # Call log.exception with 'Unexpected API failure'.
                log.exception('Unexpected API failure')
                # Prepare (status, result) for this operation.
                status, result = 500, dict(error='Backend error. Check the backend terminal.')
            # Use json.dumps(result, ensure_ascii=False).encode('utf-8') to obtain payload.
            payload = json.dumps(result, ensure_ascii=False).encode('utf-8')
            # Handle Broken Pipe Error, Connection Reset Error during this operation.
            try:
                # Call send_response with status.
                self.send_response(status)
                # Call send_header with 'Content-Type'.
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                # Call send_header with 'Content-Length'.
                self.send_header('Content-Length', str(len(payload)))
                # Call send_header with 'Cache-Control'.
                self.send_header('Cache-Control', 'no-store')
                # End headers.
                self.end_headers()
                # Write payload to wfile.
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):  # Handle (BrokenPipeError, ConnectionResetError) from the preceding operation.
                # Leave the current state unchanged.
                pass

        # Log message.
        def log_message(self, fmt, *args):
            # Call log.info with fmt.
            pass  # Never log arbitrary request paths or client input.
    # Return Handler.
    return Handler


# Run the api entry point.
def main(argv=None):
    # Use argparse.ArgumentParser(description='Markdown Quiz HTTP backend for Obsidian') to obtain parser.
    parser = argparse.ArgumentParser(description='Markdown Quiz HTTP backend for Obsidian')
    # Call parser.add_argument with '--data'.
    parser.add_argument('--data', help='Separate quiz JSON directory')
    # Call parser.add_argument with '--host'.
    parser.add_argument('--host', default='127.0.0.1')
    # Call parser.add_argument with '--port'.
    parser.add_argument('--port', type=int, default=8765)
    # Call parser.add_argument with '--tls-cert'.
    parser.add_argument('--tls-cert', help='PEM server certificate for HTTPS')
    # Call parser.add_argument with '--tls-key'.
    parser.add_argument('--tls-key', help='PEM private key for HTTPS')
    # Use parser.parse_args(argv) to obtain args.
    args = parser.parse_args(argv)
    if not args.tls_cert or not args.tls_key:
        parser.error('The Docker backend requires a TLS certificate and key.')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.tls_cert, args.tls_key)
    # Basic Config on logging.
    logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
    # Take this branch when args.data.
    if args.data:
        # Set os.environ['DATA_PATH'] from args.data.
        os.environ['DATA_PATH'] = args.data
    # Read the environment override for token.
    from quiz_backend.credentials import Credentials
    settings = load_settings()
    settings.vault_path = str(Path(settings.data_path) / 'empty')
    Path(settings.vault_path).mkdir(parents=True, exist_ok=True)
    api = QuizAPI(QuizBackend(settings))
    credentials = Credentials(Path(args.tls_key).parent)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(api, credentials=credentials))
    # Handshake in the request thread, under the handler's socket timeout.
    server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
    print(f'Quiz backend {VERSION} ready on HTTPS port {server.server_port}', flush=True)
    # Show f'Vault: {Path(settings.vault_path).resolve()}' in the terminal.
    print(f'Vault: {Path(settings.vault_path).resolve()}', flush=True)
    # Handle Keyboard Interrupt during this operation.
    try:
        # Serve forever on server.
        server.serve_forever()
    except KeyboardInterrupt:  # Handle KeyboardInterrupt from the preceding operation.
        # Leave the current state unchanged.
        pass
    finally:  # Finish cleanup even if the operation raises an exception.
        # Server close on server.
        server.server_close()


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main.
    main()
