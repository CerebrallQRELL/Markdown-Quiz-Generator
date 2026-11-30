"""Exercise the managed vault upload protocol and verify that stale requests cannot replace newer note content."""
# Load os.
import os
# Load unittest.
import unittest
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Use patch from unittest.mock.
from unittest.mock import patch

# Use APIError, QuizAPI from quiz_backend.api.
from quiz_backend.api import APIError, QuizAPI
# Use QuizBackend from quiz_backend.backend.
from quiz_backend.backend import QuizBackend
# Use Settings from quiz_backend.config.
from quiz_backend.config import Settings


# Define Managed Sync Tests.
class ManagedSyncTests(unittest.TestCase):
    # Prepare isolated state for each test.
    def setUp(self):
        # Use TemporaryDirectory() to obtain temporary.
        temporary = TemporaryDirectory()
        # Register temporary cleanup for test cleanup.
        self.addCleanup(temporary.cleanup)
        # Resolve the path for root.
        self.root = Path(temporary.name)
        # Use Settings(vault_path=str(self.root), data_path=str(self.root / 'data')) to obtain settings.
        self.settings = Settings(
            vault_path=str(self.root), data_path=str(self.root / "data")  # Supply vault_path, data_path.
        )
        # Use self.connect() to obtain vault.
        self.vault = self.connect()
        # Resolve the path for notes.
        self.notes = Path(self.vault.backend.settings.vault_path)

    # Connect.
    def connect(self):
        # Use QuizAPI(QuizBackend(self.settings)) to obtain api.
        api = QuizAPI(QuizBackend(self.settings))
        # Set vault_id from api.connect_vault({'vault_key': 'sync-test'})['vault_id'].
        vault_id = api.connect_vault({"vault_key": "sync-test"})["vault_id"]
        # Return api.vaults[vault_id].
        return api.vaults[vault_id]

    # Upload.
    def upload(self, source_file, content, **options):
        # Return self.vault.dispatch(…).
        return self.vault.dispatch(
            "POST",  # Complete the inputs for the returned value.
            "/sync/file",  # Complete the inputs for the returned value.
            dict(source_file=source_file, content=content, **options),  # Supply source_file, content.
        )

    # Verify that stale snapshot and upload cannot overwrite newer mutations.
    def test_stale_snapshot_and_upload_cannot_overwrite_newer_mutations(self):
        # Verify self.vault.dispatch('GET', '/sync/revision', {}) matches {'sync_revision': 0}.
        self.assertEqual(
            self.vault.dispatch("GET", "/sync/revision", {}), {"sync_revision": 0}  # Supply sync_revision.
        )
        # Set first from the values of self.
        first = self.upload("a.md", "#quiz\nOne:: First", expected_revision=0)[
            "sync_revision"  # Complete the inputs for first.
        ]
        # Set second from self.upload('b.md', '#quiz\nTwo:: Newer')['sync_revision'].
        second = self.upload("b.md", "#quiz\nTwo:: Newer")["sync_revision"]
        # Check Greater for second.
        self.assertGreater(second, first)

        # Restarting the API cannot make the old revision current again.
        self.vault = self.connect()
        # Keep self.assertRaises(APIError) active for this block.
        with self.assertRaises(APIError) as stale_manifest:
            # Call self.vault.dispatch with 'POST'.
            self.vault.dispatch(
                "POST",  # Complete the inputs for self.vault.dispatch.
                "/sync/manifest",  # Complete the inputs for self.vault.dispatch.
                {"files": ["a.md"], "expected_revision": first},  # Supply files, expected_revision.
            )
        # Verify stale_manifest.exception.status matches 409.
        self.assertEqual(stale_manifest.exception.status, 409)
        # Keep self.assertRaises(APIError) active for this block.
        with self.assertRaises(APIError) as stale_file:
            # Call upload with 'b.md'.
            self.upload("b.md", "#quiz\nTwo:: Old", expected_revision=first)
        # Verify stale_file.exception.status matches 409.
        self.assertEqual(stale_file.exception.status, 409)
        # Verify (self.notes / 'b.md').read_text(encoding='utf-8') matches '#quiz\nTwo:: Newer'.
        self.assertEqual(
            (self.notes / "b.md").read_text(encoding="utf-8"), "#quiz\nTwo:: Newer"  # Supply encoding.
        )

    # Verify that identical upload reuses the index and preserves note bytes.
    def test_identical_upload_reuses_the_index_and_preserves_note_bytes(self):
        # Set note to '#quiz\r\nTerm:: Same\r\n'.
        note = "#quiz\r\nTerm:: Same\r\n"
        # Keep patch.object(self.vault.backend, 'rescan', wraps=self.vault.backend.rescan) active for this block.
        with patch.object(
            self.vault.backend, "rescan", wraps=self.vault.backend.rescan  # Supply wraps.
        ) as rescan:
            # Set first from self.upload('sample.md', note, expected_revision=0)['sync_revision'].
            first = self.upload("sample.md", note, expected_revision=0)["sync_revision"]
            # Set duplicate from self.upload('sample.md', note, expected_revision=first)['sync_revision'].
            duplicate = self.upload("sample.md", note, expected_revision=first)[
                "sync_revision"  # Complete the inputs for duplicate.
            ]
            # Verify duplicate matches first.
            self.assertEqual(duplicate, first)
            # Verify rescan.call_count matches 1.
            self.assertEqual(rescan.call_count, 1)
        # Verify (self.notes / 'sample.md').read_bytes() matches note.encode('utf-8').
        self.assertEqual((self.notes / "sample.md").read_bytes(), note.encode("utf-8"))

    # Verify that failed atomic note replacement leaves previous content.
    def test_failed_atomic_note_replacement_leaves_previous_content(self):
        # Set destination from self.notes / 'sample.md'.
        destination = self.notes / "sample.md"
        # Set previous to '#quiz\nTerm:: Existing'.
        previous = "#quiz\nTerm:: Existing"
        # Call upload with destination.name.
        self.upload(destination.name, previous)
        # Set replace_file from os.replace.
        replace_file = os.replace

        # Replace.
        def replace(source, target):
            # Enforce the following requirement: injected replacement failure
            if Path(target) == destination:
                # Report OSError.
                raise OSError("injected replacement failure")
            # Call replace_file with source.
            replace_file(source, target)

        # Keep patch('quiz_backend.api.os.replace', side_effect=replace), self.assertRaises(OSError) active for this block.
        with (
            patch("quiz_backend.api.os.replace", side_effect=replace),  # Supply side_effect.
            self.assertRaises(OSError),
        ):
            # Call upload with destination.name.
            self.upload(destination.name, "#quiz\nTerm:: New")
        # Verify destination.read_text(encoding='utf-8') matches previous.
        self.assertEqual(destination.read_text(encoding="utf-8"), previous)
        # Verify list(self.notes.iterdir()) matches [destination].
        self.assertEqual(list(self.notes.iterdir()), [destination])

    # Verify that manifest recovers index after a note was already deleted.
    def test_manifest_recovers_index_after_a_note_was_already_deleted(self):
        # Set revision from self.upload('sample.md', '#quiz\nTerm:: Existing')['sync_revision'].
        revision = self.upload("sample.md", "#quiz\nTerm:: Existing")["sync_revision"]
        # Unlink the combined value.
        (self.notes / "sample.md").unlink()
        # Use self.connect() to obtain vault.
        self.vault = self.connect()
        # Verify self.vault.stats()['total'] matches 1.
        self.assertEqual(self.vault.stats()["total"], 1)
        # Use self.vault.dispatch(…) to obtain result.
        result = self.vault.dispatch(
            "POST", "/sync/manifest", {"files": [], "expected_revision": revision}  # Supply files, expected_revision.
        )
        # Call assertGreater with result['sync_revision'].
        self.assertGreater(result["sync_revision"], revision)
        # Verify self.vault.stats()['total'] matches 0.
        self.assertEqual(self.vault.stats()["total"], 0)
