"""Managed deployment's private, authenticated Docker execution service."""

# Use asdict, replace from dataclasses.
from dataclasses import asdict, replace
# Load hashlib.
import hashlib
# Load hmac.
import hmac
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Load re.
import re
# Load secrets.
import secrets
# Load socketserver.
import socketserver
# Load subprocess.
import subprocess
# Load sys.
import sys
# Load threading.
import threading

# Use Settings from config.
from ..config import Settings
# Use read_json, write_json from notes.storage.
from ..notes.storage import read_json, write_json
# Use install_libraries, package_names from libraries.
from .libraries import install_libraries, package_names
# Use read_token, receive_frame, send_frame, TOKEN_FORMAT from runner_transport.
from .runner_transport import read_token, receive_frame, send_frame, TOKEN_FORMAT
# Use check_sandbox_available, run_in_sandbox, MAX_CODE_BYTES, MAX_STREAM_BYTES, RUNNER_JOB_LABEL from sandbox.
from .sandbox import (
    check_sandbox_available,
    run_in_sandbox,
    MAX_CODE_BYTES,
    MAX_STREAM_BYTES,
    RUNNER_JOB_LABEL,
)


# Prepare REQUEST_FIELDS for this operation.
REQUEST_FIELDS = {
    "health": {"image"},  # Supply health.
    "terminal_start": {"image", "code"},
    "terminal_line": {"image", "job", "line", "sequence"},
    "run": {"image", "code", "stdin"},  # Supply run.
    "libraries": {"packages"},  # Supply libraries.
}
# Use re.compile('sha256:[0-9a-f]{64}') to obtain IMAGE_DIGEST.
IMAGE_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


class Runner:
    """Authenticate each request and enforce server-owned image and resource policy."""

    # Initialize the state used by this instance.
    def __init__(
        self, token: str, base_reference: str, policy: Settings, registry_path: Path
    ):
        # Set token from token.
        self.token = token
        # The label is a deployment identifier, independent of job contents and safe to expose to Docker.
        self.owner = hashlib.sha256(token.encode("ascii")).hexdigest()[:32]
        # Set base_reference from base_reference.
        self.base_reference = base_reference
        # Set policy from policy.
        self.policy = policy
        # Set registry_path from registry_path.
        self.registry_path = registry_path
        # Read stored JSON into registry.
        self.registry = read_json(registry_path, dict)
        # Use threading.Lock() to obtain registry_lock.
        self.registry_lock = threading.Lock()
        # Use threading.Lock() to obtain install_lock.
        self.install_lock = threading.Lock()

    def image_settings(self, requested: str) -> Settings:
        """Resolve only the pinned base and library images installed by this runner."""
        # Enforce the following requirement: Invalid runner image selection.
        if not isinstance(requested, str) or len(requested) > 255:
            # Report Value Error.
            raise ValueError("Invalid runner image selection.")
        # Take this branch when requested in (self.base_reference, self.policy.sandbox_image).
        if requested in (self.base_reference, self.policy.sandbox_image):
            # Return policy.
            return self.policy
        # Keep registry_lock active for this block.
        with self.registry_lock:
            # Enforce the following requirement: Image is not registered with this runner.
            if not IMAGE_DIGEST.fullmatch(requested) or requested not in self.registry:
                # Report Value Error.
                raise ValueError("Image is not registered with this runner.")
        # Return replace(self.policy, sandbox_image=requested).
        return replace(self.policy, sandbox_image=requested)

    def install(self, value: str) -> dict:
        """Serialize explicit library builds while existing images remain usable."""
        # Use package_names(value) to obtain packages.
        packages = package_names(value)
        # Take this branch when not packages.
        if not packages:
            # Return dict(image=self.base_reference, packages='').
            return dict(image=self.base_reference, packages="")
        # Enforce the following requirement: A managed library installation is already in progress.
        if not self.install_lock.acquire(blocking=False):
            # Report Runtime Error.
            raise RuntimeError("A managed library installation is already in progress.")
        # Ensure cleanup runs on every exit.
        try:
            # Keep registry_lock active for this block.
            with self.registry_lock:
                # Enforce the following requirement: The managed library registry is full.
                if len(self.registry) >= 256:
                    # Report Runtime Error.
                    raise RuntimeError("The managed library registry is full.")
            # Use install_libraries(' '.join(packages)) to obtain (image, installed).
            image, installed = install_libraries(" ".join(packages))
            # Keep registry_lock active for this block.
            with self.registry_lock:
                # Prepare registry for this operation.
                registry = {**self.registry, image: installed}
                # Call write_json with registry_path.
                write_json(self.registry_path, registry)
                # Set registry from registry.
                self.registry = registry
            # Return dict(image=image, packages=installed).
            return dict(image=image, packages=installed)
        finally:  # Finish cleanup even if the operation raises an exception.
            # Release on install lock.
            self.install_lock.release()

    # Dispatch.
    def dispatch(self, request: dict) -> dict:
        # Use request.get('token') to obtain supplied.
        supplied = request.get("token")
        # Enforce the following requirement: Runner authentication failed.
        if (
            not isinstance(supplied, str)
            or not TOKEN_FORMAT.fullmatch(supplied)
            or not hmac.compare_digest(supplied, self.token)
        ):
            # Report Value Error.
            raise ValueError("Runner authentication failed.")
        # Use request.get('operation') to obtain operation.
        operation = request.get("operation")
        # Enforce the following requirement: Invalid runner operation.
        if not isinstance(operation, str) or operation not in REQUEST_FIELDS:
            # Report Value Error.
            raise ValueError("Invalid runner operation.")
        # Enforce the following requirement: Unexpected or missing runner fields.
        if request.keys() != REQUEST_FIELDS[operation] | {"operation", "token"}:
            # Report Value Error.
            raise ValueError("Unexpected or missing runner fields.")

        # Take this branch when operation == 'libraries'.
        if operation == "libraries":
            # Return self.install(request['packages']).
            return self.install(request["packages"])

        # Use self.image_settings(request['image']) to obtain settings.
        settings = self.image_settings(request["image"])
        # Take this branch when operation == 'health'.
        if operation in ("terminal_start", "terminal_line"):
            from .terminal import dispatch
            return dispatch(settings, operation, request, self.owner)
        if operation == "health":
            # Call check_sandbox_available with settings.
            check_sandbox_available(settings)
            # Return dict(available=True).
            return dict(available=True)

        # No request sets privileged options, mounts, network access, or resource limits.
        for field, bound in (("code", MAX_CODE_BYTES), ("stdin", MAX_STREAM_BYTES)):
            # Set value from request[field].
            value = request[field]
            # Take this branch when not isinstance(value, str) or len(value.encode('utf-8')) > bound.
            if not isinstance(value, str) or len(value.encode("utf-8")) > bound:
                # Report Value Error.
                raise ValueError(f"Invalid or oversized runner {field}.")
        # Return asdict(…).
        return asdict(
            run_in_sandbox(  # Complete the inputs for the returned value.
                request["code"], settings, request["stdin"], job_owner=self.owner  # Supply job_owner.
            )
        )


# Define Runner Handler.
class RunnerHandler(socketserver.BaseRequestHandler):
    # Handle.
    def handle(self):
        # Handle Value Error, Recursion Error, OSError, Runtime Error during this operation.
        try:
            # Use receive_frame(self.request, 5) to obtain request.
            request = receive_frame(self.request, 5)
            # Build the mapping for response.
            response = dict(result=self.server.runner.dispatch(request))
        except (ValueError, RecursionError) as exc:  # Handle (ValueError, RecursionError) from the preceding operation.
            # Build the mapping for response.
            response = dict(error=str(exc)[:300])
        except (OSError, RuntimeError):  # Handle (OSError, RuntimeError) from the preceding operation.
            # Docker diagnostics may contain infrastructure details. Keep them out of the API.
            response = dict(
                error="The managed execution runner could not complete the operation."  # Supply error.
            )
        # Handle OSError, Value Error during this operation.
        try:
            # Call send_frame with request.
            send_frame(self.request, response)
        except (OSError, ValueError):  # Handle (OSError, ValueError) from the preceding operation.
            # Leave the current state unchanged.
            pass


# Use getattr(socketserver, 'UnixStreamServer', socketserver.BaseServer) to obtain _UnixStreamServer.
_UnixStreamServer = getattr(socketserver, "UnixStreamServer", socketserver.BaseServer)


class RunnerServer(socketserver.ThreadingMixIn, _UnixStreamServer):
    """Bound active requests, including peers that connect and send an incomplete frame."""

    # Set daemon_threads to True.
    daemon_threads = True
    # Set request_queue_size to 8.
    request_queue_size = 8

    # Initialize the state used by this instance.
    def __init__(self, path: Path, runner: Runner):
        # Allow policy tests to import on Windows while keeping the listener Unix-only.
        if _UnixStreamServer is socketserver.BaseServer:
            # Report Runtime Error.
            raise RuntimeError("The managed runner requires Unix sockets.")
        # Set runner from runner.
        self.runner = runner
        # Use threading.BoundedSemaphore(3) to obtain workers.
        self.workers = threading.BoundedSemaphore(3)
        # Call super().__init__ with str(path).
        super().__init__(str(path), RunnerHandler)

    # Process request.
    def process_request(self, request, client_address):
        # Take this branch when not self.workers.acquire(blocking=False).
        if not self.workers.acquire(blocking=False):
            # Call shutdown_request with request.
            self.shutdown_request(request)
            # Finish this operation early.
            return
        # Handle Base Exception during this operation.
        try:
            # Call super().process_request with request.
            super().process_request(request, client_address)
        except BaseException:  # Handle BaseException from the preceding operation.
            # Release on workers.
            self.workers.release()
            # Report the original error.
            raise

    # Process request thread.
    def process_request_thread(self, request, client_address):
        # Ensure cleanup runs on every exit.
        try:
            # Call super().process_request_thread with request.
            super().process_request_thread(request, client_address)
        finally:  # Finish cleanup even if the operation raises an exception.
            # Release on workers.
            self.workers.release()


def prepare_base_image(reference: str) -> str:
    """Pull a configured image if needed and pin its digest for this process."""
    # Enforce the following requirement: Invalid configured runner base image.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/@-]{0,254}", reference):
        # Report Value Error.
        raise ValueError("Invalid configured runner base image.")
    # Prepare inspect for this operation.
    inspect = ["docker", "image", "inspect", "--format", "{{.Id}}", reference]
    # Use subprocess.run(inspect, capture_output=True, text=True, timeout=30) to obtain result.
    result = subprocess.run(inspect, capture_output=True, text=True, timeout=30)
    # Take this branch when result.returncode.
    if result.returncode:
        # Call subprocess.run with ['docker', 'pull', reference].
        subprocess.run(["docker", "pull", reference], check=True, timeout=600)
        # Use subprocess.run(…) to obtain result.
        result = subprocess.run(
            inspect, check=True, capture_output=True, text=True, timeout=30  # Supply check, capture_output, text, timeout.
        )
    # Use result.stdout.strip() to obtain digest.
    digest = result.stdout.strip()
    # Enforce the following requirement: Could not verify the runner base image digest.
    if not IMAGE_DIGEST.fullmatch(digest):
        # Report Runtime Error.
        raise RuntimeError("Could not verify the runner base image digest.")
    # Return digest.
    return digest


def remove_abandoned_jobs(owner: str) -> None:
    """Reclaim previous jobs of this deployment after a runner process restart."""
    # Use subprocess.run(…) to obtain listed.
    listed = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"label={RUNNER_JOB_LABEL}={owner}"],  # Complete the inputs for listed.
        check=True,  # Supply check.
        capture_output=True,  # Supply capture_output.
        text=True,  # Supply text.
        timeout=15,  # Supply timeout.
    )
    # Use listed.stdout.split() to obtain containers.
    containers = listed.stdout.split()
    # Take this branch when containers.
    if containers:
        # Enforce the following requirement: Unexpected container identity during managed runner cleanup.
        if any(not re.fullmatch(r"[0-9a-f]{12,64}", name) for name in containers):
            # Report Runtime Error.
            raise RuntimeError(
                "Unexpected container identity during managed runner cleanup."
            )
        # Call subprocess.run with ['docker', 'rm', '--force', *containers].
        subprocess.run(["docker", "rm", "--force", *containers], check=True, timeout=30)


# Serve.
def serve(socket_path: Path, token_path: Path, registry_path: Path):
    # Take this branch when not token_path.exists().
    if not token_path.exists():
        # Publish the token atomically so the API never reads partially generated credentials.
        temporary = token_path.with_suffix(".new")
        # Write the combined value to temporary.
        temporary.write_text(secrets.token_hex(32) + "\n", encoding="ascii")
        # Call temporary.replace with token_path.
        temporary.replace(token_path)
    # Use read_token(token_path) to obtain token.
    token = read_token(token_path)
    # Read the environment override for base_reference.
    base_reference = os.getenv("SANDBOX_IMAGE", Settings.sandbox_image)
    # Use Settings(sandbox_image=prepare_base_image(base_reference), sandbox_timeout=float(os.getenv('SANDBOX_TIMEOUT', '5')), sandbox_memory=os.getenv('SANDBOX_MEMORY', '128m'), sandbox_cpus=float(os.getenv('SANDBOX_CPUS', '0.5'))).validate(…) to obtain policy.
    policy = Settings(
        sandbox_image=prepare_base_image(base_reference),  # Supply sandbox_image.
        sandbox_timeout=float(os.getenv("SANDBOX_TIMEOUT", "5")),  # Supply sandbox_timeout.
        sandbox_memory=os.getenv("SANDBOX_MEMORY", "128m"),  # Supply sandbox_memory.
        sandbox_cpus=float(os.getenv("SANDBOX_CPUS", "0.5")),  # Supply sandbox_cpus.
    ).validate()  # Complete the inputs for policy.
    # Use policy.sandbox_memory.lower() to obtain memory.
    memory = policy.sandbox_memory.lower()
    # Set memory_bytes from int(memory[:-1]) * {'k': 1024, 'm': 1024 ** 2, 'g': 1024 ** 3}[memory[-1]].
    memory_bytes = (
        int(memory[:-1]) * {"k": 1024, "m": 1024**2, "g": 1024**3}[memory[-1]]  # Supply k, m, g.
    )
    # Enforce the following requirement: Runner policy exceeds the managed resource ceilings.
    if (
        policy.sandbox_timeout > 30
        or memory_bytes > 512 * 1024**2
        or policy.sandbox_cpus > 2
    ):
        # Report Value Error.
        raise ValueError("Runner policy exceeds the managed resource ceilings.")

    # Use Runner(token, base_reference, policy, registry_path) to obtain runner.
    runner = Runner(token, base_reference, policy, registry_path)
    # Call remove_abandoned_jobs with runner.owner.
    remove_abandoned_jobs(runner.owner)
    # Only this service receives a writable socket volume and the Docker daemon socket.
    if socket_path.is_socket():
        # Unlink socket path.
        socket_path.unlink()
    # Keep RunnerServer(socket_path, runner) active for this block.
    with RunnerServer(socket_path, runner) as server:
        # Call socket_path.chmod with 384.
        socket_path.chmod(0o600)
        # Serve forever on server.
        server.serve_forever()


# Run the runner entry point.
def main():
    # Enforce the following requirement: The managed execution runner requires Linux.
    if not sys.platform.startswith("linux"):
        # Report System Exit.
        raise SystemExit("The managed execution runner requires Linux.")
    # Load fcntl.
    import fcntl

    # Call os.umask with 63.
    os.umask(0o077)
    # Resolve the path for socket_path.
    socket_path = Path(os.environ["QUIZ_RUNNER_SOCKET"])
    # Resolve the path for token_path.
    token_path = Path(os.environ["QUIZ_RUNNER_TOKEN_FILE"])
    # Resolve the path for registry_path.
    registry_path = Path(os.environ["QUIZ_RUNNER_REGISTRY"])
    # Call socket_path.parent.mkdir().
    socket_path.parent.mkdir(parents=True, exist_ok=True)
    # Call registry_path.parent.mkdir().
    registry_path.parent.mkdir(parents=True, exist_ok=True)
    # Keep registry_path.with_suffix('.lock').open('a') active for this block.
    with registry_path.with_suffix(".lock").open("a") as lock:
        # A second runner must not reclaim jobs while the first runner still owns them.
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        # Call serve with socket_path.
        serve(socket_path, token_path, registry_path)


# Run the entry point when this file is launched directly.
if __name__ == "__main__":
    # Main.
    main()
