"""Execute only in restricted Docker containers; cap output and enforce cleanup."""
# Use dataclass from dataclasses.
from dataclasses import dataclass
# Load logging.
import logging
# Load json.
import json
# Load os.
import os
# Load shutil.
import shutil
# Load subprocess.
import subprocess
# Load threading.
import threading
# Load time.
import time
# Load uuid.
import uuid

# Use runner_request from runner_transport.
from .runner_transport import runner_request


# Set MAX_CODE_BYTES to 100000.
MAX_CODE_BYTES = 100_000
# Set MAX_STREAM_BYTES to 65536.
MAX_STREAM_BYTES = 65536
# Set RUNNER_JOB_LABEL to 'org.markdownquiz.runner'.
RUNNER_JOB_LABEL = 'org.markdownquiz.runner'


def hidden_process_options():
    """Return subprocess options that hide the Docker console on Windows. Other platforms need no extra options."""
    # Return {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}.
    return {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}


@dataclass
class RunResult:
    """Output collected from one program, its exit status and any limit that interrupted execution."""
    # Set stdout to ''.
    stdout: str = ''
    # Set stderr to ''.
    stderr: str = ''
    # Set exit_code from -1.
    exit_code: int = -1
    # Set timed_out to False.
    timed_out: bool = False
    # Set output_limited to False.
    output_limited: bool = False

    @property
    def successful(self):
        """True only when the program exited normally with status zero and stayed within both limits."""
        # Return self.exit_code == 0 and (not self.timed_out) and (not self.output_limited).
        return self.exit_code == 0 and not self.timed_out and not self.output_limited


def check_sandbox_available(settings):
    """Fail before model generation when Docker or the sandbox image is missing."""
    # Take this branch when settings.managed_execution.
    if settings.managed_execution:
        # Use runner_request('health', image=settings.sandbox_image) to obtain response.
        response = runner_request('health', image=settings.sandbox_image)
        # Enforce the following requirement: Invalid health response from the managed execution runner.
        if response.keys() != {'available'} or response['available'] is not True:
            # Report Runtime Error.
            raise RuntimeError('Invalid health response from the managed execution runner.')
        # Finish this operation early.
        return
    # Use shutil.which('docker') to obtain executable.
    executable = shutil.which('docker')
    # Enforce the following requirement: Docker is not installed or is not on PATH.
    if not executable:
        # Report Runtime Error.
        raise RuntimeError('Docker is not installed or is not on PATH.')
    # Handle OSError, subprocess Timeout Expired during this operation.
    try:
        # Use subprocess.run(…) to obtain engine.
        engine = subprocess.run([executable, 'info', '--format', '{{.OSType}}'],
                                capture_output=True, text=True, timeout=15, **hidden_process_options())  # Supply capture_output, text, timeout.
        # Enforce the following requirement: Code quizzes need Docker Desktop running with Linux containers. Docker is currently unavailable; open Docker Desktop and resolve its startup error.
        if engine.returncode or engine.stdout.strip() != 'linux':
            # Report Runtime Error.
            raise RuntimeError('Code quizzes need Docker Desktop running with Linux containers. '
                               'Docker is currently unavailable; open Docker Desktop and resolve its startup error.')
        # Use subprocess.run(…) to obtain image.
        image = subprocess.run([executable, 'image', 'inspect', settings.sandbox_image],
                               capture_output=True, text=True, timeout=15, **hidden_process_options())  # Supply capture_output, text, timeout.
        # Take this branch when image.returncode.
        if image.returncode:
            # Report Runtime Error.
            raise RuntimeError(f'Sandbox image is missing. Run: docker pull {settings.sandbox_image}')
    except (OSError, subprocess.TimeoutExpired) as exc:  # Handle (OSError, subprocess.TimeoutExpired) from the preceding operation.
        # Report Runtime Error.
        raise RuntimeError('Docker did not respond. Check Docker Desktop before starting a code quiz.') from exc


def run_in_sandbox(code, settings, stdin_text="", *, job_owner: str | None = None, terminal=None):
    """Run untrusted source either through the managed runner or through local Docker."""
    # Enforce the following requirement: Program input must be text up to 64 KB.
    if not isinstance(stdin_text, str) or len(stdin_text.encode('utf-8')) > MAX_STREAM_BYTES:
        # Report Value Error.
        raise ValueError("Program input must be text up to 64 KB.")
    # Enforce the following requirement: Code exceeds 100 KB.
    if not isinstance(code, str) or len(code.encode('utf-8')) > MAX_CODE_BYTES:
        # Report Value Error.
        raise ValueError('Code exceeds 100 KB.')
    # Take this branch when settings.managed_execution.
    if settings.managed_execution:
        # Use runner_request(…) to obtain received.
        received = runner_request('run', image=settings.sandbox_image, code=code, stdin=stdin_text)
        # Build the mapping for expected.
        expected = dict(stdout=str, stderr=str, exit_code=int, timed_out=bool, output_limited=bool)
        # Enforce the following requirement: Invalid execution result from the managed runner.
        if received.keys() != expected.keys() or any(type(received[key]) is not kind for key, kind in expected.items()):
            # Report Runtime Error.
            raise RuntimeError('Invalid execution result from the managed runner.')
        # A replacement character may require three bytes for a single undecodable output byte.
        try:
            # Use any(…) to obtain excessive.
            excessive = any(len(received[key].encode('utf-8')) > 3 * MAX_STREAM_BYTES for key in ('stdout', 'stderr'))
        except UnicodeError as exc:  # Handle UnicodeError from the preceding operation.
            # Report Runtime Error.
            raise RuntimeError('Invalid output encoding from the managed runner.') from exc
        # Enforce the following requirement: Managed execution output exceeds the stream limit.
        if excessive:
            # Report Runtime Error.
            raise RuntimeError('Managed execution output exceeds the stream limit.')
        # Return RunResult(**received).
        return RunResult(**received)
    # Take this branch when stdin_text.
    if stdin_text:
        # Python reads its script from the transport pipe. Give the executed program
        # a separate text/binary stdin so input() never consumes the script itself.
        payload = json.dumps([code, stdin_text], ensure_ascii=True)
        # Set code from the values of repr, payload.
        code = ('import io, sys, json\n'
                + '_source, _input = json.loads(' + repr(payload) + ')\n'  # Complete the inputs for code.
                + 'sys.stdin = io.TextIOWrapper(io.BytesIO(_input.encode("utf-8")), encoding="utf-8")\n'  # Complete the inputs for code.
                + 'exec(compile(_source, "<quiz>", "exec"), {"__name__": "__main__"})\n')  # Complete the inputs for code.
    # Use shutil.which('docker') to obtain executable.
    executable = shutil.which('docker')
    # Enforce the following requirement: Docker not installed or not on PATH. Install Docker with Linux containers.
    if not executable:
        # Report Runtime Error.
        raise RuntimeError('Docker not installed or not on PATH. Install Docker with Linux containers.')
    # Set name from 'markdown-quiz-' + uuid.uuid4().hex.
    name = 'markdown-quiz-' + uuid.uuid4().hex
    # Set process to None.
    process = None
    # Prepare threads for this operation.
    threads = []
    # Prepare buffers for this operation.
    buffers = [bytearray(), bytearray()]
    # Use threading.Event() to obtain overflow.
    overflow = threading.Event()

    def command(args):
        """Run a short Docker control command with args. Return its captured output and status, or raise RuntimeError if Docker cannot respond."""
        # Handle OSError, subprocess Timeout Expired during this operation.
        try:
            # Return subprocess.run(…).
            return subprocess.run([executable, *args], capture_output=True, text=True, timeout=15, **hidden_process_options())
        except (OSError, subprocess.TimeoutExpired) as exc:  # Handle (OSError, subprocess.TimeoutExpired) from the preceding operation.
            # Report Runtime Error.
            raise RuntimeError('Docker command failed or timed out. Check the Docker engine.') from exc

    def drain(pipe, buffer):
        """Copy bytes from one container output pipe into its bounded buffer. Signal overflow while continuing to consume excess bytes."""
        # Handle OSError, Value Error during this operation.
        try:
            # Repeat while (chunk := pipe.read(4096)).
            while chunk := pipe.read1(4096):
                # Use max(0, MAX_STREAM_BYTES - len(buffer)) to obtain remaining.
                remaining = max(0, MAX_STREAM_BYTES - len(buffer))
                # Call buffer.extend with chunk[:remaining].
                buffer.extend(chunk[:remaining])
                # Take this branch when len(chunk) > remaining.
                if terminal and buffer is buffers[0]:
                    terminal.observe(buffer)
                if len(chunk) > remaining:
                    # Set on overflow.
                    overflow.set()
        except (OSError, ValueError):  # Handle (OSError, ValueError) from the preceding operation.
            # Leave the current state unchanged.
            pass

    def feed():
        """Send UTF-8 source to the attached container and close its input so Python knows the script is complete."""
        # Handle OSError, Value Error during this operation.
        try:
            # Call process.stdin.write with code.encode('utf-8').
            process.stdin.write(code.encode('utf-8'))
            # Close process stdin.
            process.stdin.close()
        except (OSError, ValueError):  # Handle (OSError, ValueError) from the preceding operation.
            # Leave the current state unchanged.
            pass

    # Handle OSError during this operation.
    try:
        # Choose labels based on job_owner.
        labels = ['--label', f'{RUNNER_JOB_LABEL}={job_owner}'] if job_owner else []
        # Use command(…) to obtain created.
        args = ['-']
        if terminal:
            # Leave the attached pipe available to input() for the entire program.
            bootstrap = ("import builtins\n_original = input\n"
                         "def _read(prompt=''):\n"
                         f"    return _original(str(prompt) + {terminal.marker.decode()!r})\n"
                         "builtins.input = _read\n"
                         f"exec(compile({code!r}, '<quiz>', 'exec'), {{'__name__': '__main__'}})")
            args = ['-c', bootstrap]
            labels += ['--ulimit', f'cpu={max(1, int(settings.sandbox_timeout))}']
        created = command(['create', '-i', '--pull', 'never', '--name', name,
            *labels,  # Complete the inputs for created.
            '--network', 'none', '--read-only', '--cap-drop', 'ALL',  # Complete the inputs for created.
            '--security-opt', 'no-new-privileges:true', '--pids-limit', '32',  # Complete the inputs for created.
            '--memory', settings.sandbox_memory, '--memory-swap', settings.sandbox_memory,  # Complete the inputs for created.
            '--cpus', str(settings.sandbox_cpus), '--user', '10001:10001',  # Complete the inputs for created.
            '--env', 'OPENBLAS_NUM_THREADS=1', '--env', 'OMP_NUM_THREADS=1', '--env', 'MKL_NUM_THREADS=1',  # Complete the inputs for created.
            '--log-driver', 'none', '--tmpfs', '/tmp:rw,noexec,nosuid,nodev,size=8m',  # Complete the inputs for created.
            '--entrypoint', 'python', settings.sandbox_image, '-I', '-B', '-u', *args])  # Complete the inputs for created.
        # Take this branch when created.returncode.
        if created.returncode:
            # Report Runtime Error.
            raise RuntimeError('Cannot create sandbox. Start Docker and pull the configured image. ' + created.stderr[:500])
        # Use subprocess.Popen(…) to obtain process.
        process = subprocess.Popen([executable, 'start', '--attach', '--interactive', name],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **hidden_process_options())  # Supply stdin, stdout, stderr.
        # Collect threads from zip((process.stdout, process.stderr), buffers).
        threads = [threading.Thread(target=drain, args=(pipe, buffer), daemon=True)
                   for pipe, buffer in zip((process.stdout, process.stderr), buffers)]  # Complete the inputs for threads.
        # Append threading.Thread(target=feed, daemon=True) to threads.
        if not terminal:
            threads.append(threading.Thread(target=feed, daemon=True))
        # Read each thread from threads.
        for thread in threads:
            # Start thread.
            thread.start()
        # Set deadline from time.monotonic() + settings.sandbox_timeout.
        deadline = time.monotonic() + settings.sandbox_timeout
        # Set timed_out to False.
        timed_out = False
        # Repeat while process.poll() is None.
        last_tick = time.monotonic()
        while process.poll() is None:
            if terminal:
                now = time.monotonic()
                if terminal.waiting:
                    deadline += now - last_tick
                last_tick = now
                if now - terminal.created > 180:
                    timed_out = True
                    break
                terminal.progress(process.stdin)
            # Take this branch when overflow.is_set().
            if overflow.is_set():
                # Leave this loop.
                break
            # Take this branch when time.monotonic() >= deadline.
            if time.monotonic() >= deadline:
                # Set timed_out to True.
                timed_out = True
                # Leave this loop.
                break
            # Call overflow.wait with 0.02.
            overflow.wait(0.02)
        # Take this branch when timed_out or overflow.is_set().
        if timed_out or overflow.is_set():
            # Call logging.getLogger(__name__).warning with 'Sandbox limit exceeded: %s'.
            logging.getLogger(__name__).warning('Sandbox limit exceeded: %s', name)
            # Return RunResult(…).
            return RunResult(stdout=buffers[0].decode('utf-8', errors='replace'),
                stderr=buffers[1].decode('utf-8', errors='replace'),  # Supply stderr, errors.
                timed_out=timed_out, output_limited=overflow.is_set())  # Supply timed_out, output_limited.
        # Read each thread from threads.
        for thread in threads:
            # Join thread.
            thread.join(timeout=1)
        # Inspect the container, since attach's own exit status can describe a client failure.
        inspected = command(['inspect', '--format', '{{.State.Status}} {{.State.ExitCode}}', name])
        # Use inspected.stdout.strip().split() to obtain state.
        state = inspected.stdout.strip().split()
        # Enforce the following requirement: Docker could not confirm sandbox completion.
        if inspected.returncode or len(state) != 2 or state[0] != 'exited':
            # Report Runtime Error.
            raise RuntimeError('Docker could not confirm sandbox completion.')
        # Return RunResult(…).
        return RunResult(buffers[0].decode('utf-8', errors='replace'),
            buffers[1].decode('utf-8', errors='replace'), int(state[1]), output_limited=overflow.is_set())  # Supply output_limited, errors.
    except OSError as exc:  # Handle OSError from the preceding operation.
        # Report Runtime Error.
        raise RuntimeError(f'Cannot start Docker sandbox: {exc}') from exc
    finally:  # Finish cleanup even if the operation raises an exception.
        # Removing the named container kills the workload, not just the Docker client.
        try:
            # Use command(['rm', '--force', name]) to obtain cleanup.
            cleanup = command(['rm', '--force', name])
            # Take this branch when cleanup.returncode and 'No such container' not in cleanup.stderr.
            if cleanup.returncode and 'No such container' not in cleanup.stderr:
                # Report Runtime Error.
                raise RuntimeError(f'Could not confirm cleanup of {name}. Check Docker.')
        finally:  # Finish cleanup even if the operation raises an exception.
            # Take this branch when process is not None.
            if process is not None:
                # Take this branch when process.poll() is None.
                if process.poll() is None:
                    # Kill process.
                    process.kill()
                # Call process.wait().
                process.wait(timeout=5)
                # Read each thread from threads.
                for thread in threads:
                    # Join thread.
                    thread.join(timeout=1)
                # Read each pipe from (process.stdin, process.stdout, process.stderr).
                for pipe in (process.stdin, process.stdout, process.stderr):
                    # Close pipe.
                    pipe.close()
