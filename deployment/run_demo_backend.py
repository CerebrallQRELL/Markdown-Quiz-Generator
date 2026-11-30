"""Keep the demo desktop online while its local quiz API restarts."""

import hashlib  # Compare file contents across Windows bind mounts.
import os  # Read the runner and development settings supplied by Compose.
from pathlib import Path  # Locate Python modules in the watched directory.
import signal  # Receive Docker shutdown requests.
import subprocess  # Run the API in its own process.
import sys  # Start the child with the same Python interpreter.
import threading  # Interrupt polling promptly on shutdown.


def source_revision(root):
    """Fingerprint both paths and contents so renames and same-size edits trigger a reload."""
    digest = hashlib.sha256()  # Build one revision for the entire source tree.
    for path in sorted(Path(root).rglob('*.py')):  # Keep traversal order stable across polls.
        digest.update(path.relative_to(root).as_posix().encode())  # Include additions and renames.
        digest.update(path.read_bytes())  # Detect edits even when timestamps are preserved.
    return digest.digest()  # Compare raw bytes on the next poll.


def supervise(command, stop, reload_path=None, interval=1):
    """Restart a cleanly exited API, or reload edited code while developing the demo."""
    revision = source_revision(reload_path) if reload_path else None  # The packaged demo has no watcher.
    while not stop.is_set():  # A shutdown request owns the final decision to launch.
        child = subprocess.Popen(command)  # Keep the desktop's network namespace in the parent.
        awaiting_fix = False  # Announce a failed launch once per child.
        try:  # Always reap this child before starting another.
            while not stop.wait(interval):  # Wake immediately for shutdown.
                exit_code = child.poll()  # A running child has no exit code yet.
                if exit_code == 0:  # The admin restart endpoint exits successfully.
                    print('Restarting demo backend.', flush=True)  # Make the restart visible in Compose logs.
                    break  # Launch the replacement on the next outer iteration.
                if exit_code is not None and not reload_path:  # Packaged code cannot change in place.
                    return exit_code  # Let the container restart policy handle the failure.
                if exit_code is not None and not awaiting_fix:  # Avoid respawning broken development code.
                    print('Backend failed. Waiting for a Python edit.', flush=True)  # Explain the pause.
                    awaiting_fix = True  # Keep polling without repeating the diagnostic.
                    continue  # Allow the editor one interval to finish the save.
                if reload_path:  # Only source checkouts need file-change detection.
                    try:  # An editor may replace a file during the directory walk.
                        current = source_revision(reload_path)  # Read the latest complete revision.
                    except OSError:  # Retry a transient read failure on the next poll.
                        continue
                    if current != revision:  # Restart once for each new revision.
                        revision = current  # Remember what the replacement child will load.
                        print('Python source changed; reloading demo backend.', flush=True)  # Supply flush.
                        break  # Stop the current child before relaunching it.
        finally:  # Handle shutdown, reload and unexpected exceptions in one place.
            if child.poll() is None:  # Already-exited children need no signal.
                child.terminate()  # Give the API an opportunity to exit cleanly.
                try:
                    child.wait(timeout=10)  # Bound the graceful shutdown period.
                except subprocess.TimeoutExpired:  # Handle subprocess.TimeoutExpired from the preceding operation.
                    child.kill()  # Force an unresponsive child to exit.
                    child.wait()  # Reap it before the next launch.
    return 0  # Docker requested a normal shutdown.


def main():
    """Start the loopback API with the demo vault and private execution runner."""
    if not os.getenv('QUIZ_RUNNER_SOCKET') or not os.getenv('QUIZ_RUNNER_TOKEN_FILE'):
        raise RuntimeError('Configure the private execution runner before starting the demo API.')
    os.environ.pop('QUIZ_API_TOKEN', None)  # Obsidian connects locally in the shared namespace.
    stop = threading.Event()  # Set this event to interrupt either polling loop.
    for signum in (signal.SIGTERM, signal.SIGINT):  # Accept Docker stop and terminal interrupts.
        signal.signal(signum, lambda *_: stop.set())  # Perform child cleanup in the supervisor.
    command = [sys.executable, '/app/bootstrap_server.py']
    development = os.getenv('MQ_DEMO_DEVELOPMENT') == '1'  # The source overlay enables live reload.
    reload_path = Path('/app/quiz_backend') if development else None  # Watch Python modules only.
    return supervise(command, stop, reload_path)  # Forward the API lifecycle status to Docker.


if __name__ == '__main__':  # Imports expose the lifecycle helpers without launching a child.
    raise SystemExit(main())  # Return the supervisor's status to Compose.
