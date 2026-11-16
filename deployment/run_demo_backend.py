"""Supervise the local API without replacing the desktop's network namespace."""
import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading


def source_revision(root):
    """Poll content rather than relying on Windows bind-mount file events."""
    digest = hashlib.sha256()
    for path in sorted(Path(root).rglob('*.py')):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.digest()


def supervise(command, stop, reload_path=None, interval=1):
    revision = source_revision(reload_path) if reload_path else None
    child = None
    try:
        while not stop.is_set():
            child = subprocess.Popen(command)
            while not stop.wait(interval):
                code = child.poll()
                if code is not None:
                    if code:
                        if not reload_path:
                            return code
                        print('Backend source failed; waiting for the next Python edit.', flush=True)
                        # Keep the container/network alive while a syntax error
                        # is being fixed in the editor.
                        while not stop.wait(interval):
                            try:
                                current = source_revision(reload_path)
                            except OSError:
                                continue
                            if current != revision:
                                revision = current
                                break
                    # /admin/restart deliberately exits successfully.
                    if not code:
                        print('Restarting demo backend.', flush=True)
                    break
                if reload_path:
                    try:
                        current = source_revision(reload_path)
                    except OSError:
                        continue  # An editor may be replacing a source file.
                    if current != revision:
                        revision = current
                        print('Python source changed; reloading demo backend.', flush=True)
                        break
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
        return 0
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main():
    image = os.getenv('SANDBOX_IMAGE', 'python:3.13-alpine')
    if subprocess.run(['docker', 'image', 'inspect', image], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=30).returncode:
        subprocess.run(['docker', 'pull', image], check=True, timeout=600)
    os.environ.pop('QUIZ_API_TOKEN', None)
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    command = [sys.executable, '-m', 'quiz_backend.api',
        '--vault', '/config/vault', '--data', '/data', '--host', '127.0.0.1', '--port', '8765']
    reload_path = Path('/app/quiz_backend') if os.getenv('MQ_DEMO_DEVELOPMENT') == '1' else None
    return supervise(command, stop, reload_path)


if __name__ == '__main__':
    raise SystemExit(main())
