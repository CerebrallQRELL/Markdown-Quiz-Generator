"""Check the example vault note from a JSON reset through a saved backend rescan."""

# Use sha256 from hashlib.
from hashlib import sha256
# Use Path from pathlib.
from pathlib import Path
# Use copyfile from shutil.
from shutil import copyfile
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest

# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use parse_markdown from quiz_backend.notes.parser.
from quiz_backend.notes.parser import parse_markdown
# Use read_json, reset_quiz_data, sync_terms from quiz_backend.notes.storage.
from quiz_backend.notes.storage import read_json, reset_quiz_data, sync_terms


# Define Mixed Format Tests.
class MixedFormatTests(unittest.TestCase):
    # Verify that mixed formats keep details tags and code.
    def test_mixed_formats_keep_details_tags_and_code(self):
        # Set code to 'def add(a, b):\n\treturn(a+b)\n'.
        code = "def add(a, b):\n\treturn(a+b)\n"
        # Use '\n'.join(…) to obtain note.
        note = "\n".join([
            r"\#Biology #Notes #Quiz #Project",  # Complete the inputs for note.
            "## Format 1",  # Complete the inputs for note.
            "Mitochondria:: Organelle responsible for ATP production.",  # Complete the inputs for note.
            "## Format 2",  # Complete the inputs for note.
            "**Term:** Golgi Apparatus" + "\\",  # Complete the inputs for note.
            "&#x20;**Definition:** Organelle that packages proteins." + "\\",  # Complete the inputs for note.
            "&#x20;**Details:**",  # Complete the inputs for note.
            "",
            "- Receives proteins.",  # Complete the inputs for note.
            "- Packages proteins into vesicles.",  # Complete the inputs for note.
            "## Format 3",  # Complete the inputs for note.
            "Rough Endoplasmic Reticulum",  # Complete the inputs for note.
            "",
            "",
            "Organelle involved in the production of proteins.",  # Complete the inputs for note.
            "",
            "- Covered with ribosomes.",  # Complete the inputs for note.
            "",
            "Centrosome",  # Complete the inputs for note.
            "",
            "Structure that organizes microtubules.",  # Complete the inputs for note.
            "",
            "- Helps form the mitotic spindle.",  # Complete the inputs for note.
            r"\#Python #Notes",  # Complete the inputs for note.
            "**Term:** Function",  # Complete the inputs for note.
            "",
            "**Definition:** A reusable block of code.",  # Complete the inputs for note.
            "```Python",  # Complete the inputs for note.
            code,  # Complete the inputs for note.
            "```",
        ])

        # Use parse_markdown(note, 'mixed.md') to obtain (terms, (block,)).
        terms, (block,) = parse_markdown(note, "mixed.md")
        # Verify [row['term'] for row in terms] matches the list of values.
        self.assertEqual([row["term"] for row in terms], [
            "Mitochondria", "Golgi Apparatus", "Rough Endoplasmic Reticulum",  # Complete the inputs for self.assertEqual.
            "Centrosome", "Function",  # Complete the inputs for self.assertEqual.
        ])
        # Verify [row['source_line'] for row in terms] matches [3, 6, 15, 21, 27].
        self.assertEqual([row["source_line"] for row in terms], [3, 6, 15, 21, 27])
        # Verify terms[1]['definition'] matches 'Organelle that packages proteins.'.
        self.assertEqual(terms[1]["definition"], "Organelle that packages proteins.")
        # Verify terms[1]['details'] matches ['Receives proteins.', 'Packages proteins into vesicles.'].
        self.assertEqual(terms[1]["details"], ["Receives proteins.", "Packages proteins into vesicles."])
        # Verify terms[2]['details'] matches ['Covered with ribosomes.'].
        self.assertEqual(terms[2]["details"], ["Covered with ribosomes."])
        # Verify terms[3]['details'] matches ['Helps form the mitotic spindle.'].
        self.assertEqual(terms[3]["details"], ["Helps form the mitotic spindle."])
        # Verify terms[0]['tags'] matches ['Biology', 'Notes', 'Quiz', 'Project'].
        self.assertEqual(terms[0]["tags"], ["Biology", "Notes", "Quiz", "Project"])
        # Verify terms[-1]['tags'] matches ['Python', 'Notes'].
        self.assertEqual(terms[-1]["tags"], ["Python", "Notes"])
        # Verify block['tags'] matches terms[-1]['tags'].
        self.assertEqual(block["tags"], terms[-1]["tags"])
        # Verify block['original_code'] matches code.
        self.assertEqual(block["original_code"], code)

        # Use parse_markdown(…) to obtain (updated, _).
        updated, _ = parse_markdown(
            "Golgi Apparatus:: Organelle that packages proteins.", "mixed.md"  # Complete the inputs for (updated, _).
        )
        # Use sync_terms([], terms) to obtain saved.
        saved = sync_terms([], terms)
        # Verify saved[1]['details'] matches terms[1]['details'].
        self.assertEqual(saved[1]["details"], terms[1]["details"])
        # Use sync_terms(saved, updated) to obtain synced.
        synced = sync_terms(saved, updated)
        # Verify synced[1]['source_id'] matches saved[1]['source_id'].
        self.assertEqual(synced[1]["source_id"], saved[1]["source_id"])
        # Check Not In for 'details'.
        self.assertNotIn("details", synced[1])


def test_example_parser():
    """Compare both saved collections with the expected example note records.

    Use an isolated vault and data directory. Raise AssertionError on a mismatch
    and return None on success.
    """
    # Use unittest.TestCase() to obtain check.
    check = unittest.TestCase()
    # Set example from Path(__file__).resolve().parents[1] / 'vault' / 'example.md'.
    example = Path(__file__).resolve().parents[1] / "vault" / "example.md"

    def fingerprint(text):
        """Calculate the expected hex fingerprint from fixed fixture text."""
        # Return sha256(text.encode('utf-8')).hexdigest().
        return sha256(text.encode("utf-8")).hexdigest()

    # List the expected source lines and display text independently of the parser.
    definitions = [
        (3, "Mitochondria", "Organelle responsible for ATP production.", "Biology"),  # Complete the inputs for definitions.
        (4, "Ribosome", "Structure responsible for protein synthesis.", "Biology"),  # Complete the inputs for definitions.
        (5, "Nucleus", "Compartment that stores most of a cell's genetic information.", "Biology"),  # Complete the inputs for definitions.
        (6, "Lysosome", "Organelle that breaks down cellular waste.", "Biology"),  # Complete the inputs for definitions.
        (11, "Function", "A reusable block of code that performs a task.", "Python"),  # Complete the inputs for definitions.
    ]
    # Build the mapping for defaults.
    defaults = dict(source_file="example.md", active=True, mastery=0, correct_count=0,
                    incorrect_count=0, last_seen=None, next_review=None, history=[])  # Supply incorrect_count, last_seen, next_review, history.
    # Collect terms from definitions.
    terms = [
        dict(defaults, source_id=fingerprint(f"example.md:{term.lower()}"),  # Supply source_id.
             source_line=line, term=term, definition=definition, tags=[tag, "Notes"],  # Supply source_line, term, definition, tags.
             term_hash=fingerprint(term.lower()), definition_hash=fingerprint(definition.lower()),  # Supply term_hash, definition_hash.
             wrong_answers=[], reverse_wrong_answers=[], distractor_format="subject-reviewed-v2")  # Supply wrong_answers.
        for line, term, definition, tag in definitions  # Complete the inputs for terms.
    ]
    # Set code to the supplied text.
    code = "def add(a, b):\n    return a + b\n\nprint(add(5, 4))"
    # Prepare blocks for this operation.
    blocks = [dict(defaults, source_id=fingerprint(f"example.md:python:{code}"),
                   source_line=13, language="python", original_code=code,  # Supply source_line, language, original_code.
                   code_hash=fingerprint(code), occurrence=1, tags=["Python", "Notes"],  # Supply code_hash, occurrence, tags.
                   previous_generation_hashes=[])]  # Supply previous_generation_hashes.

    # Keep TemporaryDirectory() active for this block.
    with TemporaryDirectory() as directory:
        # Resolve the path for root.
        root = Path(directory)
        # Set vault from root / 'vault'.
        vault = root / "vault"
        # Set data from root / 'data'.
        data = root / "data"
        # Call vault.mkdir().
        vault.mkdir()
        # Call data.mkdir().
        data.mkdir()
        # Call copyfile with example.
        copyfile(example, vault / example.name)

        # Seed old progress so the test can verify the reset clears both files.
        old = '[{"source_id": "old", "mastery": 4}]'
        # Prepare filenames for this operation.
        filenames = ("terms.json", "code_quizzes.json")
        # Read each filename from filenames.
        for filename in filenames:
            # Write old to the combined value.
            (data / filename).write_text(old, encoding="utf-8")
        # Use reset_quiz_data(data, 'all') to obtain backup.
        backup = reset_quiz_data(data, "all")
        # Read each filename from filenames.
        for filename in filenames:
            # Verify (backup / filename).read_text(encoding='utf-8') matches old.
            check.assertEqual((backup / filename).read_text(encoding="utf-8"), old)
            # Verify read_json(data / filename) matches [].
            check.assertEqual(read_json(data / filename), [])

        # Rescan through the real persistence path without calling a model.
        backend = QuizBackend(Settings(vault_path=str(vault), data_path=str(data)))
        # Verify backend.rescan(regenerate_changed=False) matches [].
        check.assertEqual(backend.rescan(regenerate_changed=False), [])
        # Verify read_json(data / 'terms.json') matches terms.
        check.assertEqual(read_json(data / "terms.json"), terms)
        # Verify read_json(data / 'code_quizzes.json') matches blocks.
        check.assertEqual(read_json(data / "code_quizzes.json"), blocks)


def load_tests(loader, tests, pattern):
    """Register the same callable with unittest discovery."""
    # Call tests.addTest with unittest.FunctionTestCase(test_example_parser).
    tests.addTest(unittest.FunctionTestCase(test_example_parser))
    # Return tests.
    return tests
