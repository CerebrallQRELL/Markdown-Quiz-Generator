"""Characterize the scheduler and note parser before their first refactors."""

# Use datetime, timedelta, timezone from datetime.
from datetime import datetime, timedelta, timezone
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest

# Use parse_markdown, scan_vault from quiz_backend.notes.parser.
from quiz_backend.notes.parser import parse_markdown, scan_vault
# Use priority, record_answer, review_time from quiz_backend.quiz.spaced_repetition.
from quiz_backend.quiz.spaced_repetition import priority, record_answer, review_time


# Define Scheduler Characterization Tests.
class SchedulerCharacterizationTests(unittest.TestCase):
    # Use datetime(2026, 1, 15, 12, tzinfo=timezone.utc) to obtain now.
    now = datetime(2026, 1, 15, 12, tzinfo=timezone.utc)

    # Verify that review intervals and clamping.
    def test_review_intervals_and_clamping(self):
        # Prepare intervals for this operation.
        intervals = ((-2, 0), (0, 0), (1, 1), (2, 3), (3, 7),
                     (4, 14), (5, 30), (6, 60), (10, 60))  # Complete the inputs for intervals.
        # Read each (mastery, days) from intervals.
        for mastery, days in intervals:
            # Keep self.subTest(mastery=mastery) active for this block.
            with self.subTest(mastery=mastery):
                # Verify review_time(mastery, self.now) matches self.now + timedelta(days=days).
                self.assertEqual(review_time(mastery, self.now), self.now + timedelta(days=days))

    # Verify that priority preserves legacy dates and due ordering.
    def test_priority_preserves_legacy_dates_and_due_ordering(self):
        # Use (self.now + timedelta(days=1)).replace(tzinfo=None).isoformat() to obtain future.
        future = (self.now + timedelta(days=1)).replace(tzinfo=None).isoformat()
        # Prepare seen for this operation.
        seen = {'last_seen': self.now.isoformat()}
        # Prepare cases for this operation.
        cases = {
            'unseen': ({}, 0),  # Supply unseen.
            'due now': (dict(seen, next_review=self.now.isoformat()), 1),  # Supply due now, next_review.
            'invalid persisted date': (dict(seen, next_review='unknown'), 1),  # Supply invalid persisted date, next_review.
            'missed last answer': (dict(seen, next_review=future, history=[{'correct': False}]), 2),  # Supply missed last answer, next_review, history, correct.
            'still learning': (dict(seen, next_review=future, mastery=3), 3),  # Supply still learning, next_review, mastery.
            'well learned': (dict(seen, next_review=future, mastery=4), 4),  # Supply well learned, next_review, mastery.
        }
        # Read each (name, (record, expected)) from cases.items().
        for name, (record, expected) in cases.items():
            # Keep self.subTest(name=name) active for this block.
            with self.subTest(name=name):
                # Verify priority(record, self.now) matches expected.
                self.assertEqual(priority(record, self.now), expected)

    # Verify that interactive retry credit and history.
    def test_interactive_retry_credit_and_history(self):
        # Prepare cases for this operation.
        cases = ((True, 1, 3, timedelta(days=7)),
                 (True, 2, 2, timedelta(days=1, hours=12)),  # Supply days, hours.
                 (False, 2, 0, timedelta()))  # Complete the inputs for cases.
        # Read each (correct, attempts, mastery, interval) from cases.
        for correct, attempts, mastery, interval in cases:
            # Keep self.subTest(correct=correct, attempts=attempts) active for this block.
            with self.subTest(correct=correct, attempts=attempts):
                # Prepare record for this operation.
                record = {'source_id': 'lesson', 'mastery': 1}
                # Call record_answer with record.
                record_answer(record, correct, self.now, attempts=attempts)
                # Use (self.now + interval).isoformat() to obtain expected_review.
                expected_review = (self.now + interval).isoformat()
                # Verify record['mastery'] matches mastery.
                self.assertEqual(record['mastery'], mastery)
                # Verify record['next_review'] matches expected_review.
                self.assertEqual(record['next_review'], expected_review)
                # Verify record['correct_count' if correct else 'incorrect_count'] matches 1.
                self.assertEqual(record['correct_count' if correct else 'incorrect_count'], 1)
                # Verify record['history'][0]['next_review'] matches expected_review.
                self.assertEqual(record['history'][0]['next_review'], expected_review)
                # Verify record['history'][0]['first_attempt_correct'] matches correct and attempts == 1.
                self.assertEqual(record['history'][0]['first_attempt_correct'], correct and attempts == 1)


# Define Markdown Characterization Tests.
class MarkdownCharacterizationTests(unittest.TestCase):
    # Verify that tag and formatting edits keep term identity.
    def test_tag_and_formatting_edits_keep_term_identity(self):
        # Set original to the supplied text.
        original = '---\ntags: [study/python]\n---\n#Basics\n\nCell:: **Living unit** #Basics\n'
        # Set edited to the supplied text.
        edited = '---\ntags:\n  - study/biology\n---\nCell:: Living  unit #Review\n'
        # Use parse_markdown(original, 'lesson.md') to obtain ((before,), _).
        (before,), _ = parse_markdown(original, 'lesson.md')
        # Use parse_markdown(edited, 'lesson.md') to obtain ((after,), _).
        (after,), _ = parse_markdown(edited, 'lesson.md')
        # Verify before['source_id'] matches after['source_id'].
        self.assertEqual(before['source_id'], after['source_id'])
        # Verify before['definition_hash'] matches after['definition_hash'].
        self.assertEqual(before['definition_hash'], after['definition_hash'])
        # Verify before['tags'] matches ['study/python', 'Basics'].
        self.assertEqual(before['tags'], ['study/python', 'Basics'])
        # Verify after['tags'] matches ['study/biology', 'Review'].
        self.assertEqual(after['tags'], ['study/biology', 'Review'])
        # Verify before['source_line'] matches 6.
        self.assertEqual(before['source_line'], 6)

    # Verify that nested fences and duplicate python occurrences.
    def test_nested_fences_and_duplicate_python_occurrences(self):
        # Set note to the supplied text.
        note = (
            '````text\n```python\nFake:: Hidden\n```\n````\n'  # Complete the inputs for note.
            '```py\nif True:\n    print("café")\n```\n'  # Complete the inputs for note.
            '~~~python\nif True:\n    print("café")\n~~~\n'  # Complete the inputs for note.
        )
        # Use parse_markdown(note, 'lesson.md') to obtain (terms, blocks).
        terms, blocks = parse_markdown(note, 'lesson.md')
        # Verify terms matches [].
        self.assertEqual(terms, [])
        # Verify [block['source_line'] for block in blocks] matches [6, 10].
        self.assertEqual([block['source_line'] for block in blocks], [6, 10])
        # Verify [block['occurrence'] for block in blocks] matches [1, 2].
        self.assertEqual([block['occurrence'] for block in blocks], [1, 2])
        # Verify blocks[0]['original_code'] matches 'if True:\n    print("café")'.
        self.assertEqual(blocks[0]['original_code'], 'if True:\n    print("café")')
        # Verify blocks[0]['code_hash'] matches blocks[1]['code_hash'].
        self.assertEqual(blocks[0]['code_hash'], blocks[1]['code_hash'])
        # Call assertNotEqual with blocks[0]['source_id'].
        self.assertNotEqual(blocks[0]['source_id'], blocks[1]['source_id'])

    # Verify that vault scan distinguishes decoding failure from deletion.
    def test_vault_scan_distinguishes_decoding_failure_from_deletion(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Set valid from root / 'valid.md'.
            valid = root / 'valid.md'
            # Use 'Café:: Ελληνικά\n'.encode('utf-8-sig') to obtain original.
            original = 'Café:: Ελληνικά\n'.encode('utf-8-sig')
            # Write original to valid.
            valid.write_bytes(original)
            # Write b'Invalid UTF-8: \xff' to the combined value.
            (root / 'unreadable.md').write_bytes(b'Invalid UTF-8: \xff')
            # Prepare files for this operation.
            files = ['valid.md', 'unreadable.md', 'deleted.md']

            # Keep self.assertLogs('quiz_backend.notes.parser', level='WARNING') active for this block.
            with self.assertLogs('quiz_backend.notes.parser', level='WARNING'):
                # Use scan_vault(root, files) to obtain (terms, blocks, scope, failed).
                terms, blocks, scope, failed = scan_vault(root, files)

            # Verify [(term['term'], term['definition']) for term in terms] matches [('Café', 'Ελληνικά')].
            self.assertEqual([(term['term'], term['definition']) for term in terms], [('Café', 'Ελληνικά')])
            # Verify blocks matches [].
            self.assertEqual(blocks, [])
            # Verify scope matches set(files).
            self.assertEqual(scope, set(files))
            # Verify failed matches {'unreadable.md'}.
            self.assertEqual(failed, {'unreadable.md'})
            # Verify valid.read_bytes() matches original.
            self.assertEqual(valid.read_bytes(), original)
