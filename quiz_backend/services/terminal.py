"""Bounded, short-lived interactive Python runs in the existing Docker sandbox."""
import threading
import time
import uuid

from .runner_transport import runner_request
from .sandbox import MAX_STREAM_BYTES, run_in_sandbox

_jobs = {}
_lock = threading.Lock()


class Terminal:
    def __init__(self):
        self.condition = threading.Condition()
        self.marker = ("__input_" + uuid.uuid4().hex + "__").encode()
        self.waiting = False
        self.result = None
        self.error = ""
        self.stdout = ""
        self.line = None
        self.sequence = 0
        self.created = time.monotonic()
        self.finished = None

    def observe(self, output):
        with self.condition:
            if not self.waiting and output.endswith(self.marker):
                del output[-len(self.marker):]
                self.stdout = output.decode("utf8", "replace")
                self.waiting = True
                self.sequence += 1
                self.condition.notify_all()

    def progress(self, pipe):
        with self.condition:
            if self.line is not None:
                pipe.write((self.line + "\n").encode())
                pipe.flush()
                self.line = None

    def execute(self, code, settings, owner):
        try:
            self.result = run_in_sandbox(code, settings, job_owner=owner, terminal=self)
        except (RuntimeError, OSError) as exc:
            self.error = str(exc)
        finally:
            with self.condition:
                self.finished = time.monotonic()
                self.condition.notify_all()

    def exchange(self, sequence, line):
        with self.condition:
            if sequence:
                if sequence != self.sequence or not self.waiting or self.finished:
                    raise ValueError("This terminal prompt has expired. Run the answer again.")
                self.waiting = False
                self.line = line
            if not self.condition.wait_for(lambda: self.waiting or self.finished, timeout=45):
                raise ValueError("The terminal did not respond. Run the answer again.")
            if self.error:
                raise ValueError(self.error)
            if self.finished:
                r = self.result
                detail = "Time limit exceeded." if r.timed_out else "Output limit exceeded." if r.output_limited else r.stderr
                return dict(waiting=False, stdout=r.stdout, stderr=detail, successful=r.successful)
            return dict(waiting=True, stdout=self.stdout, sequence=self.sequence)


def terminal_request(settings, operation, **fields):
    if settings.managed_execution:
        return runner_request(operation, image=settings.sandbox_image, **fields)
    return dispatch(settings, operation, fields)


def dispatch(settings, operation, fields, owner=None):
    with _lock:
        for key, job in list(_jobs.items()):
            if job.finished and time.monotonic() - job.finished > 30:
                del _jobs[key]
        if operation == "terminal_start":
            code = fields["code"]
            if not isinstance(code, str) or len(code.encode()) > 10000 or len(_jobs) >= 16 or sum(not j.finished for j in _jobs.values()) >= 3:
                raise ValueError("Cannot start this terminal. Check the program size or retry shortly.")
            key = uuid.uuid4().hex
            job = _jobs[key] = Terminal()
            threading.Thread(target=job.execute, args=(code, settings, owner), daemon=True).start()
            sequence, line = 0, None
        else:
            key, line, sequence = fields["job"], fields["line"], fields["sequence"]
            if not isinstance(key, str) or key not in _jobs or type(sequence) is not int or sequence < 1:
                raise ValueError("Terminal expired. Run the answer again.")
            if not isinstance(line, str) or "\n" in line or "\r" in line or len(line.encode()) > 4096:
                raise ValueError("Enter one line of up to 4096 bytes.")
            job = _jobs[key]
    reply = job.exchange(sequence, line)
    if not reply["waiting"]:
        with _lock:
            _jobs.pop(key, None)
    return dict(reply, job=key)
