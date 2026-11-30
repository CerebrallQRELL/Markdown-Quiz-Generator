"""Preserve executable Python while retaining saved study identities."""

# Load ast.
import ast
# Load unittest.
import unittest

# Use code_identity, digest, normalize_code, parse_markdown from quiz_backend.notes.parser.
from quiz_backend.notes.parser import (
    code_identity,
    digest,
    normalize_code,
    parse_markdown,
)
# Use sync_records from quiz_backend.notes.storage.
from quiz_backend.notes.storage import sync_records


# Parse code.
def parse_code(code):
    # Use parse_markdown(f'```python\n{code}\n```', 'lesson.md') to obtain (_, (block,)).
    _, (block,) = parse_markdown(f"```python\n{code}\n```", "lesson.md")
    # Return block.
    return block


# Define Code Source Tests.
class CodeSourceTests(unittest.TestCase):
    # Verify that multiline string content is preserved in executable code.
    def test_multiline_string_content_is_preserved_in_executable_code(self):
        # Set source to the supplied text.
        source = 'text = """café  \n  line\u2028continued  \n"""\nprint(text)'
        # Use parse_code(source) to obtain block.
        block = parse_code(source)
        # Verify block['original_code'] matches source.
        self.assertEqual(block["original_code"], source)
        # Verify ast.parse(block['original_code']).body[0].value.value matches 'café  \n  line\u2028continued  \n'.
        self.assertEqual(
            ast.parse(block["original_code"]).body[0].value.value,  # Complete the inputs for self.assertEqual.
            "café  \n  line\u2028continued  \n",  # Complete the inputs for self.assertEqual.
        )
        # Verify block['source_id'] matches code_identity('lesson.md', source).
        self.assertEqual(block["source_id"], code_identity("lesson.md", source))
        # Call assertNotEqual with block['code_hash'].
        self.assertNotEqual(block["code_hash"], digest(normalize_code(source)))

    # Verify that harmless trailing whitespace keeps lookup and question revision.
    def test_harmless_trailing_whitespace_keeps_lookup_and_question_revision(self):
        # Use parse_code('print(1)') to obtain initial.
        initial = parse_code("print(1)")
        # Use parse_code('print(1)  ') to obtain edited.
        edited = parse_code("print(1)  ")
        # Verify edited['original_code'] matches 'print(1)  '.
        self.assertEqual(edited["original_code"], "print(1)  ")
        # Verify edited['source_id'] matches initial['source_id'].
        self.assertEqual(edited["source_id"], initial["source_id"])
        # Verify edited['code_hash'] matches initial['code_hash'].
        self.assertEqual(edited["code_hash"], initial["code_hash"])

    # Verify that semantic whitespace edit clears legacy cache and keeps history.
    def test_semantic_whitespace_edit_clears_legacy_cache_and_keeps_history(self):
        # Use parse_code('value = """wide\nline"""\nprint(value)') to obtain before.
        before = parse_code('value = """wide\nline"""\nprint(value)')
        # Use parse_code('value = """wide  \nline"""\nprint(value)') to obtain updated.
        updated = parse_code('value = """wide  \nline"""\nprint(value)')
        # Build the mapping for previous.
        previous = dict(
            before,  # Complete the inputs for previous.
            mastery=4,  # Supply mastery.
            generation_hash="old",  # Supply generation_hash.
            expected_output="old",  # Supply expected_output.
            history=[{"correct": True}],  # Supply history, correct.
            previous_generation_hashes=["earlier"],  # Supply previous_generation_hashes.
        )
        # Use sync_records([previous], [updated], kind='code') to obtain (row,).
        (row,) = sync_records([previous], [updated], kind="code")
        # Verify row['source_id'] matches previous['source_id'].
        self.assertEqual(row["source_id"], previous["source_id"])
        # Call assertNotEqual with row['code_hash'].
        self.assertNotEqual(row["code_hash"], before["code_hash"])
        # Check Not In for 'generation_hash'.
        self.assertNotIn("generation_hash", row)
        # Check Not In for 'expected_output'.
        self.assertNotIn("expected_output", row)
        # Verify row['previous_generation_hashes'] matches ['earlier', 'old'].
        self.assertEqual(row["previous_generation_hashes"], ["earlier", "old"])
        # Verify row['mastery'] matches 4.
        self.assertEqual(row["mastery"], 4)
        # Verify row['history'] matches [{'correct': True}].
        self.assertEqual(row["history"], [{"correct": True}])
