import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from quiz_backend.migrate import import_vault


class LegacyStudyMigration(unittest.TestCase):
    def test_atomic_copy_keeps_history_and_refuses_conflicts(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'legacy'
            source.mkdir()
            records = json.dumps([{'mastery': 4, 'next_review': '2030-01-01', 'history': [True]}]).encode()
            (source / 'terms.json').write_bytes(records)
            (source / 'sessions.json').write_text('invalid')
            with self.assertRaises(ValueError):
                import_vault(source, root / 'new', 'key')
            (source / 'sessions.json').write_text('{}')
            target = import_vault(source, root / 'new', 'key')
            self.assertEqual((target / 'terms.json').read_bytes(), records)
            with self.assertRaises(FileExistsError):
                import_vault(source, root / 'new', 'key')
            self.assertEqual((source / 'terms.json').read_bytes(), records)

    def test_first_upload_reuses_old_question_identity_and_schedule(self):
        from quiz_backend.api import QuizAPI
        from quiz_backend.backend import QuizBackend
        from quiz_backend.config import Settings

        with TemporaryDirectory() as directory:
            root = Path(directory)
            notes = root / 'original'
            notes.mkdir()
            content = '#quiz\nA:: One\nB:: Two\nC:: Three\nD:: Four'
            (notes / 'lesson.md').write_text(content)
            legacy = QuizBackend(Settings(vault_path=str(notes), data_path=str(root / 'legacy')))
            legacy.rescan(regenerate_changed=False)
            original = legacy.terms[0]
            question = legacy.term_question(original, 'reverse')
            legacy.answer_term(question, question['correct_index'])
            import_vault(root / 'legacy', root / 'study', 'saved-key')
            service = QuizAPI(QuizBackend(Settings(vault_path=str(notes), data_path=str(root / 'study'))))
            identity = service.connect_vault({'vault_key': 'saved-key'})['vault_id']
            vault = service.vaults[identity]
            vault.dispatch('POST', '/sync/file', {'source_file': 'lesson.md', 'content': content})
            restored = next(row for row in vault.backend.terms if row['source_id'] == original['source_id'])
            for field in ('mastery', 'next_review', 'history', 'correct_count'):
                self.assertEqual(restored[field], original[field])
