"""Bounded background generation for changes already indexed by a vault."""

# Use OrderedDict from collections.
from collections import OrderedDict
# Use deepcopy from copy.
from copy import deepcopy
# Use dataclass, replace from dataclasses.
from dataclasses import dataclass, replace
# Use Queue from queue.
from queue import Queue
# Load json.
import json
# Load logging.
import logging
# Use Lock, Thread from threading.
from threading import Lock, Thread
# Use TYPE_CHECKING from typing.
from typing import TYPE_CHECKING

# Use Settings from config.
from ..config import Settings
# Use digest from notes.parser.
from ..notes.parser import digest
# Use generate_code_quiz, generation_hash from code_quiz.
from .code_quiz import generate_code_quiz, generation_hash
# Use eligible from selection.
from .selection import eligible
# Use generate_wrong_answers from term_quiz.
from .term_quiz import generate_wrong_answers
from .distractors import DISTRACTOR_FORMAT, cached_answers, context_key, foreign_choices, store_answers

# Take this branch when TYPE_CHECKING.
if TYPE_CHECKING:
    # Use QuizAPI from api.
    from ..api import QuizAPI

# Use logging.getLogger(__name__) to obtain log.
log = logging.getLogger(__name__)
# Set CACHE_POLICY to 1.
CACHE_POLICY = 2
# Prepare CODE_RESULT_FIELDS for this operation.
CODE_RESULT_FIELDS = (
    "generated_code",  # Complete the inputs for CODE_RESULT_FIELDS.
    "blank_code",  # Complete the inputs for CODE_RESULT_FIELDS.
    "answer",  # Complete the inputs for CODE_RESULT_FIELDS.
    "expected_output",  # Complete the inputs for CODE_RESULT_FIELDS.
    "generation_hash",  # Complete the inputs for CODE_RESULT_FIELDS.
    "difficulty",  # Complete the inputs for CODE_RESULT_FIELDS.
    "previous_generation_hashes",  # Complete the inputs for CODE_RESULT_FIELDS.
)


def generation_cache_version(kind: str, record: dict, settings: Settings) -> str:
    """Identify the source content and server-owned settings that produced a cache."""
    # Use record.get('definition_hash' if kind == 'term' else 'code_hash') to obtain source_hash.
    source_hash = record.get("definition_hash" if kind == "term" else "code_hash")
    # Take this branch when not source_hash.
    if not source_hash:
        # Use digest(record['definition' if kind == 'term' else 'original_code']) to obtain source_hash.
        source_hash = digest(
            record["definition" if kind == "term" else "original_code"]  # Complete the inputs for source_hash.
        )
    # Prepare context for this operation.
    context = [
        CACHE_POLICY,  # Complete the inputs for context.
        kind,  # Complete the inputs for context.
        source_hash,  # Complete the inputs for context.
        settings.ollama_url,  # Complete the inputs for context.
        settings.ollama_model,  # Complete the inputs for context.
    ]
    # Take this branch when kind == 'code'.
    if kind == "term":
        context.extend((DISTRACTOR_FORMAT, context_key(record)))
    if kind == "code":
        # Call context.extend with the values of settings.
        context.extend(
            (
                settings.default_code_difficulty,  # Complete the inputs for context.extend.
                settings.sandbox_image,  # Complete the inputs for context.extend.
                settings.python_libraries,  # Complete the inputs for context.extend.
                settings.managed_execution,  # Complete the inputs for context.extend.
                settings.sandbox_timeout,  # Complete the inputs for context.extend.
                settings.sandbox_memory,  # Complete the inputs for context.extend.
                settings.sandbox_cpus,  # Complete the inputs for context.extend.
            )
        )
    # Return digest(json.dumps(context)).
    return digest(json.dumps(context))


def cached_code(record: dict, settings: Settings, difficulty: str) -> str | None:
    """Return prepared code only for the same source, model, and execution settings."""
    # Take this branch when getattr(settings, 'generation_provider', 'ollama') != 'ollama'.
    if getattr(settings, "generation_provider", "ollama") != "ollama":
        # Return None.
        return None
    # Use record.get('generated_code') to obtain code.
    code = record.get("generated_code")
    # Use record.get('expected_output') to obtain output.
    output = record.get("expected_output")
    # Take this branch when the values of isinstance, code, str, output.
    if (
        not isinstance(code, str)
        or not code.strip()
        or not isinstance(output, str)
        or not output.strip()
    ):
        # Return None.
        return None
    # Take this branch when record.get('difficulty') != difficulty or not record.get('generation_version').
    if record.get("difficulty") != difficulty or not record.get("generation_version"):
        # Return None.
        return None
    # Use generation_cache_version(…) to obtain version.
    version = generation_cache_version(
        "code", record, replace(settings, default_code_difficulty=difficulty)  # Supply default_code_difficulty.
    )
    # Take this branch when the values of version, record, generation_hash, code.
    if (
        record["generation_version"] == version
        and record.get("generation_hash") == generation_hash(code)
        and record.get("generation_code_hash") == digest(code)
    ):
        # Return code.
        return code
    # Return None.
    return None


# Cached result.
def _cached_result(kind: str, row: dict):
    if kind == "term":
        try:
            return cached_answers(row)
        except ValueError:
            return None
    return row.get("generation_hash")


# State.
def _state(kind: str, row: dict, version: str) -> str:
    # Use row.get('generation_version') to obtain cached_version.
    cached_version = row.get("generation_version")
    # Take this branch when the values of _cached_result, kind, row, cached_version.
    if (
        _cached_result(kind, row)
        and not row.get("needs_regeneration")
        and cached_version in (None, version)
    ):
        # Keep using valid caches from releases that did not store generation provenance.
        return "ready"
    # Take this branch when row.get('generation_failed_version') == version.
    if row.get("generation_failed_version") == version:
        # Return 'failed'.
        return "failed"
    # Return 'pending'.
    return "pending"


# Eligible rows.
def _eligible_rows(context: "QuizAPI"):
    # Read each (kind, quiz_type) from (('term', 'multiple-choice'), ('code', 'coding')).
    for kind, quiz_type in (("term", "multiple-choice"), ("code", "coding")):
        # Read each row from eligible(context.backend, quiz_type).
        for row in eligible(context.backend, quiz_type):
            # Yield kind, row.
            yield kind, row


# Define Job.
@dataclass
class _Job:
    # Declare the context field.
    context: "QuizAPI"
    # Declare the kind field.
    kind: str
    # Declare the version field.
    version: str
    # Declare the settings field.
    settings: Settings
    # Declare the source field.
    source: dict

    # Key.
    @property
    def key(self) -> tuple:
        # Return (self.context, self.kind, self.source['source_id'], self.version).
        return self.context, self.kind, self.source["source_id"], self.version


class RegenerationQueue:
    """Share a fixed worker pool across vaults without holding their locks during generation."""

    # Initialize the state used by this instance.
    def __init__(self, max_jobs: int = 64, workers: int = 2):
        # Set _max_jobs from max_jobs.
        self._max_jobs = max_jobs
        # Set _worker_count from workers.
        self._worker_count = workers
        # Use Lock() to obtain _lock.
        self._lock = Lock()
        # Use Queue(maxsize=max_jobs) to obtain _queue.
        self._queue: Queue[_Job] = Queue(maxsize=max_jobs)
        # Collect distinct items in _pending.
        self._pending = set()
        # Use OrderedDict() to obtain _deferred.
        self._deferred: OrderedDict[QuizAPI, frozenset[str] | None] = OrderedDict()
        # Set _started to False.
        self._started = False

    def status(self, context: "QuizAPI") -> dict[str, int]:
        """Report counts without returning note contents or generated answers."""
        # Build the mapping for counts.
        counts = dict(pending=0, failed=0, ready=0, waiting=0)
        # Keep context.lock active for this block.
        with context.lock:
            # Use context.regeneration_settings() to obtain settings.
            settings = context.regeneration_settings()
            # Keep _lock active for this block.
            with self._lock:
                # Collect pending from _pending.
                pending = {key for key in self._pending if key[0] is context}
                # Use self._deferred.get(context, frozenset()) to obtain deferred.
                deferred = self._deferred.get(context, frozenset())
            # Read each (kind, row) from _eligible_rows(context).
            for kind, row in _eligible_rows(context):
                # Use generation_cache_version(kind, row, settings) to obtain version.
                version = generation_cache_version(kind, row, settings)
                # Use _state(kind, row, version) to obtain state.
                state = _state(kind, row, version)
                # Take this branch when the values of state, pending, deferred, context.
                if (
                    state == "pending"
                    and (context, kind, row["source_id"], version) not in pending
                    and deferred is not None
                    and row["source_id"] not in deferred
                ):
                    # Set state to 'waiting'.
                    state = "waiting"
                # Update counts entry for state.
                counts[state] += 1
        # Return counts.
        return counts

    def submit(
        self,
        context: "QuizAPI",
        *,
        retry_failed: bool = False,
        source_ids: frozenset[str] | None = None,
    ) -> int:
        """Schedule missing or obsolete results and return the count newly queued."""
        # Set scheduled to 0.
        scheduled = 0
        # Keep context.lock active for this block.
        with context.lock:
            # Use context.regeneration_settings() to obtain settings.
            settings = context.regeneration_settings()
            # Keep _lock active for this block.
            with self._lock:
                # Use self._deferred.pop(context, frozenset()) to obtain deferred.
                deferred = self._deferred.pop(context, frozenset())
            # Take this branch when deferred is None.
            if deferred is None:
                # Set source_ids to None.
                source_ids = None
            # Take this branch when source_ids is not None.
            elif source_ids is not None:
                # Update source ids.
                source_ids |= deferred
            # Read each (kind, row) from _eligible_rows(context).
            for kind, row in _eligible_rows(context):
                # Take this branch when source_ids is not None and row['source_id'] not in source_ids.
                if source_ids is not None and row["source_id"] not in source_ids:
                    # Advance to the next iteration.
                    continue
                # Use generation_cache_version(kind, row, settings) to obtain version.
                version = generation_cache_version(kind, row, settings)
                # Use _state(kind, row, version) to obtain state.
                state = _state(kind, row, version)
                # Take this branch when state == 'ready' or (state == 'failed' and (not retry_failed)).
                if state == "ready" or (state == "failed" and not retry_failed):
                    # Advance to the next iteration.
                    continue
                # Prepare key for this operation.
                key = (context, kind, row["source_id"], version)
                # Keep _lock active for this block.
                with self._lock:
                    # Take this branch when key in self._pending.
                    if key in self._pending:
                        # Advance to the next iteration.
                        continue
                    # Take this branch when len(self._pending) >= self._max_jobs.
                    if len(self._pending) >= self._max_jobs:
                        # Excess rows live in the vault, not in a private in-memory job copy.
                        if len(self._deferred) < self._max_jobs:
                            # Set self._deferred[context] from source_ids.
                            self._deferred[context] = source_ids
                        # Leave this loop.
                        break
                    # The generator gets study fields only. Progress may change before it finishes.
                    keys = ("source_id", "term", "definition", "source_file", "details", "tags",
                            "wrong_answers", "wrong_answers_receipt", "distractor_format") if kind == "term" else (
                        "source_id",  # Complete the inputs for keys.
                        "tags",  # Complete the inputs for keys.
                        "original_code",  # Complete the inputs for keys.
                        "code_hash",  # Complete the inputs for keys.
                        "generation_hash",  # Complete the inputs for keys.
                        "previous_generation_hashes",  # Complete the inputs for keys.
                    )
                    # Collect snapshot from keys.
                    snapshot = {
                        name: deepcopy(row[name]) for name in keys if name in row  # Complete the inputs for snapshot.
                    }
                    # Call self._pending.add with key.
                    self._pending.add(key)
                    self._queue.put_nowait(
                        _Job(context, kind, version, settings, snapshot)  # Complete the inputs for self._queue.put_nowait.
                    )
                    # Update scheduled.
                    scheduled += 1
                    # Start workers.
                    self._start_workers()
        # Return scheduled.
        return scheduled

    # Start workers.
    def _start_workers(self):
        # Take this branch when not self._started.
        if not self._started:
            # Set _started to True.
            self._started = True
            # Read each number from range(self._worker_count).
            for number in range(self._worker_count):
                # Call Thread(target=self._run, name=f'quiz-regeneration-{number + 1}', daemon=True).start().
                Thread(
                    target=self._run,  # Supply target.
                    name=f"quiz-regeneration-{number + 1}",  # Supply name.
                    daemon=True,  # Supply daemon.
                ).start()

    def _latest(self, job: _Job):
        """Find the same source revision and refuse to replace newer cached work."""
        # Use job.context.regeneration_settings() to obtain settings.
        settings = job.context.regeneration_settings()
        # Read each (kind, row) from _eligible_rows(job.context).
        for kind, row in _eligible_rows(job.context):
            # Take this branch when kind == job.kind and row['source_id'] == job.source['source_id'].
            if kind == job.kind and row["source_id"] == job.source["source_id"]:
                # Use generation_cache_version(kind, row, settings) to obtain version.
                version = generation_cache_version(kind, row, settings)
                # Take this branch when version == job.version and _state(kind, row, version) != 'ready'.
                if version == job.version and _state(kind, row, version) != "ready":
                    # Take this branch when _cached_result(kind, row) == _cached_result(kind, job.source).
                    if _cached_result(kind, row) == _cached_result(kind, job.source):
                        # Return row.
                        return row
                # Leave this loop.
                break
        # Return None.
        return None

    # Execute.
    def _execute(self, job: _Job):
        # Keep job.context.lock active for this block.
        with job.context.lock:
            # Take this branch when self._latest(job) is None.
            if self._latest(job) is None:
                return
            blocked = foreign_choices(job.source, job.context.backend.terms) if job.kind == "term" else set()
        # Handle the items during this operation.
        try:
            # Make an independent copy for source.
            source = deepcopy(job.source)
            # Take this branch when job.kind == 'term'.
            if job.kind == "term":
                # Prepare generated for this operation.
                options = {"blocked": blocked} if blocked else {}
                answers = generate_wrong_answers(source, job.settings, **options)
                store_answers(source, False, answers)
                generated = {key: source[key] for key in ("wrong_answers", "wrong_answers_receipt", "distractor_format")}
            else:  # Use the alternative path when the preceding condition does not apply.
                # Call generate_code_quiz with source.
                generate_code_quiz(
                    source, job.settings, job.settings.default_code_difficulty  # Complete the inputs for generate_code_quiz.
                )
                # Collect generated from CODE_RESULT_FIELDS.
                generated = {key: source[key] for key in CODE_RESULT_FIELDS}
                generated.update({key: source[key] for key in ("variation_pool", "test_cases") if key in source})
                # The legacy duplicate hash trims formatting. An execution cache also
                # needs to bind the exact program, including bytes inside literals.
                generated["generation_code_hash"] = digest(generated["generated_code"])
                for entry in generated.get("variation_pool", []):
                    entry["history"] = []  # Background preparation has no learner presentation.
        except (ValueError, RuntimeError, OSError, KeyError, TypeError) as exc:  # Handle (ValueError, RuntimeError, OSError, KeyError, TypeError) from the preceding operation.
            # Call log.warning with 'Background %s generation failed (%s).'.
            log.warning(
                "Background %s generation failed (%s).", job.kind, type(exc).__name__  # Complete the inputs for log.warning.
            )
            # Set generated to None.
            generated = None

        # Keep job.context.lock active for this block.
        with job.context.lock:
            # Interrupted answer writes must be replayed before another writer
            # changes the row protected by the attempt journal.
            job.context.engine.recover_attempt()
            # Use self._latest(job) to obtain row.
            row = self._latest(job)
            # Take this branch when row is not None.
            if row is not None:
                # Call job.context.backend.publish_generation with job.kind.
                if generated and job.kind == "term":
                    try:
                        cached_answers({**row, **generated}, blocked=foreign_choices(row, job.context.backend.terms))
                    except ValueError:
                        log.warning("MC background choices became invalid during generation; discarding result")
                        return
                if generated and row.get("variation_pool"):
                    generated.pop("variation_pool", None)
                job.context.backend.publish_generation(
                    job.kind, row, job.version, generated  # Complete the inputs for job.context.backend.publish_generation.
                )

    # Run.
    def _run(self):
        # Repeat while True.
        while True:
            # Use self._queue.get() to obtain job.
            job = self._queue.get()
            # Handle Exception during this operation.
            try:
                # Call _execute with job.
                self._execute(job)
            except Exception as exc:  # Handle Exception from the preceding operation.
                # Keep the worker available after a write or unexpected provider failure.
                log.error(
                    "Background generation could not publish (%s).", type(exc).__name__  # Complete the inputs for log.error.
                )
                # Keep _lock active for this block.
                with self._lock:
                    # Remove job context from deferred.
                    self._deferred.pop(job.context, None)
            finally:  # Finish cleanup even if the operation raises an exception.
                # Keep _lock active for this block.
                with self._lock:
                    # Remove job key from pending.
                    self._pending.discard(job.key)
                    # Choose deferred based on _deferred.
                    deferred = (
                        self._deferred.popitem(last=False) if self._deferred else None  # Supply last.
                    )
                # Handle Exception during this operation.
                try:
                    # Take this branch when deferred is not None.
                    if deferred is not None:
                        # Set (context, source_ids) from deferred.
                        context, source_ids = deferred
                        # Call submit with context.
                        self.submit(context, source_ids=source_ids)
                except Exception as exc:  # Handle Exception from the preceding operation.
                    # Call log.error with 'Background generation could not resume pending work (%s).'.
                    log.error(
                        "Background generation could not resume pending work (%s).",  # Complete the inputs for log.error.
                        type(exc).__name__,  # Complete the inputs for log.error.
                    )
                finally:  # Finish cleanup even if the operation raises an exception.
                    # Task done on queue.
                    self._queue.task_done()
