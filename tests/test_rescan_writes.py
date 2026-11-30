"""Local rescans update only changed persisted collections."""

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


class RescanWriteTests(unittest.TestCase):
    """Observe real JSON writes in a temporary vault while rescanning a note that contains both quiz types."""
    def test_unchanged_and_term_only_rescans_do_not_rewrite_code_collection(self):
        """Index once, count writes on an unchanged scan, then edit only the definition and check which file was saved."""
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Set note from root / 'lesson.md'.
            note = root / "lesson.md"
            # Write the text to note.
            note.write_text("Cell:: Unit\n```python\nprint(1)\n```", encoding="utf-8")
            # Use QuizBackend(Settings(vault_path=str(root), data_path=str(root / 'study'))) to obtain backend.
            backend = QuizBackend(
                Settings(vault_path=str(root), data_path=str(root / "study"))  # Supply vault_path, data_path.
            )
            # Rescan on backend.
            backend.rescan(regenerate_changed=False)
            # Keep patch('quiz_backend.backend.write_json', wraps=write_json) active for this block.
            with patch("quiz_backend.backend.write_json", wraps=write_json) as writer:
                # Call backend.rescan with ['lesson.md'].
                backend.rescan(["lesson.md"], regenerate_changed=False)
                # Confirm writer received no calls.
                writer.assert_not_called()
                # Write the text to note.
                note.write_text(
                    "Cell:: New meaning\n```python\nprint(1)\n```", encoding="utf-8"  # Supply encoding.
                )
                # Call backend.rescan with ['lesson.md'].
                backend.rescan(["lesson.md"], regenerate_changed=False)
                # Call writer.assert_called_once().
                writer.assert_called_once()
                # Verify writer.call_args.args[0].name matches 'terms.json'.
                self.assertEqual(writer.call_args.args[0].name, "terms.json")
