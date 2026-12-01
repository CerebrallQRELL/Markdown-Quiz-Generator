"""Keep persisted quiz snapshots tied to the source revision they describe."""

# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch

from quiz_backend.quiz.distractors import store_answers
from quiz_backend.api import QuizAPI
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use QuizEngine from quiz_backend.quiz.engine.
from quiz_backend.quiz.engine import QuizEngine
# Use RunResult from quiz_backend.services.sandbox.
from quiz_backend.services.sandbox import RunResult


# Define Session Freshness Tests.
class SessionFreshnessTests(unittest.TestCase):
    # Set NOTE to the supplied text.
    NOTE = "#quiz #Study\nOne:: First\nTwo:: Second\nThree:: Third\nFour:: Fourth\n"

    # Prepare isolated state for each test.
    def setUp(self):
        self.enterContext(patch('quiz_backend.quiz.term_quiz.request_json',
                                return_value={'verdict': 'pass', 'wrong_answers': ['Alternative A', 'Alternative B', 'Alternative C']}))
        # Use TemporaryDirectory() to obtain temporary.
        temporary = TemporaryDirectory()
        # Register temporary cleanup for test cleanup.
        self.addCleanup(temporary.cleanup)
        # Resolve the path for root.
        root = Path(temporary.name)
        # Set note from root / 'lesson.md'.
        self.note = root / "lesson.md"
        # Write NOTE to note.
        self.note.write_text(self.NOTE, encoding="utf-8")
        # Use Settings(vault_path=str(root), data_path=str(root / 'data')) to obtain settings.
        self.settings = Settings(vault_path=str(root), data_path=str(root / "data"))
        # Use QuizBackend(self.settings) to obtain backend.
        self.backend = QuizBackend(self.settings)
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Use QuizEngine(self.backend) to obtain engine.
        self.engine = QuizEngine(self.backend)

    # Start.
    def start(self):
        # Use next((row['source_id'] for row in self.backend.terms if row['term'] == 'One')) to obtain source_id.
        source_id = next(
            row["source_id"] for row in self.backend.terms if row["term"] == "One"  # Complete the inputs for source_id.
        )
        # Return self.engine.start(…).
        return self.engine.start(
            dict(direction="reverse", question_ids=[source_id], length=1)  # Supply direction, question_ids, length.
        )

    # Answer request.
    def answer_request(self, state, *, correct):
        # Set question from state['question'].
        question = state["question"]
        # Use next(…) to obtain choice.
        choice = next(
            answer  # Complete the inputs for choice.
            for answer in question["answers"]  # Complete the inputs for choice.
            if (answer["text"] == "One") == correct  # Complete the inputs for choice.
        )
        # Return dict(…).
        return dict(
            session_id=state["session_id"],  # Supply session_id.
            question_id=question["question_id"],  # Supply question_id.
            answer_id=choice["id"],  # Supply answer_id.
            request_id="attempt",  # Supply request_id.
        )

    # Resume after restart.
    def resume_after_restart(self, state):
        # Use QuizBackend(self.settings) to obtain backend.
        self.backend = QuizBackend(self.settings)
        # Use QuizEngine(self.backend) to obtain engine.
        self.engine = QuizEngine(self.backend)
        # Return self.engine.operate('resume', dict(session_id=state['session_id'])).
        return self.engine.operate("resume", dict(session_id=state["session_id"]))

    def test_resume_replaces_escaped_json_choices_from_an_existing_session(self):
        row = next(row for row in self.backend.terms if row["term"] == "One")
        store_answers(row, False, ["Old A", "Old B", "Old C"])
        state = self.engine.start(dict(direction="forward", question_ids=[row["source_id"]], length=1))
        question = self.engine.sessions[state["session_id"]]["question"]
        wrong_index = next(index for index in range(4) if index != question["correct_index"])
        malformed = r'{\"One\": {\"definition\": \"Old answer\"}}'
        question["choices"][wrong_index] = malformed
        question["answers"][wrong_index]["text"] = malformed
        row["wrong_answers"][0] = malformed
        self.backend.save("term")
        self.engine.save()

        valid = ["Fresh A", "Fresh B", "Fresh C"]
        with patch("quiz_backend.quiz.term_quiz.generate_wrong_answers", return_value=valid) as generate:
            refreshed = self.resume_after_restart(state)
        generate.assert_called_once()
        self.assertEqual(refreshed["index"], state["index"])
        self.assertNotEqual(refreshed["question"]["question_id"], state["question"]["question_id"])
        self.assertCountEqual([answer["text"] for answer in refreshed["question"]["answers"]], ["First", *valid])

    # Verify that resume rebuilds changed term and expires its previous response.
    def test_resume_rebuilds_changed_term_and_expires_its_previous_response(self):
        # Use self.start() to obtain original.
        original = self.start()
        # Use self.answer_request(original, correct=False) to obtain request.
        request = self.answer_request(original, correct=False)
        # Use self.engine.operate('answer', request) to obtain attempted.
        attempted = self.engine.operate("answer", request)
        # Verify attempted matches self.engine.operate('answer', request).
        self.assertEqual(attempted, self.engine.operate("answer", request))
        # Call self.note.write_text with self.NOTE.replace('First', 'Updated').
        self.note.write_text(self.NOTE.replace("First", "Updated"), encoding="utf-8")

        # Use self.resume_after_restart(original) to obtain refreshed.
        refreshed = self.resume_after_restart(original)

        # Verify refreshed['index'] matches original['index'].
        self.assertEqual(refreshed["index"], original["index"])
        # Call assertNotEqual with refreshed['question']['question_id'].
        self.assertNotEqual(
            refreshed["question"]["question_id"], original["question"]["question_id"]  # Complete the inputs for self.assertNotEqual.
        )
        # Verify refreshed['question']['source_id'] matches original['question']['source_id'].
        self.assertEqual(
            refreshed["question"]["source_id"], original["question"]["source_id"]  # Complete the inputs for self.assertEqual.
        )
        # Call assertTrue with refreshed['question']['prompt'].endswith('\nUpdated').
        self.assertTrue(refreshed["question"]["prompt"].endswith("\nUpdated"))
        # Verify refreshed['question']['attempts'] matches [].
        self.assertEqual(refreshed["question"]["attempts"], [])
        # Verify refreshed['progress']['answered'] matches 0.
        self.assertEqual(refreshed["progress"]["answered"], 0)
        # Keep self.assertRaisesRegex(ValueError, 'no longer current') active for this block.
        with self.assertRaisesRegex(ValueError, "no longer current"):
            # Call self.engine.operate with 'answer'.
            self.engine.operate("answer", request)
        # Verify refreshed matches self.resume_after_restart(original).
        self.assertEqual(refreshed, self.resume_after_restart(original))

    # Verify that resume after deletion completes without recording a mistake.
    def test_resume_after_deletion_completes_without_recording_a_mistake(self):
        # Use self.start() to obtain original.
        original = self.start()
        # Unlink note.
        self.note.unlink()

        # Use self.resume_after_restart(original) to obtain resumed.
        resumed = self.resume_after_restart(original)

        # Verify resumed entry for 'complete'.
        self.assertTrue(resumed["complete"])
        # Check Is None for resumed entry for 'question'.
        self.assertIsNone(resumed["question"])
        # Verify resumed['progress']['answered'] matches 0.
        self.assertEqual(resumed["progress"]["answered"], 0)
        # Verify self.backend.terms[0]['history'] matches [].
        self.assertEqual(self.backend.terms[0]["history"], [])

    # Verify that resume retains completed progress when source changes.
    def test_resume_retains_completed_progress_when_source_changes(self):
        # Use self.start() to obtain original.
        original = self.start()
        # Call self.engine.operate with 'answer'.
        self.engine.operate("answer", self.answer_request(original, correct=True))
        # Call self.note.write_text with self.NOTE.replace('First', 'Updated').
        self.note.write_text(self.NOTE.replace("First", "Updated"), encoding="utf-8")

        # Use self.resume_after_restart(original) to obtain resumed.
        resumed = self.resume_after_restart(original)

        # Verify resumed entry for 'complete'.
        self.assertTrue(resumed["complete"])
        # Check Is None for resumed entry for 'question'.
        self.assertIsNone(resumed["question"])
        # Verify resumed['progress']['correct'] matches 1.
        self.assertEqual(resumed["progress"]["correct"], 1)
        # Verify self.backend.terms[0]['correct_count'] matches 1.
        self.assertEqual(self.backend.terms[0]["correct_count"], 1)

    # Verify that resume with an unreadable note can be retried.
    def test_resume_with_an_unreadable_note_can_be_retried(self):
        # Use self.start() to obtain original.
        original = self.start()
        # Write b'\xff' to note.
        self.note.write_bytes(b"\xff")

        # Use self.resume_after_restart(original) to obtain resumed.
        resumed = self.resume_after_restart(original)

        # Check Is None for resumed entry for 'question'.
        self.assertIsNone(resumed["question"])
        # Call assertFalse with resumed['complete'].
        self.assertFalse(resumed["complete"])
        # Call assertIn with 'read'.
        self.assertIn("read", resumed["preparation_error"])
        # Write NOTE to note.
        self.note.write_text(self.NOTE, encoding="utf-8")
        # Use self.engine.operate('retry', dict(session_id=original['session_id'])) to obtain retried.
        retried = self.engine.operate("retry", dict(session_id=original["session_id"]))
        # Check Is Not None for retried entry for 'question'.
        self.assertIsNotNone(retried["question"])
        # Verify retried['progress']['answered'] matches 0.
        self.assertEqual(retried["progress"]["answered"], 0)

    # Verify that tag or format edits keep the existing question.
    def test_tag_or_format_edits_keep_the_existing_question(self):
        # Use self.start() to obtain original.
        original = self.start()
        # Call self.note.write_text with self.NOTE.replace('#Study', '#Review').replace('First', '**First**').
        self.note.write_text(
            self.NOTE.replace("#Study", "#Review").replace("First", "**First**"),  # Complete the inputs for self.note.write_text.
            encoding="utf-8",  # Supply encoding.
        )

        # Use self.resume_after_restart(original) to obtain resumed.
        resumed = self.resume_after_restart(original)

        # Verify resumed['question'] matches original['question'].
        self.assertEqual(resumed["question"], original["question"])

    # Verify that skip after an edit does not record an attempt against changed material.
    def test_skip_after_an_edit_does_not_record_an_attempt_against_changed_material(
        self,
    ):
        # Use self.start() to obtain original.
        original = self.start()
        # Call self.note.write_text with self.NOTE.replace('First', 'Updated').
        self.note.write_text(self.NOTE.replace("First", "Updated"), encoding="utf-8")

        # Use self.engine.operate('skip', dict(session_id=original['session_id'])) to obtain skipped.
        skipped = self.engine.operate("skip", dict(session_id=original["session_id"]))

        # Verify skipped entry for 'complete'.
        self.assertTrue(skipped["complete"])
        # Verify skipped['progress']['answered'] matches 0.
        self.assertEqual(skipped["progress"]["answered"], 0)
        # Verify self.backend.terms[0]['history'] matches [].
        self.assertEqual(self.backend.terms[0]["history"], [])

    def test_file_event_updates_filters_and_replaces_only_changed_question(self):
        """Drive the same endpoints as the plugin after a saved tag or code edit."""
        api = QuizAPI(self.backend)
        self.note.write_text("#quiz #Study\nOne:: First\n```python\nprint(1)\n```", encoding="utf-8")
        self.backend.rescan(regenerate_changed=False)
        event = {"source_file": self.note.name, "regenerate": True}
        with patch.object(api.regeneration, "submit") as queue, patch(
            "quiz_backend.quiz.questions.run_in_sandbox", return_value=RunResult(stdout="example\n", exit_code=0)
        ):
            state = api.dispatch("POST", "/quiz/start", {"quiz_type": "coding", "length": 1})
            original = state["question"]
            self.note.write_text(self.note.read_text().replace("#Study", "#Study #New"), encoding="utf-8")
            self.assertEqual(api.dispatch("POST", "/sync/file", {**event, "content": self.note.read_text()})["stale_questions"], [])
            catalog = api.dispatch("POST", "/quiz/catalog", {"quiz_type": "coding"})
            self.assertIn("New", catalog["tags"])
            queue.assert_not_called()
            self.note.write_text(self.note.read_text().replace("print(1)", "print(2)"), encoding="utf-8")
            self.assertEqual(api.dispatch("POST", "/sync/file", {**event, "content": self.note.read_text()})["stale_questions"], [original["question_id"]])
            queue.assert_called_once()
            refreshed = api.dispatch("POST", "/quiz/resume", {"session_id": state["session_id"]})
            self.assertNotEqual(refreshed["question"]["question_id"], original["question_id"])
            self.assertEqual(refreshed["question"]["source_id"], next(row["source_id"] for row in self.backend.codes if row["active"]))
            self.assertEqual(refreshed["index"], state["index"])
            self.assertEqual(refreshed["progress"]["answered"], 0)

    # Verify that resume uses remaining coding source when a block identity changes.
    def test_resume_uses_remaining_coding_source_when_a_block_identity_changes(self):
        # Set code to the supplied text.
        code = "#quiz\n```py\nprint(111)\n```\n```py\nprint(222)\n```\n"
        # Write code to note.
        self.note.write_text(code, encoding="utf-8")
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Keep patch(…) active for this block.
        with patch(
            "quiz_backend.quiz.questions.run_in_sandbox",
            return_value=RunResult(stdout="example\n", exit_code=0),  # Supply return_value, stdout, exit_code.
        ):
            # Use self.engine.start(dict(quiz_type='coding', direction='source', length=2)) to obtain original.
            original = self.engine.start(
                dict(quiz_type="coding", direction="source", length=2)  # Supply quiz_type, direction, length.
            )
            # Set remaining_source_id from self.backend.codes[1]['source_id'].
            remaining_source_id = self.backend.codes[1]["source_id"]
            # Call self.note.write_text with code.replace('111', '333').
            self.note.write_text(code.replace("111", "333"), encoding="utf-8")

            # Use self.resume_after_restart(original) to obtain resumed.
            resumed = self.resume_after_restart(original)

        # Verify resumed['question']['source_id'] matches remaining_source_id.
        self.assertEqual(resumed["question"]["source_id"], remaining_source_id)
        # Verify resumed['progress']['answered'] matches 0.
        self.assertEqual(resumed["progress"]["answered"], 0)
