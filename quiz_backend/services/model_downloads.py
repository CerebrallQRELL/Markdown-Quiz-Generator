"""Background Ollama pulls with bounded progress and one download per service."""
from copy import deepcopy
import json
import re
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener
import uuid


MODEL_NAME = re.compile(r'(?:[A-Za-z0-9][A-Za-z0-9_-]*/)?[A-Za-z0-9][A-Za-z0-9_.-]*(?::[A-Za-z0-9][A-Za-z0-9_.-]*)?')
MAX_LINE = 16_384
MAX_SECONDS = 3600
MAX_JOBS = 32


class DownloadBusyError(RuntimeError):
    """A different model is already downloading to this Ollama service."""


class DownloadNotFoundError(LookupError):
    """The download ID does not belong to this Ollama service."""


def model_name(value):
    if not isinstance(value, str) or len(value) > 200 or not MODEL_NAME.fullmatch(value.strip()):
        raise ValueError('Enter an Ollama library model name, such as qwen3.5:9b or namespace/model:tag.')
    value = value.strip()
    return value if ':' in value else value + ':latest'


class ModelDownloads:
    """Shared by vaults so a large pull never holds a quiz/database lock."""

    def __init__(self):
        self._lock = threading.Lock()
        self._jobs = {}
        self._services = {}
        self._active = {}

    def start(self, ollama_url, model):
        model = model_name(model)
        service = ollama_url.rstrip('/')
        with self._lock:
            active = self._active.get(service)
            if active:
                job = self._jobs[active]
                if job['model'] == model:
                    return deepcopy(job)
                raise DownloadBusyError(f"Wait for {job['model']} to finish downloading before starting another model.")
            # Completed downloads are only retained for status polling. Bound
            # their memory without evicting a running download on another service.
            for identity in list(self._jobs):
                if len(self._jobs) < MAX_JOBS:
                    break
                if self._jobs[identity]['status'] != 'downloading':
                    self._jobs.pop(identity)
                    self._services.pop(identity)
            if len(self._jobs) >= MAX_JOBS:
                raise DownloadBusyError('Too many model downloads are running. Wait for one to finish.')
            identity = uuid.uuid4().hex
            job = dict(download_id=identity, model=model, status='downloading',
                       message='Starting download…', completed=0, total=0)
            self._jobs[identity] = job
            self._services[identity] = service
            self._active[service] = identity
            result = deepcopy(job)
        worker = threading.Thread(target=self._run, args=(service, identity, model), daemon=True)
        try:
            worker.start()
        except RuntimeError:
            self._finish(service, identity, error='Could not start the model download. Retry shortly.')
            return self.get(service, identity)
        return result

    def get(self, ollama_url, identity):
        with self._lock:
            if self._services.get(identity) != ollama_url.rstrip('/') or identity not in self._jobs:
                raise DownloadNotFoundError('Model download not found. Start the download again to reconnect.')
            return deepcopy(self._jobs[identity])

    def _update(self, identity, **fields):
        with self._lock:
            self._jobs[identity].update(fields)

    def _finish(self, service, identity, error=None):
        with self._lock:
            job = self._jobs[identity]
            if error:
                job.update(status='error', message=error, error=error)
            else:
                job.update(status='complete', message='Model downloaded.', completed=job['total'])
            if self._active.get(service) == identity:
                self._active.pop(service)

    def _run(self, service, identity, model):
        request = Request(service + '/api/pull', data=json.dumps(dict(model=model, stream=True)).encode(),
                          headers={'Content-Type': 'application/json'})
        started = time.monotonic()
        layers = {}
        try:
            with build_opener(ProxyHandler({})).open(request, timeout=60) as response:
                while True:
                    if time.monotonic() - started > MAX_SECONDS:
                        raise ValueError('Model download exceeded one hour. Retry to resume it.')
                    raw = response.readline(MAX_LINE + 1)
                    if not raw:
                        raise ValueError('Ollama ended the download before confirming success. Retry to resume it.')
                    if len(raw) > MAX_LINE:
                        raise ValueError('Ollama download progress exceeded the size limit.')
                    if not raw.strip():
                        continue
                    item = json.loads(raw)
                    if not isinstance(item, dict):
                        raise ValueError('Ollama returned invalid download progress.')
                    if item.get('error'):
                        raise ValueError('Ollama: ' + str(item['error'])[:500])
                    status = item.get('status')
                    if not isinstance(status, str) or not status.strip():
                        raise ValueError('Ollama returned invalid download progress.')
                    if status == 'success':
                        self._finish(service, identity)
                        return
                    if 'completed' in item or 'total' in item:
                        digest = item.get('digest', 'current')
                        if not isinstance(digest, str) or len(digest) > 200 or len(layers) >= 1024 and digest not in layers:
                            raise ValueError('Ollama returned invalid model layer information.')
                        old_total, old_completed = layers.get(digest, (0, 0))
                        total, completed = item.get('total', old_total), item.get('completed', old_completed)
                        if any(type(value) is not int or not 0 <= value < 2**53 for value in (total, completed)):
                            raise ValueError('Ollama returned invalid download byte counts.')
                        if total and completed > total:
                            raise ValueError('Ollama returned inconsistent download byte counts.')
                        layers[digest] = (total, completed)
                    self._update(identity, message=status[:500], total=sum(layer[0] for layer in layers.values()),
                                 completed=sum(layer[1] for layer in layers.values()))
        except HTTPError as exc:
            try:
                envelope = json.loads(exc.read(4096))
                detail = envelope.get('error') if isinstance(envelope, dict) else None
            except (OSError, ValueError, UnicodeError):
                detail = None
            error = f'Ollama HTTP {exc.code}: ' + (str(detail)[:500] if detail else 'Could not download this model.')
            self._finish(service, identity, error=error)
        except (URLError, OSError, TimeoutError):
            self._finish(service, identity, error='Ollama download disconnected or timed out. Check Ollama and retry to resume.')
        except (ValueError, UnicodeError, TypeError) as exc:
            self._finish(service, identity, error=str(exc)[:600])
