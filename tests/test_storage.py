"""Exercise storage failure handling and record synchronization."""
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch

# Use storage from quiz_backend.notes.
from quiz_backend.notes import storage


# Define Storage Tests.
class StorageTests(unittest.TestCase):
    # Verify that failed write preserves destination and cleans up temporary file.
    def test_failed_write_preserves_destination_and_cleans_up_temporary_file(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Set path from Path(directory) / 'terms.json'.
            path = Path(directory) / "terms.json"
            # Prepare original for this operation.
            original = [{"source_id": "old"}]
            # Call storage.write_json with path.
            storage.write_json(path, original)

            # Keep self.assertRaises(ValueError) active for this block.
            with self.assertRaises(ValueError):
                # Call storage.write_json with path.
                storage.write_json(path, [{"source_id": "new", "value": float("nan")}])
            # Keep patch.object(storage.os, 'replace', side_effect=PermissionError) active for this block.
            with patch.object(storage.os, "replace", side_effect=PermissionError):
                # Keep self.assertRaises(PermissionError) active for this block.
                with self.assertRaises(PermissionError):
                    # Call storage.write_json with path.
                    storage.write_json(path, [{"source_id": "new"}])

            # Verify storage.read_json(path) matches original.
            self.assertEqual(storage.read_json(path), original)
            # Verify list(path.parent.iterdir()) matches [path].
            self.assertEqual(list(path.parent.iterdir()), [path])

    # Verify that failed backup leaves both collections intact.
    def test_failed_backup_leaves_both_collections_intact(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Prepare paths for this operation.
            paths = [root / "terms.json", root / "code_quizzes.json"]
            # Read each path from paths.
            for path in paths:
                # Write b'original data' to path.
                path.write_bytes(b"original data")

            # Set copy_file from storage.shutil.copy2.
            copy_file = storage.shutil.copy2

            # Copy or fail.
            def copy_or_fail(source, destination):
                # Enforce the following requirement: backup failed
                if source == paths[1]:
                    # Report Permission Error.
                    raise PermissionError("backup failed")
                # Return copy_file(source, destination).
                return copy_file(source, destination)

            # Keep patch.object(storage.shutil, 'copy2', side_effect=copy_or_fail) active for this block.
            with patch.object(storage.shutil, "copy2", side_effect=copy_or_fail):
                # Keep self.assertRaisesRegex(PermissionError, 'backup failed') active for this block.
                with self.assertRaisesRegex(PermissionError, "backup failed"):
                    # Call storage.reset_quiz_data with root.
                    storage.reset_quiz_data(root)
            # Verify [path.read_bytes() for path in paths] matches [b'original data'] * 2.
            self.assertEqual([path.read_bytes() for path in paths], [b"original data"] * 2)

    # Verify that loading rejects an incomplete cached exercise.
    def test_loading_rejects_an_incomplete_cached_exercise(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Use storage.collection_path(directory, 'code') to obtain path.
            path = storage.collection_path(directory, "code")
            # Call storage.write_json with path.
            storage.write_json(path, [{
                "source_id": "code-1", "source_file": "note.md", "language": "python",  # Supply source_id, source_file, language.
                "original_code": "print(1)", "generation_hash": "cached",  # Supply original_code, generation_hash.
            }])
            # Keep self.assertRaisesRegex(ValueError, 'Saved code quiz is incomplete') active for this block.
            with self.assertRaisesRegex(ValueError, "Saved code quiz is incomplete"):
                # Call storage.load_records with directory.
                storage.load_records(directory, "code")

    # Verify that partial scan deactivates only readable in scope files.
    def test_partial_scan_deactivates_only_readable_in_scope_files(self):
        # Collect existing from ('removed', 'unreadable', 'other').
        existing = [
            {"source_id": name, "source_file": f"{name}.md", "active": True,  # Supply source_id, source_file, active.
             "history": [{"correct": True}]}  # Supply history, correct.
            for name in ("removed", "unreadable", "other")  # Complete the inputs for existing.
        ]
        # Use storage.sync_terms(…) to obtain (removed, unreadable, other).
        removed, unreadable, other = storage.sync_terms(
            existing, [], scanned_files={"removed.md", "unreadable.md"},  # Supply scanned_files.
            failed_files={"unreadable.md"},  # Supply failed_files.
        )

        # Call assertFalse with removed['active'].
        self.assertFalse(removed["active"])
        # Call assertIn with 'deleted_at'.
        self.assertIn("deleted_at", removed)
        # Verify [unreadable, other] matches existing[1:].
        self.assertEqual([unreadable, other], existing[1:])
        # Set removed['history'][0]['correct'] to False.
        removed["history"][0]["correct"] = False
        # Verify existing entry for 0 entry for 'history' entry for 0 entry for 'correct'.
        self.assertTrue(existing[0]["history"][0]["correct"])
        # Verify existing entry for 0 entry for 'active'.
        self.assertTrue(existing[0]["active"])
