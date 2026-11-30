"""Check tag names and counts returned to the plugin when records contain variations in spelling or case."""
# Load unittest.
import unittest
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory

# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings
# Use QuizEngine from quiz_backend.quiz.engine.
from quiz_backend.quiz.engine import QuizEngine
# Use available_tags from quiz_backend.quiz.selection.
from quiz_backend.quiz.selection import available_tags
# Use validate_wrong_answers from quiz_backend.quiz.term_quiz.
from quiz_backend.quiz.term_quiz import validate_wrong_answers


# Define Tag Catalog Tests.
class TagCatalogTests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        # Use TemporaryDirectory() to obtain temporary.
        temporary = TemporaryDirectory()
        # Register temporary cleanup for test cleanup.
        self.addCleanup(temporary.cleanup)
        # Resolve the path for root.
        root = Path(temporary.name)
        # Write the text to the combined value.
        (root / "sample.md").write_text(
            "#quiz #Study/Math #study/math #Straße\nOne:: First\n"  # Complete the inputs for (root / 'sample.md').write_text.
            "#quiz #Focus #strasse\nTwo:: Second\n"  # Complete the inputs for (root / 'sample.md').write_text.
            "#quiz #focus\nThree:: Third\n"  # Complete the inputs for (root / 'sample.md').write_text.
            "#Orphan\nIneligible:: Fourth\n",  # Complete the inputs for (root / 'sample.md').write_text.
            encoding="utf-8",  # Supply encoding.
        )
        # Use QuizBackend(Settings(vault_path=str(root), data_path=str(root / 'data'))) to obtain backend.
        self.backend = QuizBackend(
            Settings(vault_path=str(root), data_path=str(root / "data"))  # Supply vault_path, data_path.
        )
        # Rescan on backend.
        self.backend.rescan(regenerate_changed=False)
        # Use QuizEngine(self.backend) to obtain engine.
        self.engine = QuizEngine(self.backend)

    # Verify that catalog deduplicates tags and counts each row once.
    def test_catalog_deduplicates_tags_and_counts_each_row_once(self):
        # Verify self.engine.catalog({})['tags'] matches ['Focus', 'Straße', 'Study/Math'].
        self.assertEqual(
            self.engine.catalog({})["tags"], ["Focus", "Straße", "Study/Math"]  # Complete the inputs for self.assertEqual.
        )
        # Verify available_tags(self.backend.terms) matches ['Focus', 'Orphan', 'quiz', 'Straße', 'Study/Math'].
        self.assertEqual(
            available_tags(self.backend.terms),  # Complete the inputs for self.assertEqual.
            ["Focus", "Orphan", "quiz", "Straße", "Study/Math"],  # Complete the inputs for self.assertEqual.
        )

    # Verify that catalog reconciles selected tags with backend casefolding.
    def test_catalog_reconciles_selected_tags_with_backend_casefolding(self):
        # Prepare filters for this operation.
        filters = {"tags": ["STRASSE", "gone", "straße"], "exclude_tags": ["old"]}
        # Use self.engine.catalog(filters) to obtain catalog.
        catalog = self.engine.catalog(filters)
        # Verify catalog['count'] matches 2.
        self.assertEqual(catalog["count"], 2)
        # Verify catalog['selection'] matches {'tags': ['Straße'], 'exclude_tags': []}.
        self.assertEqual(catalog["selection"], {"tags": ["Straße", "gone"], "exclude_tags": ["old"]})
        # Existing clients still see the actual count for their submitted filters.
        self.assertEqual(self.engine.catalog({"tags": ["gone"]})["count"], 0)

    # Verify that remembered tags survive switching quiz types.
    def test_remembered_tags_survive_switching_quiz_types(self):
        # Use self.engine.catalog({'quiz_type': 'coding', 'tags': ['STRASSE']}) to obtain catalog.
        catalog = self.engine.catalog({"quiz_type": "coding", "tags": ["STRASSE"]})
        # Verify catalog['tags'] matches [].
        self.assertEqual(catalog["tags"], [])
        # Verify catalog['selection'] matches {'tags': ['Straße'], 'exclude_tags': []}.
        self.assertEqual(catalog["selection"], {"tags": ["Straße"], "exclude_tags": []})

    # Verify that distractors empty after normalization are rejected.
    def test_distractors_empty_after_normalization_are_rejected(self):
        # Read each value from ('***', '` `', '!!!', '~~ ~~').
        for value in ("***", "` `", "!!!", "~~ ~~"):
            # Keep self.subTest(value=value), self.assertRaisesRegex(ValueError, 'nonempty') active for this block.
            with (
                self.subTest(value=value),  # Supply value.
                self.assertRaisesRegex(ValueError, "nonempty"),
            ):
                # Call validate_wrong_answers with [value, 'Another', 'Different'].
                validate_wrong_answers([value, "Another", "Different"], "Correct")
