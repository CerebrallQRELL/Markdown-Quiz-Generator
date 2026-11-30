"""Background jobs publish only for the current source version and preserve progress."""

# Use replace from dataclasses.
from dataclasses import replace
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Use Event from threading.
from threading import Event
# Load time.
import time
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch

# Use QuizAPI from quiz_backend.api.
from quiz_backend.api import QuizAPI
# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use load_records from quiz_backend.notes.storage.
from quiz_backend.notes.storage import load_records
# Use generation_hash from quiz_backend.quiz.code_quiz.
from quiz_backend.quiz.code_quiz import generation_hash
# Use RegenerationQueue, cached_code from quiz_backend.quiz.regeneration.
from quiz_backend.quiz.regeneration import RegenerationQueue, cached_code


# Define Regeneration Tests.
class RegenerationTests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        # Use TemporaryDirectory() to obtain directory.
        directory = TemporaryDirectory()
        # Register directory cleanup for test cleanup.
        self.addCleanup(directory.cleanup)
        # Resolve the path for root.
        self.root = Path(directory.name)
        # Use RegenerationQueue(max_jobs=2, workers=1) to obtain queue.
        self.queue = RegenerationQueue(max_jobs=2, workers=1)
        # Use self.make_api('first') to obtain api.
        self.api = self.make_api("first")

    # Make api.
    def make_api(self, name):
        # Set vault from self.root / name.
        vault = self.root / name
        # Call vault.mkdir().
        vault.mkdir(exist_ok=True)
        # Use Settings(…) to obtain settings.
        settings = Settings(
            vault_path=str(vault),  # Supply vault_path.
            data_path=str(self.root / (name + "-data")),  # Supply data_path.
            ollama_model="server-model",  # Supply ollama_model.
        )
        # Return QuizAPI(QuizBackend(settings), regeneration=self.queue).
        return QuizAPI(QuizBackend(settings), regeneration=self.queue)

    # Edit note.
    def edit_note(self, api, note):
        # Set path from Path(api.backend.settings.vault_path) / 'Lesson.md'.
        path = Path(api.backend.settings.vault_path) / "Lesson.md"
        # Keep api.lock active for this block.
        with api.lock:
            # Write note to path.
            path.write_text(note, encoding="utf-8")
            # Rescan on api backend.
            api.backend.rescan(regenerate_changed=False)

    # Wait for state.
    def wait_for_state(self, api, **expected):
        # Set deadline from time.monotonic() + 4.
        deadline = time.monotonic() + 4
        # Repeat while time.monotonic() < deadline.
        while time.monotonic() < deadline:
            # Use api.dispatch('GET', '/sync/status', {}) to obtain status.
            status = api.dispatch("GET", "/sync/status", {})
            # Take this branch when all((status[name] == count for name, count in expected.items())).
            if all(status[name] == count for name, count in expected.items()):
                # Finish this operation early.
                return
            # Call time.sleep with 0.01.
            time.sleep(0.01)
        # Call fail with f'Generation status did not reach {expected}: {status}'.
        self.fail(f"Generation status did not reach {expected}: {status}")

    # Verify that newer edit discards inflight result without blocking vault.
    def test_newer_edit_discards_inflight_result_without_blocking_vault(self):
        # Call edit_note with api.
        self.edit_note(self.api, "#quiz\nphotosynthesis:: Older content")
        # Prepare (started, cancel, changed, finish) for this operation.
        started, cancel, changed, finish = Event(), Event(), Event(), Event()
        # Register cancel set for test cleanup.
        self.addCleanup(cancel.set)
        # Register finish set for test cleanup.
        self.addCleanup(finish.set)
        # Set self.api.backend.settings.ollama_model to 'session-model'.
        self.api.backend.settings.ollama_model = "session-model"
        # Set self.api.backend.settings.generation_provider to 'api'.
        self.api.backend.settings.generation_provider = "api"
        # Set self.api.backend.settings.api_key to 'not-for-background'.
        self.api.backend.settings.api_key = "not-for-background"
        # Prepare received for this operation.
        received = []

        # Generate.
        def generate(record, settings):
            # Append (settings.ollama_model, hasattr(settings, 'api_key')) to received.
            received.append((settings.ollama_model, hasattr(settings, "api_key")))
            # Take this branch when record['definition'] == 'Older content'.
            if record["definition"] == "Older content":
                # Set on started.
                started.set()
                # Enforce the following requirement: Test did not release the old job.
                if not cancel.wait(4):
                    # Report Runtime Error.
                    raise RuntimeError("Test did not release the old job.")
                # Return ['old 1', 'old 2', 'old 3'].
                return ["old 1", "old 2", "old 3"]
            # Set on changed.
            changed.set()
            # Enforce the following requirement: Test did not release the new job.
            if not finish.wait(4):
                # Report Runtime Error.
                raise RuntimeError("Test did not release the new job.")
            # Return ['new 1', 'new 2', 'new 3'].
            return ["new 1", "new 2", "new 3"]

        # Keep patch(…) active for this block.
        with patch(
            "quiz_backend.quiz.regeneration.generate_wrong_answers",
            side_effect=generate,  # Supply side_effect.
        ) as worker:
            # Verify self.queue.submit(self.api) matches 1.
            self.assertEqual(self.queue.submit(self.api), 1)
            # Call assertTrue with started.wait(4).
            self.assertTrue(started.wait(4))
            # Call assertTrue with self.api.lock.acquire(timeout=1).
            self.assertTrue(self.api.lock.acquire(timeout=1))
            # Release on api lock.
            self.api.lock.release()
            # Verify self.queue.submit(self.api) matches 0.
            self.assertEqual(self.queue.submit(self.api), 0)
            # Call edit_note with api.
            self.edit_note(self.api, "#quiz\nphotosynthesis:: Newer content")
            # Keep self.api.lock active for this block.
            with self.api.lock:
                # Set self.api.backend.terms[0]['mastery'] to 4.
                self.api.backend.terms[0]["mastery"] = 4
            # Verify self.queue.submit(self.api) matches 1.
            self.assertEqual(self.queue.submit(self.api), 1)
            # Set on cancel.
            cancel.set()
            # Call assertTrue with changed.wait(4).
            self.assertTrue(changed.wait(4))
            # Verify self.api.backend.terms[0]['wrong_answers'] matches [].
            self.assertEqual(self.api.backend.terms[0]["wrong_answers"], [])
            # Set on finish.
            finish.set()
            # Call wait_for_state with api.
            self.wait_for_state(self.api, ready=1, pending=0)
            # Verify worker.call_count matches 2.
            self.assertEqual(worker.call_count, 2)

        # Use load_records(self.api.backend.settings.data_path, 'term') to obtain (row,).
        (row,) = load_records(self.api.backend.settings.data_path, "term")
        # Verify row['wrong_answers'] matches ['new 1', 'new 2', 'new 3'].
        self.assertEqual(row["wrong_answers"], ["new 1", "new 2", "new 3"])
        # Verify row['mastery'] matches 4.
        self.assertEqual(row["mastery"], 4)
        # Verify received matches [('server-model', False), ('server-model', False)].
        self.assertEqual(received, [("server-model", False), ("server-model", False)])

    # Verify that same version failure persists and can be retried.
    def test_same_version_failure_persists_and_can_be_retried(self):
        # Call edit_note with api.
        self.edit_note(self.api, "#quiz\nphotosynthesis:: Study definition")
        # Keep patch(…) active for this block.
        with patch(
            "quiz_backend.quiz.regeneration.generate_wrong_answers",
            side_effect=RuntimeError("Ollama unavailable"),  # Supply side_effect.
        ):
            # Verify self.queue.submit(self.api) matches 1.
            self.assertEqual(self.queue.submit(self.api), 1)
            # Call wait_for_state with api.
            self.wait_for_state(self.api, failed=1, pending=0)

        # Use self.make_api('first') to obtain reopened.
        reopened = self.make_api("first")
        # Verify reopened.dispatch('GET', '/sync/status', {}) matches dict(pending=0, failed=1, ready=0, waiting=0).
        self.assertEqual(
            reopened.dispatch("GET", "/sync/status", {}),  # Complete the inputs for self.assertEqual.
            dict(pending=0, failed=1, ready=0, waiting=0),  # Supply pending, failed, ready, waiting.
        )
        # Verify self.queue.submit(reopened) matches 0.
        self.assertEqual(self.queue.submit(reopened), 0)
        # Keep patch(…) active for this block.
        with patch(
            "quiz_backend.quiz.regeneration.generate_wrong_answers",
            return_value=["one", "two", "three"],  # Supply return_value.
        ):
            # Verify reopened.dispatch('POST', '/sync/retry', {}) matches {'queued': 1}.
            self.assertEqual(
                reopened.dispatch("POST", "/sync/retry", {}), {"queued": 1}  # Supply queued.
            )
            # Call wait_for_state with reopened.
            self.wait_for_state(reopened, ready=1, failed=0)

    # Verify that shared capacity defers excess vault without losing work.
    def test_shared_capacity_defers_excess_vault_without_losing_work(self):
        # Use RegenerationQueue(max_jobs=1, workers=1) to obtain queue.
        self.queue = RegenerationQueue(max_jobs=1, workers=1)
        # Use self.make_api('first') to obtain first.
        first = self.make_api("first")
        # Use self.make_api('second') to obtain other.
        other = self.make_api("second")
        # Call edit_note with first.
        self.edit_note(first, "#quiz\nfirst:: One definition")
        # Call edit_note with other.
        self.edit_note(other, "#quiz\nsecond:: Another definition")
        # Prepare (started, finish) for this operation.
        started, finish = Event(), Event()
        # Register finish set for test cleanup.
        self.addCleanup(finish.set)

        # Generate.
        def generate(row, _settings):
            # Take this branch when row['term'] == 'first'.
            if row["term"] == "first":
                # Set on started.
                started.set()
                # Enforce the following requirement: Test did not release the first job.
                if not finish.wait(4):
                    # Report Runtime Error.
                    raise RuntimeError("Test did not release the first job.")
            # Return ['one', 'two', 'three'].
            return ["one", "two", "three"]

        # Keep patch(…) active for this block.
        with patch(
            "quiz_backend.quiz.regeneration.generate_wrong_answers",
            side_effect=generate,  # Supply side_effect.
        ) as worker:
            # Verify self.queue.submit(first) matches 1.
            self.assertEqual(self.queue.submit(first), 1)
            # Call assertTrue with started.wait(4).
            self.assertTrue(started.wait(4))
            # Verify self.queue.submit(other) matches 0.
            self.assertEqual(self.queue.submit(other), 0)
            # Verify other.dispatch('GET', '/sync/status', {})['pending'] matches 1.
            self.assertEqual(other.dispatch("GET", "/sync/status", {})["pending"], 1)
            # Set on finish.
            finish.set()
            # Call wait_for_state with other.
            self.wait_for_state(other, ready=1)
            # Verify worker.call_count matches 2.
            self.assertEqual(worker.call_count, 2)

    # Verify that code cache binds source model policy and output.
    def test_code_cache_binds_source_model_policy_and_output(self):
        # Call edit_note with api.
        self.edit_note(self.api, "#quiz\n```python\nprint(1)\n```\n")
        # Set script to 'print(2)'.
        script = "print(2)"

        # Generate.
        def generate(row, _settings, difficulty):
            # Call row.update().
            row.update(
                generated_code=script,  # Supply generated_code.
                blank_code="print(<BLANK>)",  # Supply blank_code.
                answer="2",  # Supply answer.
                expected_output="2\n",  # Supply expected_output.
                generation_hash=generation_hash(script),  # Supply generation_hash.
                difficulty=difficulty,  # Supply difficulty.
                previous_generation_hashes=[],  # Supply previous_generation_hashes.
            )

        # Keep patch(…) active for this block.
        with patch(
            "quiz_backend.quiz.regeneration.generate_code_quiz", side_effect=generate  # Supply side_effect.
        ):
            # Verify self.queue.submit(self.api) matches 1.
            self.assertEqual(self.queue.submit(self.api), 1)
            # Call wait_for_state with api.
            self.wait_for_state(self.api, ready=1)
        # Use load_records(self.api.backend.settings.data_path, 'code') to obtain (row,).
        (row,) = load_records(self.api.backend.settings.data_path, "code")
        # Use self.api.regeneration_settings() to obtain settings.
        settings = self.api.regeneration_settings()
        # Verify cached_code(row, settings, 'medium') matches script.
        self.assertEqual(cached_code(row, settings, "medium"), script)
        # Call assertIsNone with cached_code(row, replace(settings, ollama_model='replacement'), 'medium').
        self.assertIsNone(
            cached_code(row, replace(settings, ollama_model="replacement"), "medium")  # Supply ollama_model.
        )
        # Call assertIsNone with cached_code(row, settings, 'hard').
        self.assertIsNone(cached_code(row, settings, "hard"))
        # Call assertIsNone with cached_code(dict(row, code_hash='new-revision'), settings, 'medium').
        self.assertIsNone(
            cached_code(dict(row, code_hash="new-revision"), settings, "medium")  # Supply code_hash.
        )
        # Call assertIsNone with cached_code(dict(row, expected_output=''), settings, 'medium').
        self.assertIsNone(
            cached_code(dict(row, expected_output=""), settings, "medium")  # Supply expected_output.
        )
        # This is deliberately a change the legacy normalization hash ignores.
        self.assertIsNone(
            cached_code(dict(row, generated_code=script + "  "), settings, "medium")  # Supply generated_code.
        )

    # Verify that tag only and normalized definition edits keep ready cache.
    def test_tag_only_and_normalized_definition_edits_keep_ready_cache(self):
        # Call edit_note with api.
        self.edit_note(self.api, "#quiz #Biology\nphotosynthesis:: Study definition")
        # Keep patch(…) active for this block.
        with patch(
            "quiz_backend.quiz.regeneration.generate_wrong_answers",
            return_value=["one", "two", "three"],  # Supply return_value.
        ):
            # Verify self.queue.submit(self.api) matches 1.
            self.assertEqual(self.queue.submit(self.api), 1)
            # Call wait_for_state with api.
            self.wait_for_state(self.api, ready=1)
        # Call edit_note with api.
        self.edit_note(self.api, "#quiz #REVIEW\nphotosynthesis:: **Study definition**")
        # Verify self.queue.submit(self.api) matches 0.
        self.assertEqual(self.queue.submit(self.api), 0)
        # Verify self.api.dispatch('GET', '/sync/status', {}) matches dict(pending=0, failed=0, ready=1, waiting=0).
        self.assertEqual(
            self.api.dispatch("GET", "/sync/status", {}),  # Complete the inputs for self.assertEqual.
            dict(pending=0, failed=0, ready=1, waiting=0),  # Supply pending, failed, ready, waiting.
        )

    # Verify that sync requests queue generation only when enabled.
    def test_sync_requests_queue_generation_only_when_enabled(self):
        # Set path from Path(self.api.backend.settings.vault_path) / 'Lesson.md'.
        path = Path(self.api.backend.settings.vault_path) / "Lesson.md"
        # Write the text to path.
        path.write_text("#quiz\nphotosynthesis:: Study definition", encoding="utf-8")
        # Keep patch(…) active for this block.
        with patch(
            "quiz_backend.quiz.regeneration.generate_wrong_answers",
            return_value=["one", "two", "three"],  # Supply return_value.
        ) as worker:
            # Call assertTrue with self.api.dispatch('POST', '/sync', {})['ok'].
            self.assertTrue(self.api.dispatch("POST", "/sync", {})["ok"])
            # Verify self.api.dispatch('GET', '/sync/status', {})['waiting'] matches 1.
            self.assertEqual(self.api.dispatch("GET", "/sync/status", {})["waiting"], 1)
            # Confirm worker received no calls.
            worker.assert_not_called()
            # Write the text to path.
            path.write_text(
                "#quiz\nphotosynthesis:: Changed study definition", encoding="utf-8"  # Supply encoding.
            )
            # Call assertTrue with the values of self, path.
            self.assertTrue(
                self.api.dispatch(  # Complete the inputs for self.assertTrue.
                    "POST", "/sync/file", {"source_file": path.name, "content": path.read_text(), "regenerate": True}  # Supply source_file, regenerate.
                )["ok"]  # Complete the inputs for self.assertTrue.
            )
            # Call wait_for_state with api.
            self.wait_for_state(self.api, ready=1)
            # Call worker.assert_called_once().
            worker.assert_called_once()

    # Verify that scoped sync only queues changed material.
    def test_scoped_sync_only_queues_changed_material(self):
        # Resolve the path for vault.
        vault = Path(self.api.backend.settings.vault_path)
        # Set other from vault / 'Other.md'.
        other = vault / "Other.md"
        # Write the text to other.
        other.write_text("#quiz\nother:: Unrelated content", encoding="utf-8")
        # Call edit_note with api.
        self.edit_note(self.api, "#quiz #original\nlesson:: Definition")
        # Set lesson from vault / 'Lesson.md'.
        lesson = vault / "Lesson.md"
        # Keep patch.object(self.queue, 'submit', wraps=self.queue.submit), patch(…) active for this block.
        with (
            patch.object(self.queue, "submit", wraps=self.queue.submit) as submit,  # Supply wraps.
            patch(
                "quiz_backend.quiz.regeneration.generate_wrong_answers",
                return_value=["one", "two", "three"],  # Supply return_value.
            ) as worker,
        ):
            # Write the text to lesson.
            lesson.write_text(
                "#quiz #updated\nlesson:: **Definition**", encoding="utf-8"  # Supply encoding.
            )
            # Call self.api.dispatch with 'POST'.
            self.api.dispatch(
                "POST", "/sync/file", {"source_file": lesson.name, "content": lesson.read_text(), "regenerate": True}  # Supply source_file, regenerate.
            )
            # Confirm submit received no calls.
            submit.assert_not_called()

            # Write the text to lesson.
            lesson.write_text(
                "#quiz #updated\nlesson:: Changed definition", encoding="utf-8"  # Supply encoding.
            )
            # Call self.api.dispatch with 'POST'.
            self.api.dispatch(
                "POST", "/sync/file", {"source_file": lesson.name, "content": lesson.read_text(), "regenerate": True}  # Supply source_file, regenerate.
            )
            # Call wait_for_state with api.
            self.wait_for_state(self.api, ready=1, pending=0, waiting=1)
            # Call worker.assert_called_once().
            worker.assert_called_once()
            # Verify worker.call_args.args[0]['term'] matches 'lesson'.
            self.assertEqual(worker.call_args.args[0]["term"], "lesson")

    # Verify that failed save keeps previous progress and generation state.
    def test_failed_save_keeps_previous_progress_and_generation_state(self):
        # Call edit_note with api.
        self.edit_note(self.api, "#quiz\nphotosynthesis:: Study definition")
        # Set row from self.api.backend.terms[0].
        row = self.api.backend.terms[0]
        # Use row.copy() to obtain previous.
        previous = row.copy()
        # Prepare generated for this operation.
        generated = {"wrong_answers": ["one", "two", "three"]}
        # Keep patch.object(self.api.backend, 'save', side_effect=OSError('disk full')) active for this block.
        with patch.object(self.api.backend, "save", side_effect=OSError("disk full")):
            # Keep self.assertRaises(OSError) active for this block.
            with self.assertRaises(OSError):
                # Call self.api.backend.publish_generation with 'term'.
                self.api.backend.publish_generation("term", row, "version", generated)
        # Verify row matches previous.
        self.assertEqual(row, previous)
