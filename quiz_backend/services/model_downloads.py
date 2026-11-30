"""Background Ollama pulls with bounded progress and one download per service."""
# Use deepcopy from copy.
from copy import deepcopy
# Load json.
import json
# Load re.
import re
# Load threading.
import threading
# Load time.
import time
# Use HTTPError, URLError from urllib.error.
from urllib.error import HTTPError, URLError
# Use ProxyHandler, Request, build_opener from urllib.request.
from urllib.request import ProxyHandler, Request, build_opener
# Load uuid.
import uuid


# Use re.compile(…) to obtain MODEL_NAME.
MODEL_NAME = re.compile(r'(?:[A-Za-z0-9][A-Za-z0-9_-]*/)?[A-Za-z0-9][A-Za-z0-9_.-]*(?::[A-Za-z0-9][A-Za-z0-9_.-]*)?')
# Set MAX_LINE to 16384.
MAX_LINE = 16_384
# Set MAX_SECONDS to 3600.
MAX_SECONDS = 3600
# Set MAX_JOBS to 32.
MAX_JOBS = 32


class DownloadBusyError(RuntimeError):
    """A different model is already downloading to this Ollama service."""


class DownloadNotFoundError(LookupError):
    """The download ID does not belong to this Ollama service."""


# Model name.
def model_name(value):
    # Enforce the following requirement: Enter an Ollama library model name, such as qwen3.5:9b or namespace/model:tag.
    if not isinstance(value, str) or len(value) > 200 or not MODEL_NAME.fullmatch(value.strip()):
        # Report Value Error.
        raise ValueError('Enter an Ollama library model name, such as qwen3.5:9b or namespace/model:tag.')
    # Use value.strip() to obtain value.
    value = value.strip()
    # Return value if ':' in value else value + ':latest'.
    return value if ':' in value else value + ':latest'


class ModelDownloads:
    """Shared by vaults so a large pull never holds a quiz/database lock."""

    # Initialize the state used by this instance.
    def __init__(self):
        # Use threading.Lock() to obtain _lock.
        self._lock = threading.Lock()
        # Prepare _jobs for this operation.
        self._jobs = {}
        # Prepare _services for this operation.
        self._services = {}
        # Prepare _active for this operation.
        self._active = {}

    # Start.
    def start(self, ollama_url, model):
        # Use model_name(model) to obtain model.
        model = model_name(model)
        # Use ollama_url.rstrip('/') to obtain service.
        service = ollama_url.rstrip('/')
        # Keep _lock active for this block.
        with self._lock:
            # Use self._active.get(service) to obtain active.
            active = self._active.get(service)
            # Take this branch when active.
            if active:
                # Set job from self._jobs[active].
                job = self._jobs[active]
                # Take this branch when job['model'] == model.
                if job['model'] == model:
                    # Return deepcopy(job).
                    return deepcopy(job)
                # Report Download Busy Error.
                raise DownloadBusyError(f"Wait for {job['model']} to finish downloading before starting another model.")
            # Completed downloads are only retained for status polling. Bound
            # their memory without evicting a running download on another service.
            for identity in list(self._jobs):
                # Take this branch when len(self._jobs) < MAX_JOBS.
                if len(self._jobs) < MAX_JOBS:
                    # Leave this loop.
                    break
                # Take this branch when self._jobs[identity]['status'] != 'downloading'.
                if self._jobs[identity]['status'] != 'downloading':
                    # Remove identity from jobs.
                    self._jobs.pop(identity)
                    # Remove identity from services.
                    self._services.pop(identity)
            # Enforce the following requirement: Too many model downloads are running. Wait for one to finish.
            if len(self._jobs) >= MAX_JOBS:
                # Report Download Busy Error.
                raise DownloadBusyError('Too many model downloads are running. Wait for one to finish.')
            # Set identity from uuid.uuid4().hex.
            identity = uuid.uuid4().hex
            # Build the mapping for job.
            job = dict(download_id=identity, model=model, status='downloading',
                       message='Starting download…', completed=0, total=0)  # Supply message, completed, total.
            # Set self._jobs[identity] from job.
            self._jobs[identity] = job
            # Set self._services[identity] from service.
            self._services[identity] = service
            # Set self._active[service] from identity.
            self._active[service] = identity
            # Make an independent copy for result.
            result = deepcopy(job)
        # Use threading.Thread(…) to obtain worker.
        worker = threading.Thread(target=self._run, args=(service, identity, model), daemon=True)
        # Handle Runtime Error during this operation.
        try:
            # Start worker.
            worker.start()
        except RuntimeError:  # Handle RuntimeError from the preceding operation.
            # Call _finish with service.
            self._finish(service, identity, error='Could not start the model download. Retry shortly.')
            # Return self.get(service, identity).
            return self.get(service, identity)
        # Return result.
        return result

    # Get.
    def get(self, ollama_url, identity):
        # Keep _lock active for this block.
        with self._lock:
            # Enforce the following requirement: Model download not found. Start the download again to reconnect.
            if self._services.get(identity) != ollama_url.rstrip('/') or identity not in self._jobs:
                # Report Download Not Found Error.
                raise DownloadNotFoundError('Model download not found. Start the download again to reconnect.')
            # Return deepcopy(self._jobs[identity]).
            return deepcopy(self._jobs[identity])

    # Update.
    def _update(self, identity, **fields):
        # Keep _lock active for this block.
        with self._lock:
            # Call self._jobs[identity].update with fields.
            self._jobs[identity].update(fields)

    # Finish.
    def _finish(self, service, identity, error=None):
        # Keep _lock active for this block.
        with self._lock:
            # Set job from self._jobs[identity].
            job = self._jobs[identity]
            # Take this branch when error.
            if error:
                # Call job.update().
                job.update(status='error', message=error, error=error)
            else:  # Use the alternative path when the preceding condition does not apply.
                # Call job.update().
                job.update(status='complete', message='Model downloaded.', completed=job['total'])
            # Take this branch when self._active.get(service) == identity.
            if self._active.get(service) == identity:
                # Remove service from active.
                self._active.pop(service)

    # Run.
    def _run(self, service, identity, model):
        # Use Request(…) to obtain request.
        request = Request(service + '/api/pull', data=json.dumps(dict(model=model, stream=True)).encode(),
                          headers={'Content-Type': 'application/json'})  # Supply headers, Content-Type.
        # Use time.monotonic() to obtain started.
        started = time.monotonic()
        # Prepare layers for this operation.
        layers = {}
        # Handle HTTPError, URLError, OSError, Timeout Error, Value Error, Unicode Error, Type Error during this operation.
        try:
            # Keep build_opener(ProxyHandler({})).open(request, timeout=60) active for this block.
            with build_opener(ProxyHandler({})).open(request, timeout=60) as response:
                # Repeat while True.
                while True:
                    # Enforce the following requirement: Model download exceeded one hour. Retry to resume it.
                    if time.monotonic() - started > MAX_SECONDS:
                        # Report Value Error.
                        raise ValueError('Model download exceeded one hour. Retry to resume it.')
                    # Use response.readline(MAX_LINE + 1) to obtain raw.
                    raw = response.readline(MAX_LINE + 1)
                    # Enforce the following requirement: Ollama ended the download before confirming success. Retry to resume it.
                    if not raw:
                        # Report Value Error.
                        raise ValueError('Ollama ended the download before confirming success. Retry to resume it.')
                    # Enforce the following requirement: Ollama download progress exceeded the size limit.
                    if len(raw) > MAX_LINE:
                        # Report Value Error.
                        raise ValueError('Ollama download progress exceeded the size limit.')
                    # Take this branch when not raw.strip().
                    if not raw.strip():
                        # Advance to the next iteration.
                        continue
                    # Decode the JSON into item.
                    item = json.loads(raw)
                    # Enforce the following requirement: Ollama returned invalid download progress.
                    if not isinstance(item, dict):
                        # Report Value Error.
                        raise ValueError('Ollama returned invalid download progress.')
                    # Take this branch when item.get('error').
                    if item.get('error'):
                        # Report Value Error.
                        raise ValueError('Ollama: ' + str(item['error'])[:500])
                    # Use item.get('status') to obtain status.
                    status = item.get('status')
                    # Enforce the following requirement: Ollama returned invalid download progress.
                    if not isinstance(status, str) or not status.strip():
                        # Report Value Error.
                        raise ValueError('Ollama returned invalid download progress.')
                    # Take this branch when status == 'success'.
                    if status == 'success':
                        # Call _finish with service.
                        self._finish(service, identity)
                        # Finish this operation early.
                        return
                    # Take this branch when 'completed' in item or 'total' in item.
                    if 'completed' in item or 'total' in item:
                        # Use item.get('digest', 'current') to obtain digest.
                        digest = item.get('digest', 'current')
                        # Enforce the following requirement: Ollama returned invalid model layer information.
                        if not isinstance(digest, str) or len(digest) > 200 or len(layers) >= 1024 and digest not in layers:
                            # Report Value Error.
                            raise ValueError('Ollama returned invalid model layer information.')
                        # Use layers.get(digest, (0, 0)) to obtain (old_total, old_completed).
                        old_total, old_completed = layers.get(digest, (0, 0))
                        # Prepare (total, completed) for this operation.
                        total, completed = item.get('total', old_total), item.get('completed', old_completed)
                        # Enforce the following requirement: Ollama returned invalid download byte counts.
                        if any(type(value) is not int or not 0 <= value < 2**53 for value in (total, completed)):
                            # Report Value Error.
                            raise ValueError('Ollama returned invalid download byte counts.')
                        # Enforce the following requirement: Ollama returned inconsistent download byte counts.
                        if total and completed > total:
                            # Report Value Error.
                            raise ValueError('Ollama returned inconsistent download byte counts.')
                        # Prepare layers[digest] for this operation.
                        layers[digest] = (total, completed)
                    # Call _update with identity.
                    self._update(identity, message=status[:500], total=sum(layer[0] for layer in layers.values()),
                                 completed=sum(layer[1] for layer in layers.values()))  # Supply completed.
        except HTTPError as exc:  # Handle HTTPError from the preceding operation.
            # Handle OSError, Value Error, Unicode Error during this operation.
            try:
                # Decode the JSON into envelope.
                envelope = json.loads(exc.read(4096))
                # Choose detail based on isinstance(envelope, dict).
                detail = envelope.get('error') if isinstance(envelope, dict) else None
            except (OSError, ValueError, UnicodeError):  # Handle (OSError, ValueError, UnicodeError) from the preceding operation.
                # Set detail to None.
                detail = None
            # Set error from the values of detail, exc, str.
            error = f'Ollama HTTP {exc.code}: ' + (str(detail)[:500] if detail else 'Could not download this model.')
            # Call _finish with service.
            self._finish(service, identity, error=error)
        except (URLError, OSError, TimeoutError):  # Handle (URLError, OSError, TimeoutError) from the preceding operation.
            # Call _finish with service.
            self._finish(service, identity, error='Ollama download disconnected or timed out. Check Ollama and retry to resume.')
        except (ValueError, UnicodeError, TypeError) as exc:  # Handle (ValueError, UnicodeError, TypeError) from the preceding operation.
            # Call _finish with service.
            self._finish(service, identity, error=str(exc)[:600])
