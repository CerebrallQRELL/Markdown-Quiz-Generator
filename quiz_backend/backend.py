"""Saved collections, Markdown synchronization and the compatible CLI operations."""
# Load logging.
import logging

# Use generate_code_quiz, grade_answer from quiz.code_quiz.
from .quiz.code_quiz import generate_code_quiz, grade_answer
# Use scan_vault, code_identity, digest, normalize_text from notes.parser.
from .notes.parser import scan_vault, code_identity, digest, normalize_text
# Use record_answer, reset_mastery from quiz.spaced_repetition.
from .quiz.spaced_repetition import record_answer, reset_mastery
# Use collection_path, load_records, write_json, sync_records from notes.storage.
from .notes.storage import collection_path, load_records, write_json, sync_records
# Use build_question, generate_wrong_answers from quiz.term_quiz.
from .quiz.term_quiz import build_question, generate_wrong_answers
from .quiz.distractors import foreign_choices


class QuizBackend:
    """One shared settings object and two collections; no terminal dependencies."""

    def __init__(self, settings):
        """Load both JSON collections from the data directory named by settings. Invalid saved data stops startup."""
        # Set settings from settings.
        self.settings = settings
        # Use load_records(settings.data_path, 'term') to obtain terms.
        self.terms = load_records(settings.data_path, 'term')
        # Use load_records(settings.data_path, 'code') to obtain codes.
        self.codes = load_records(settings.data_path, 'code')

    def save(self, kind):
        """Write the in-memory collection for kind (term or code) to its configured JSON file."""
        # Choose rows based on kind == 'term'.
        rows = self.terms if kind == 'term' else self.codes
        # Call write_json with collection_path(self.settings.data_path, kind).
        write_json(collection_path(self.settings.data_path, kind), rows)

    def publish_generation(self, kind, record, version, generated):
        """Persist a generation result while the caller holds the vault lock."""
        # Use record.copy() to obtain previous.
        previous = record.copy()
        # Take this branch when generated is None.
        if generated is None:
            # Set record['generation_failed_version'] from version.
            record['generation_failed_version'] = version
        else:  # Use the alternative path when the preceding condition does not apply.
            # Call record.update with generated.
            record.update(generated, generation_version=version)
            # Remove 'needs_regeneration' from record.
            record.pop('needs_regeneration', None)
            # Remove 'generation_failed_version' from record.
            record.pop('generation_failed_version', None)
        # Handle OSError, Value Error during this operation.
        try:
            # Call save with kind.
            self.save(kind)
        except (OSError, ValueError):  # Handle (OSError, ValueError) from the preceding operation.
            # A failed atomic save must leave both the stored and live record usable.
            record.clear()
            # Call record.update with previous.
            record.update(previous)
            # Report the original error.
            raise

    def rescan(self, files=None, regenerate_changed=True):
        """Index notes and write only collections whose persisted state changed."""
        # Use scan_vault(self.settings.vault_path, files) to obtain (terms, codes, scope, failed).
        terms, codes, scope, failed = scan_vault(self.settings.vault_path, files)
        # Build the mapping for options.
        options = dict(scanned_files=scope, failed_files=failed)
        # Read each (kind, attribute, sources) from (('term', 'terms', terms), ('code', 'codes', codes)).
        for kind, attribute, sources in (('term', 'terms', terms), ('code', 'codes', codes)):
            # Use getattr(self, attribute) to obtain previous.
            previous = getattr(self, attribute)
            # Use sync_records(previous, sources, kind=kind, **options) to obtain indexed.
            indexed = sync_records(previous, sources, kind=kind, **options)
            # Use collection_path(self.settings.data_path, kind) to obtain path.
            path = collection_path(self.settings.data_path, kind)
            # Take this branch when indexed != previous or not path.is_file().
            if indexed != previous or not path.is_file():
                # Keep live state aligned with the file if an atomic replace fails.
                write_json(path, indexed)
                # Call setattr with self.
                setattr(self, attribute, indexed)
        # Collect errors from sorted(failed).
        errors = [f'Unreadable Markdown: {path}' for path in sorted(failed)]
        # Save the invalidation before requesting the local model. A failed request
        # remains pending and is retried on rescan or when this term is questioned.
        if not regenerate_changed:
            # Return errors.
            return errors
        # Read each row from terms.
        for row in self.terms:
            # Take this branch when row.get('active') and row.get('needs_regeneration').
            if row.get('active') and row.get('needs_regeneration'):
                # Handle Value Error, Runtime Error during this operation.
                try:
                    # Call regenerate_term with row.
                    self.regenerate_term(row)
                except (ValueError, RuntimeError) as exc:  # Handle (ValueError, RuntimeError) from the preceding operation.
                    # Append f"{row['term']}: {exc}" to errors.
                    errors.append(f"{row['term']}: {exc}")
        # Return errors.
        return errors

    def rename_source(self, old_path, new_path):
        """Move stable identities with a note, preserving caches and study progress."""
        # Read each (kind, rows) from (('term', self.terms), ('code', self.codes)).
        for kind, rows in (('term', self.terms), ('code', self.codes)):
            # Prepare updates for this operation.
            updates = []
            # Read each row from rows.
            for row in rows:
                # Take this branch when row['source_file'] != old_path.
                if row['source_file'] != old_path:
                    # Advance to the next iteration.
                    continue
                # Choose identity based on kind == 'term'.
                identity = (digest(f"{new_path}:{normalize_text(row['term'])}") if kind == 'term'
                            else code_identity(new_path, row['original_code'], row.get('occurrence', 1)))  # Complete the inputs for identity.
                # Append (row, identity) to updates.
                updates.append((row, identity))
            # A previous inactive incarnation of the destination must not shadow this rename.
            moving = {id(row) for row, _ in updates}
            # Collect targets from updates.
            targets = {identity for _, identity in updates}
            # Collect rows[:] from rows.
            rows[:] = [row for row in rows if row['source_id'] not in targets or id(row) in moving]
            # Read each (row, identity) from updates.
            for row, identity in updates:
                # Call row.update().
                row.update(source_file=new_path, source_id=identity)
            # Call save with kind.
            self.save(kind)
        # Return self.rescan([new_path], regenerate_changed=False).
        return self.rescan([new_path], regenerate_changed=False)

    def regenerate_term(self, record, *, exclude=()):
        """Replace the wrong choices on record using the configured model, then save the term collection."""
        # Call generate_wrong_answers with record.
        generate_wrong_answers(record, self.settings, exclude=exclude, blocked=foreign_choices(record, self.terms))
        # Call save with 'term'.
        self.save('term')

    def term_question(self, record, direction='random', pool=None):
        """Build and return choices for record in the requested direction. pool limits reverse choices. Save any newly cached definitions."""
        # Use build_question(…) to obtain question.
        question = build_question(record, self.terms if pool is None else pool, self.settings,
                                  direction, cache=self.terms)  # Supply cache.
        # Call save with 'term'.
        self.save('term')
        # Return question.
        return question

    def answer_term(self, question, index):
        """Grade the zero-based index against the prepared question and save its progress. Return whether it matched. Out-of-range or noninteger choices raise ValueError."""
        # Enforce the following requirement: Answer index is out of range.
        if type(index) is not int or not 0 <= index < len(question['choices']):
            # Report Value Error.
            raise ValueError('Answer index is out of range.')
        # Use next((r for r in self.terms if r['source_id'] == question['source_id'])) to obtain record.
        record = next(r for r in self.terms if r['source_id'] == question['source_id'])
        # Set correct from index == question['correct_index'].
        correct = index == question['correct_index']
        # Call record_answer with record.
        record_answer(record, correct, direction=question['direction'])
        # Call save with 'term'.
        self.save('term')
        # Return correct.
        return correct

    def code_question(self, record, difficulty, regenerate=False):
        """Present a fresh blank configuration from the shared validated variation pool."""
        generate_code_quiz(record, self.settings, difficulty, fresh=regenerate)
        self.save('code')
        return record

    def answer_code(self, record, answer):
        """Grade answer against the exercise in record, save the outcome and return the correctness flag and grading result."""
        # Use grade_answer(record, answer, self.settings) to obtain (correct, result).
        correct, result = grade_answer(record, answer, self.settings)
        # Call record_answer with record.
        record_answer(record, correct, generation_hash=record['generation_hash'])
        # Call save with 'code'.
        self.save('code')
        # Return (correct, result).
        return correct, result

    def reset(self, record, kind='term'):
        """Clear mastery and the due date on record, then save its collection (terms by default)."""
        # Call reset_mastery with record.
        reset_mastery(record)
        # Call save with kind.
        self.save(kind)
        # Call logging.getLogger(__name__).info with 'Reset mastery: %s'.
        logging.getLogger(__name__).info('Reset mastery: %s', record['source_id'])
