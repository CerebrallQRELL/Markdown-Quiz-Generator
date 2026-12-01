"""Atomic JSON writes and source synchronization. One writer at a time for this MVP."""
# Use deepcopy from copy.
from copy import deepcopy
# Use datetime, timezone from datetime.
from datetime import datetime, timezone
# Load json.
import json
# Load logging.
import logging
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Load tempfile.
import tempfile
# Load shutil.
import shutil
# Use TypedDict from typing.
from typing import TypedDict

# Use logging.getLogger(__name__) to obtain log.
from ..quiz.distractors import DISTRACTOR_FORMAT, answer_field, cached_answers, context_key

log = logging.getLogger(__name__)


class ProgressRecord(TypedDict):
    """Study history shared by saved terms and code examples. Dates are stored as text so JSON can preserve them."""
    # Declare the mastery field.
    mastery: int
    # Declare the correct count field.
    correct_count: int
    # Declare the incorrect count field.
    incorrect_count: int
    # Declare the last seen field.
    last_seen: str | None
    # Declare the next review field.
    next_review: str | None
    # Declare the history field.
    history: list[dict]


def reset_quiz_data(data_path, kind='all'):
    """Back up existing quiz JSON bytes, then clear selected collections.

    Works even when a quiz JSON file is corrupt; settings are preserved.
    """
    # Prepare choices for this operation.
    choices = {'terms': ['terms.json'], 'code': ['code_quizzes.json'],
               'all': ['terms.json', 'code_quizzes.json']}  # Supply all.
    # Enforce the following requirement: Reset target must be terms, code, or all.
    if kind not in choices:
        # Report Value Error.
        raise ValueError('Reset target must be terms, code, or all.')
    # Use Path(data_path).resolve() to obtain root.
    root = Path(data_path).resolve()
    # Call root.mkdir().
    root.mkdir(parents=True, exist_ok=True)
    # Resolve the path for backup.
    backup = Path(tempfile.mkdtemp(prefix='reset-backup-', dir=root))
    # Finish every backup before clearing any collection. Copy raw bytes so a
    # damaged JSON file can still be recovered after the reset.
    for filename in choices[kind]:
        # Set source from root / filename.
        source = root / filename
        # Take this branch when source.exists().
        if source.exists():
            # Call shutil.copy2 with source.
            shutil.copy2(source, backup / filename)
    # Read each filename from choices[kind].
    for filename in choices[kind]:
        # Call write_json with root / filename.
        write_json(root / filename, [])
    # Return backup.
    return backup


def timestamp():
    """Return the current UTC time as text suitable for a JSON record."""
    # Return datetime.now(timezone.utc).isoformat().
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, expected_type=list):
    """Decode UTF-8 JSON at path and check its expected_type. A missing file yields an empty instance. Invalid records and read errors raise ValueError before callers can overwrite them."""
    # Take this branch when not path.exists().
    if not path.exists():
        # Return expected_type().
        return expected_type()
    # Handle OSError, Value Error during this operation.
    try:
        # Decode the JSON into result.
        result = json.loads(path.read_text(encoding="utf-8"))
        # Take this branch when not isinstance(result, expected_type).
        if not isinstance(result, expected_type):
            # Report Value Error.
            raise ValueError(f"Expected {expected_type.__name__}")
        # Take this branch when expected_type is list.
        if expected_type is list:
            # Check the shared record shape here. load_records checks fields
            # specific to terms and code quizzes.
            for row in result:
                # Enforce the following requirement: Invalid saved record
                if not isinstance(row, dict) or not isinstance(row.get("source_id"), str):
                    # Report Value Error.
                    raise ValueError("Invalid saved record")
                # Read each key from ('mastery', 'correct_count', 'incorrect_count').
                for key in ("mastery", "correct_count", "incorrect_count"):
                    # An exact type check rejects JSON booleans as counters.
                    if key in row and (type(row[key]) is not int or row[key] < 0):
                        # Report Value Error.
                        raise ValueError(f"Invalid {key}")
                # Read each key from ('tags', 'wrong_answers', 'history', 'previous_generation_hashes').
                for key in ("tags", "history", "previous_generation_hashes"):
                    # Take this branch when key in row and (not isinstance(row[key], list)).
                    if key in row and not isinstance(row[key], list):
                        # Report Value Error.
                        raise ValueError(f"Invalid {key}")
        # Return result.
        return result
    except (OSError, ValueError) as exc:  # Handle (OSError, ValueError) from the preceding operation.
        # Refuse to overwrite unreadable data; the CLI can still exit cleanly.
        raise ValueError(f"Cannot read {path}: {exc}. Repair or move this file before retrying.") from exc


def write_json(path: Path, data):
    """Serialize data beside path, flush it to disk, then replace the destination. Remove the temporary file even if encoding or replacement fails."""
    # Call path.parent.mkdir().
    path.parent.mkdir(parents=True, exist_ok=True)
    # Keep the temporary file on the destination filesystem for atomic replacement.
    handle, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    # Ensure cleanup runs on every exit.
    try:
        # Keep os.fdopen(handle, 'w', encoding='utf-8') active for this block.
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            # Call json.dump with data.
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            # Write the text to stream.
            stream.write("\n")
            # Flush stream.
            stream.flush()
            # Call os.fsync with stream.fileno().
            os.fsync(stream.fileno())
        # Call os.replace with temporary.
        os.replace(temporary, path)
    finally:  # Finish cleanup even if the operation raises an exception.
        # Take this branch when os.path.exists(temporary).
        if os.path.exists(temporary):
            # Unlink os.
            os.unlink(temporary)


def collection_path(data_path: str | Path, kind: str) -> Path:
    """Resolve the persisted collection consistently for both reads and writes."""
    # Return Path(data_path) / ('terms.json' if kind == 'term' else 'code_quizzes.json').
    return Path(data_path) / ('terms.json' if kind == 'term' else 'code_quizzes.json')


def load_records(data_path, kind):
    """Read a collection and reject damaged source/cache fields before mutation."""
    # Choose fields based on kind == 'term'.
    fields = ('term', 'definition', 'term_hash', 'definition_hash') if kind == 'term' else ('language', 'original_code')
    # Read stored JSON into records.
    path = collection_path(data_path, kind)
    records = read_json(path)
    repaired = False
    # Read each row from records.
    for row in records:
        # Enforce the following requirement: Saved quiz records have missing or invalid source fields. Repair the JSON data before retrying.
        if not all(isinstance(row.get(key), str) for key in ('source_file', *fields)):
            # Report Value Error.
            raise ValueError('Saved quiz records have missing or invalid source fields. Repair the JSON data before retrying.')
        # Enforce the following requirement: Saved tags must be strings.
        if not all(isinstance(tag, str) for tag in row.get('tags', [])):
            # Report Value Error.
            raise ValueError('Saved tags must be strings.')
        # Enforce the following requirement: Saved quiz history is invalid.
        if not all(isinstance(event, dict) and isinstance(event.get('correct'), bool)
                   for event in row.get('history', [])):
            # Report Value Error.
            raise ValueError('Saved quiz history is invalid.')
        # A cached generation is reusable only when all exercise fields are present.
        if row.get('generation_hash') and not all(isinstance(row.get(key), str)
                for key in ('generated_code', 'blank_code', 'answer', 'expected_output', 'difficulty')):
            # Report Value Error.
            raise ValueError('Saved code quiz is incomplete. Repair the JSON data before retrying.')
        if kind == 'term':
            previous = row.copy()
            for reverse in (False, True):
                field = answer_field(reverse)
                try:
                    cached_answers(row, reverse)
                except ValueError:
                    if row.get(field) or row.get(field + '_receipt'):
                        log.info('Invalidated %s for %s', field, row['source_id'])
                    row[field] = []
                    row.pop(field + '_receipt', None)
            if row.get('distractor_format') != DISTRACTOR_FORMAT:
                row.pop('generation_failed_version', None)
                row.pop('generation_version', None)
            row['distractor_format'] = DISTRACTOR_FORMAT
            repaired |= previous != row
    if repaired:
        write_json(path, records)
    return records


def progress_fields() -> ProgressRecord:
    """Return fresh counters, dates and a separate empty history list for one newly discovered item."""
    # Return dict(…).
    return dict(mastery=0, correct_count=0, incorrect_count=0,
                last_seen=None, next_review=None, history=[])  # Supply last_seen, next_review, history.


def sync_records(existing, parsed, *, kind="term", scanned_files=None, failed_files=()):
    """Return synchronized copies. A partial scan only deactivates its own files.

    None means a complete vault scan; unreadable files retain their old records.
    """
    # Stage the merge on copies so nested study history stays detached from the input.
    records = {row["source_id"]: deepcopy(row) for row in existing}
    # Collect distinct items in seen.
    seen = set()
    # Read each source from parsed.
    for source in parsed:
        # Set identity from source['source_id'].
        identity = source["source_id"]
        # Call seen.add with identity.
        seen.add(identity)
        # Use records.get(identity) to obtain row.
        row = records.get(identity)
        # Take this branch when row is None.
        if row is None:
            # Choose row based on kind == 'term'.
            row = {**progress_fields(), "wrong_answers": [], "reverse_wrong_answers": [], "distractor_format": DISTRACTOR_FORMAT} if kind == "term" else {
                **progress_fields(), "previous_generation_hashes": []}  # Supply previous_generation_hashes.
            # Set records[identity] from row.
            records[identity] = row
            # Call log.info with 'New %s: %s'.
            log.info("New %s: %s", kind, source["source_file"])
        # Take this branch when kind == 'term' and row.get('definition_hash') != source['definition_hash'].
        elif kind == "term" and row.get("definition_hash") != source["definition_hash"]:
            # A revised answer invalidates its distractors and makes the term due now.
            row["wrong_answers"] = []
            # Use max(0, row.get('mastery', 0) - 2) to obtain row['mastery'].
            row["mastery"] = max(0, row.get("mastery", 0) - 2)
            # Use timestamp() to obtain row['next_review'].
            row["next_review"] = timestamp()
            # Set row['needs_regeneration'] to True.
            row["needs_regeneration"] = True
            # Call log.info with 'Changed definition: %s'.
            log.info("Changed definition: %s", source["term"])
        # Take this branch when kind == 'code' and row.get('code_hash') != source['code_hash'].
        elif kind == "code" and row.get("code_hash") != source["code_hash"]:
            # A literal can change while still matching its old inline lookup ID.
            # Drop the obsolete generated exercise but keep study progress.
            previous = row.pop("generation_hash", None)
            # Take this branch when previous and previous not in row.setdefault('previous_generation_hashes', []).
            if previous and previous not in row.setdefault("previous_generation_hashes", []):
                # Append previous to row['previous_generation_hashes'].
                row["previous_generation_hashes"].append(previous)
            # Read each key from ('generated_code', 'blank_code', 'answer', 'expected_output', 'difficulty').
            for key in ("generated_code", "blank_code", "answer", "expected_output", "difficulty", "variation_pool", "test_cases"):
                # Remove key from row.
                row.pop(key, None)
        # Take this branch when kind == 'term' and 'details' not in source.
        if kind == "term" and "term" in row and context_key(row) != context_key(source):
            for field in ("wrong_answers", "reverse_wrong_answers"):
                row[field] = []
                row.pop(field + "_receipt", None)
            row.pop("generation_version", None)
            row.pop("generation_failed_version", None)
        if kind == "term" and "details" not in source:
            # Remove 'details' from row.
            row.pop("details", None)
        # Call row.update with source.
        row.update(source)
        # A rediscovered item becomes active again with its study history intact.
        row["active"] = True
        # Remove 'deleted_at' from row.
        row.pop("deleted_at", None)
    # Read each (identity, row) from records.items().
    for identity, row in records.items():
        # An absent item only counts as deleted if its file could be checked.
        in_scope = scanned_files is None or row["source_file"] in scanned_files
        # Take this branch when the values of in_scope, identity, seen, failed_files.
        if identity not in seen and in_scope and row["source_file"] not in failed_files and row.get("active", True):
            # Call row.update().
            row.update(active=False, deleted_at=timestamp())
            # Call log.info with 'Inactive %s: %s'.
            log.info("Inactive %s: %s", kind, row["source_file"])
    # Return list(records.values()).
    return list(records.values())


def sync_terms(existing, parsed, **kwargs):
    """Merge parsed term rows with existing progress, forwarding scan scope and unreadable files to sync_records."""
    # Return sync_records(existing, parsed, kind='term', **kwargs).
    return sync_records(existing, parsed, kind="term", **kwargs)


# Run the entry point when this file is launched directly.
if __name__ == "__main__":
    # Load subprocess.
    import subprocess
    # Load sys.
    import sys

    # Let unittest load the project from its root even when this file is run elsewhere.
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_storage.py"],  # Complete the inputs for result.
        cwd=Path(__file__).resolve().parents[2],  # Supply cwd.
    )
    # Take this branch when result.returncode == 0.
    if result.returncode == 0:
        # Show 'Storage tests passed.' in the terminal.
        print("Storage tests passed.")
    # Report System Exit.
    raise SystemExit(result.returncode)
