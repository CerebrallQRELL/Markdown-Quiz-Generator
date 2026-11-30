"""Check extraction, persistence and reset behavior for notes and their saved quiz records."""
# Load unittest.
import unittest
# Use datetime, timedelta, timezone from datetime.
from datetime import datetime, timedelta, timezone
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory

# Use parse_markdown, scan_vault, normalize_code from quiz_backend.notes.parser.
from quiz_backend.notes.parser import parse_markdown, scan_vault, normalize_code
# Use sync_terms, read_json, write_json, reset_quiz_data from quiz_backend.notes.storage.
from quiz_backend.notes.storage import sync_terms, read_json, write_json, reset_quiz_data
# Use record_answer, review_time from quiz_backend.quiz.spaced_repetition.
from quiz_backend.quiz.spaced_repetition import record_answer, review_time


# Define Core Tests.
class CoreTests(unittest.TestCase):
    # Verify that reset backs up corrupt data and preserves other files.
    def test_reset_backs_up_corrupt_data_and_preserves_other_files(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Write b'{broken' to the combined value.
            (root / 'terms.json').write_bytes(b'{broken')
            # Write b'[]' to the combined value.
            (root / 'code_quizzes.json').write_bytes(b'[]')
            # Write b'{"ollama_model":"local"}' to the combined value.
            (root / 'settings.json').write_bytes(b'{"ollama_model":"local"}')
            # Use reset_quiz_data(root, 'terms') to obtain backup.
            backup = reset_quiz_data(root, 'terms')
            # Verify (backup / 'terms.json').read_bytes() matches b'{broken'.
            self.assertEqual((backup / 'terms.json').read_bytes(), b'{broken')
            # Verify read_json(root / 'terms.json') matches [].
            self.assertEqual(read_json(root / 'terms.json'), [])
            # Verify (root / 'code_quizzes.json').read_bytes() matches b'[]'.
            self.assertEqual((root / 'code_quizzes.json').read_bytes(), b'[]')
            # Verify (root / 'settings.json').read_bytes() matches b'{"ollama_model":"local"}'.
            self.assertEqual((root / 'settings.json').read_bytes(), b'{"ollama_model":"local"}')

    # Verify that parse and tag replacement.
    def test_parse_and_tag_replacement(self):
        # Use parse_markdown(…) to obtain (terms, blocks).
        terms, blocks = parse_markdown('#Biology\n#Notes\n\nCell:: **Living unit**\n\n'
            '**Term:** Ribosome\n**Definition:** Makes proteins\n#Chemistry #Notes\nAtom:: Matter\n'  # Complete the inputs for (terms, blocks).
            '```python\nprint(1)\n```\n```js\nFake:: Nope\n```', 'notes.md')  # Complete the inputs for (terms, blocks).
        # Verify [r['term'] for r in terms] matches ['Cell', 'Ribosome', 'Atom'].
        self.assertEqual([r['term'] for r in terms], ['Cell', 'Ribosome', 'Atom'])
        # Verify terms[0]['tags'] matches ['Biology', 'Notes'].
        self.assertEqual(terms[0]['tags'], ['Biology', 'Notes'])
        # Verify terms[1]['tags'] matches ['Biology', 'Notes'].
        self.assertEqual(terms[1]['tags'], ['Biology', 'Notes'])
        # Verify terms[2]['tags'] matches ['Chemistry', 'Notes'].
        self.assertEqual(terms[2]['tags'], ['Chemistry', 'Notes'])
        # Verify len(blocks) matches 1.
        self.assertEqual(len(blocks), 1)
        # Verify blocks[0]['original_code'] matches 'print(1)'.
        self.assertEqual(blocks[0]['original_code'], 'print(1)')

    # Verify that sync change delete restore.
    def test_sync_change_delete_restore(self):
        # Set parse from lambda text: parse_markdown(text, 'x.md')[0].
        parse = lambda text: parse_markdown(text, 'x.md')[0]
        # Use sync_terms([], parse('#A\nCell:: **Living unit**')) to obtain rows.
        rows = sync_terms([], parse('#A\nCell:: **Living unit**'))
        # Call rows[0].update().
        rows[0].update(mastery=4, wrong_answers=['a', 'b', 'c'], correct_count=3)
        # Use sync_terms(rows, parse('#B\nCell:: Living  unit')) to obtain rows.
        rows = sync_terms(rows, parse('#B\nCell:: Living  unit'))
        # Verify rows[0]['mastery'] matches 4.
        self.assertEqual(rows[0]['mastery'], 4)
        # Verify rows[0]['tags'] matches ['B'].
        self.assertEqual(rows[0]['tags'], ['B'])
        # Use sync_terms(rows, parse('Cell:: New meaning')) to obtain rows.
        rows = sync_terms(rows, parse('Cell:: New meaning'))
        # Verify rows[0]['mastery'] matches 2.
        self.assertEqual(rows[0]['mastery'], 2)
        # Verify rows[0]['wrong_answers'] matches [].
        self.assertEqual(rows[0]['wrong_answers'], [])
        # Use sync_terms(rows, []) to obtain rows.
        rows = sync_terms(rows, [])
        # Call assertFalse with rows[0]['active'].
        self.assertFalse(rows[0]['active'])
        # Use sync_terms(rows, parse('Cell:: New meaning')) to obtain rows.
        rows = sync_terms(rows, parse('Cell:: New meaning'))
        # Verify rows entry for 0 entry for 'active'.
        self.assertTrue(rows[0]['active'])
        # Verify rows[0]['correct_count'] matches 3.
        self.assertEqual(rows[0]['correct_count'], 3)
        # Verify len(rows) matches 1.
        self.assertEqual(len(rows), 1)

    # Verify that partial scan and failed file preserve records.
    def test_partial_scan_and_failed_file_preserve_records(self):
        # Use sync_terms([], parse_markdown('Cell:: Unit', 'x.md')[0]) to obtain rows.
        rows = sync_terms([], parse_markdown('Cell:: Unit', 'x.md')[0])
        # Call assertTrue with sync_terms(rows, [], scanned_files={'y.md'})[0]['active'].
        self.assertTrue(sync_terms(rows, [], scanned_files={'y.md'})[0]['active'])
        # Call assertTrue with sync_terms(rows, [], failed_files={'x.md'})[0]['active'].
        self.assertTrue(sync_terms(rows, [], failed_files={'x.md'})[0]['active'])

    # Verify that schedule.
    def test_schedule(self):
        # Use datetime(2026, 10, 14, tzinfo=timezone.utc) to obtain now.
        now = datetime(2026, 10, 14, tzinfo=timezone.utc)
        # Build the mapping for record.
        record = dict(source_id='a', mastery=0)
        # Call record_answer with record.
        record_answer(record, True, now)
        # Verify record['mastery'] matches 1.
        self.assertEqual(record['mastery'], 1)
        # Verify record['next_review'] matches (now + timedelta(days=1)).isoformat().
        self.assertEqual(record['next_review'], (now + timedelta(days=1)).isoformat())
        # Call record_answer with record.
        record_answer(record, False, now)
        # Verify record['mastery'] matches 0.
        self.assertEqual(record['mastery'], 0)
        # Verify record['incorrect_count'] matches 1.
        self.assertEqual(record['incorrect_count'], 1)
        # Verify review_time(7, now) matches now + timedelta(days=60).
        self.assertEqual(review_time(7, now), now + timedelta(days=60))

    # Verify that code normalization and identity.
    def test_code_normalization_and_identity(self):
        # Verify normalize_code('\nprint(1)  \n') matches 'print(1)'.
        self.assertEqual(normalize_code('\nprint(1)  \n'), 'print(1)')
        # Set a from parse_markdown('```python\nprint(1)  \n```', 'x.md')[1].
        a = parse_markdown('```python\nprint(1)  \n```', 'x.md')[1]
        # Set b from parse_markdown('~~~python\nprint(1)\n~~~', 'x.md')[1].
        b = parse_markdown('~~~python\nprint(1)\n~~~', 'x.md')[1]
        # Verify a[0]['source_id'] matches b[0]['source_id'].
        self.assertEqual(a[0]['source_id'], b[0]['source_id'])

    # Verify that files and corruption.
    def test_files_and_corruption(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Set note from root / 'a.md'.
            note = root / 'a.md'
            # Write 'Cell:: Unit' to note.
            note.write_text('Cell:: Unit', encoding='utf-8')
            # Use note.read_bytes() to obtain before.
            before = note.read_bytes()
            # Verify scan_vault(root)[0][0]['source_file'] matches 'a.md'.
            self.assertEqual(scan_vault(root)[0][0]['source_file'], 'a.md')
            # Verify note.read_bytes() matches before.
            self.assertEqual(note.read_bytes(), before)
            # Set target from root / 'terms.json'.
            target = root / 'terms.json'
            # Verify read_json(target) matches [].
            self.assertEqual(read_json(target), [])
            # Call write_json with target.
            write_json(target, scan_vault(root)[0])
            # Verify len(read_json(target)) matches 1.
            self.assertEqual(len(read_json(target)), 1)
            # Write '{broken' to target.
            target.write_text('{broken', encoding='utf-8')
            # Keep self.assertRaises(ValueError) active for this block.
            with self.assertRaises(ValueError):
                # Call read_json with target.
                read_json(target)
            # Verify target.read_text() matches '{broken'.
            self.assertEqual(target.read_text(), '{broken')

    # Verify that malformed and empty markdown.
    def test_malformed_and_empty_markdown(self):
        # Verify parse_markdown(…) matches ([], []).
        self.assertEqual(parse_markdown('**Definition:** orphan\n:: missing\n```python\nunclosed', 'x.md'), ([], []))
        # Verify parse_markdown('', 'x.md') matches ([], []).
        self.assertEqual(parse_markdown('', 'x.md'), ([], []))


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main on unittest.
    unittest.main()
