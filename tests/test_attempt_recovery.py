"""Inject write failures between progress and session persistence."""

# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch

# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use write_json from quiz_backend.notes.storage.
from quiz_backend.notes.storage import write_json
# Use QuizEngine from quiz_backend.quiz.engine.
from quiz_backend.quiz.engine import QuizEngine


# Define Attempt Recovery Tests.
class AttemptRecoveryTests(unittest.TestCase):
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
        # Use Settings(vault_path=str(root), data_path=str(root / 'data')) to obtain settings.
        self.settings = Settings(vault_path=str(root), data_path=str(root / "data"))
        # Set note from root / 'lesson.md'.
        self.note = root / "lesson.md"
        # Write the text to note.
        self.note.write_text(
            "#quiz\nOne:: First\nTwo:: Second\nThree:: Third\nFour:: Fourth\n",  # Complete the inputs for self.note.write_text.
            encoding="utf-8",  # Supply encoding.
        )
        # Use QuizBackend(self.settings) to obtain backend.
        self.backend = QuizBackend(self.settings)
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Use QuizEngine(self.backend) to obtain engine.
        self.engine = QuizEngine(self.backend)
        # Use self.engine.start(dict(direction='reverse', length=1)) to obtain state.
        self.state = self.engine.start(dict(direction="reverse", length=1))
        # Set session_id from self.state['session_id'].
        self.session_id = self.state["session_id"]
        # Set question_id from self.state['question']['question_id'].
        self.question_id = self.state["question"]["question_id"]
        # Set source_id from self.state['question']['source_id'].
        self.source_id = self.state["question"]["source_id"]
        # Set private from self.engine.sessions[self.session_id]['question'].
        private = self.engine.sessions[self.session_id]["question"]
        # Build the mapping for payload.
        self.payload = dict(
            session_id=self.session_id,  # Supply session_id.
            question_id=self.question_id,  # Supply question_id.
            answer_id=private["correct_answer_id"],  # Supply answer_id.
            request_id="correct-attempt",  # Supply request_id.
        )

    # Restart.
    def restart(self):
        # Use QuizBackend(self.settings) to obtain backend.
        self.backend = QuizBackend(self.settings)
        # Use QuizEngine(self.backend) to obtain engine.
        self.engine = QuizEngine(self.backend)

    # Row.
    def row(self):
        # Return next(…).
        return next(
            row for row in self.backend.terms if row["source_id"] == self.source_id  # Complete the inputs for the returned value.
        )

    # Verify that retry after crash between the two writes replays existing receipt.
    def test_retry_after_crash_between_the_two_writes_replays_existing_receipt(self):
        # Keep patch.object(self.engine, 'save', side_effect=OSError('session write failed')) active for this block.
        with patch.object(
            self.engine, "save", side_effect=OSError("session write failed")  # Supply side_effect.
        ):
            # Keep self.assertRaisesRegex(OSError, 'session write failed') active for this block.
            with self.assertRaisesRegex(OSError, "session write failed"):
                # Call self.engine.operate with 'answer'.
                self.engine.operate("answer", self.payload)

        # Restart.
        self.restart()
        # Use self.engine.operate('answer', self.payload) to obtain recovered.
        recovered = self.engine.operate("answer", self.payload)

        # Verify recovered entry for 'result' entry for 'correct'.
        self.assertTrue(recovered["result"]["correct"])
        # Verify recovered['result']['mastery'] matches 2.
        self.assertEqual(recovered["result"]["mastery"], 2)
        # Verify self.row()['correct_count'] matches 1.
        self.assertEqual(self.row()["correct_count"], 1)
        # Verify len(self.row()['history']) matches 1.
        self.assertEqual(len(self.row()["history"]), 1)
        # Verify recovered matches self.engine.operate('answer', self.payload).
        self.assertEqual(recovered, self.engine.operate("answer", self.payload))
        # Call assertFalse with self.engine.pending_file.exists().
        self.assertFalse(self.engine.pending_file.exists())

    # Verify that skip recovery does not credit the same queue position twice.
    def test_skip_recovery_does_not_credit_the_same_queue_position_twice(self):
        # Build the mapping for payload.
        payload = dict(
            session_id=self.session_id, question_id=self.question_id, index=0  # Supply session_id, question_id, index.
        )
        # Keep patch.object(self.engine, 'save', side_effect=OSError('session write failed')) active for this block.
        with patch.object(
            self.engine, "save", side_effect=OSError("session write failed")  # Supply side_effect.
        ):
            # Keep self.assertRaisesRegex(OSError, 'session write failed') active for this block.
            with self.assertRaisesRegex(OSError, "session write failed"):
                # Call self.engine.operate with 'skip'.
                self.engine.operate("skip", payload)

        # Restart.
        self.restart()
        # Use self.engine.operate('skip', payload) to obtain skipped.
        skipped = self.engine.operate("skip", payload)

        # Verify skipped entry for 'complete'.
        self.assertTrue(skipped["complete"])
        # Verify skipped['progress']['skipped'] matches 1.
        self.assertEqual(skipped["progress"]["skipped"], 1)
        # Verify self.row()['incorrect_count'] matches 1.
        self.assertEqual(self.row()["incorrect_count"], 1)
        # Verify len(self.row()['history']) matches 1.
        self.assertEqual(len(self.row()["history"]), 1)

    # Verify that refusing the journal write preserves in memory and persisted progress.
    def test_refusing_the_journal_write_preserves_in_memory_and_persisted_progress(
        self,
    ):
        # Reject journal.
        def reject_journal(path, data):
            # Enforce the following requirement: journal write failed
            if path == self.engine.pending_file:
                # Report OSError.
                raise OSError("journal write failed")
            # Call write_json with path.
            write_json(path, data)

        # Keep patch('quiz_backend.quiz.engine.write_json', side_effect=reject_journal) active for this block.
        with patch("quiz_backend.quiz.engine.write_json", side_effect=reject_journal):
            # Keep self.assertRaisesRegex(OSError, 'journal write failed') active for this block.
            with self.assertRaisesRegex(OSError, "journal write failed"):
                # Call self.engine.operate with 'answer'.
                self.engine.operate("answer", self.payload)

        # Verify self.row()['correct_count'] matches 0.
        self.assertEqual(self.row()["correct_count"], 0)
        # Call assertFalse with self.engine.sessions[self.session_id]['question']['completed'].
        self.assertFalse(self.engine.sessions[self.session_id]["question"]["completed"])
        # Restart.
        self.restart()
        # Verify self.row()['correct_count'] matches 0.
        self.assertEqual(self.row()["correct_count"], 0)
        # Verify self.engine.operate('answer', self.payload)['result']['mastery'] matches 2.
        self.assertEqual(
            self.engine.operate("answer", self.payload)["result"]["mastery"], 2  # Complete the inputs for self.assertEqual.
        )

    # Verify that same process recovers before the next operation.
    def test_same_process_recovers_before_the_next_operation(self):
        # Keep patch.object(self.engine, 'save', side_effect=OSError('session write failed')) active for this block.
        with patch.object(
            self.engine, "save", side_effect=OSError("session write failed")  # Supply side_effect.
        ):
            # Keep self.assertRaisesRegex(OSError, 'session write failed') active for this block.
            with self.assertRaisesRegex(OSError, "session write failed"):
                # Call self.engine.operate with 'answer'.
                self.engine.operate("answer", self.payload)

        # Use self.engine.operate('resume', dict(session_id=self.session_id)) to obtain resumed.
        resumed = self.engine.operate("resume", dict(session_id=self.session_id))

        # Verify resumed entry for 'question' entry for 'completed'.
        self.assertTrue(resumed["question"]["completed"])
        # Verify self.engine.operate('answer', self.payload)['result']['mastery'] matches 2.
        self.assertEqual(
            self.engine.operate("answer", self.payload)["result"]["mastery"], 2  # Complete the inputs for self.assertEqual.
        )
        # Verify self.row()['correct_count'] matches 1.
        self.assertEqual(self.row()["correct_count"], 1)
        # Call assertFalse with self.engine.pending_file.exists().
        self.assertFalse(self.engine.pending_file.exists())

    # Verify that recovery refuses to overwrite a conflicting record.
    def test_recovery_refuses_to_overwrite_a_conflicting_record(self):
        # Keep patch.object(self.engine, 'save', side_effect=OSError('session write failed')) active for this block.
        with patch.object(
            self.engine, "save", side_effect=OSError("session write failed")  # Supply side_effect.
        ):
            # Keep self.assertRaisesRegex(OSError, 'session write failed') active for this block.
            with self.assertRaisesRegex(OSError, "session write failed"):
                # Call self.engine.operate with 'answer'.
                self.engine.operate("answer", self.payload)
        # Use QuizBackend(self.settings) to obtain another_writer.
        another_writer = QuizBackend(self.settings)
        # Use next(…) to obtain row.
        row = next(
            row for row in another_writer.terms if row["source_id"] == self.source_id  # Complete the inputs for row.
        )
        # Set row['mastery'] to 7.
        row["mastery"] = 7
        # Call another_writer.save with 'term'.
        another_writer.save("term")

        # Keep assertRaisesRegex(…) active for this block.
        with self.assertRaisesRegex(
            RuntimeError, "Quiz data changed while an attempt was pending"
        ):
            # Restart.
            self.restart()

        # Verify self.row()['mastery'] matches 7.
        self.assertEqual(self.row()["mastery"], 7)
        # Call assertTrue with self.engine.pending_file.exists().
        self.assertTrue(self.engine.pending_file.exists())
