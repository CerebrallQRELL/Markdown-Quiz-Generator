"""Eligibility and filters for saved terms and Python blocks; no generation."""
# Use Counter from collections.
from collections import Counter
# Use date from datetime.
from datetime import date
# Use Literal, TypedDict from typing.
from typing import Literal, TypedDict

# Use digest, normalize_code from notes.parser.
from ..notes.parser import digest, normalize_code
# Use priority from spaced_repetition.
from .spaced_repetition import priority


# Define Quiz Filters.
class QuizFilters(TypedDict, total=False):
    # Declare the quiz type field.
    quiz_type: Literal['multiple-choice', 'coding']
    # Declare the tags field.
    tags: list[str]
    # Declare the exclude tags field.
    exclude_tags: list[str]
    # Declare the date from field.
    date_from: str
    # Declare the date to field.
    date_to: str
    # Declare the source file field.
    source_file: str
    # Declare the due only field.
    due_only: bool
    # Declare the question ids field.
    question_ids: list[str]
    # Declare the term ids field.
    term_ids: list[str]  # Older HTTP clients use this name.
    # Declare the code hash field.
    code_hash: str
    regenerate_code: bool
    # Declare the occurrence field.
    occurrence: int
    # Declare the difficulty field.
    difficulty: Literal['easy', 'medium', 'hard']
    # Declare the direction field.
    direction: Literal['random', 'forward', 'reverse', 'source']
    # Declare the length field.
    length: int | Literal['all', 'until']
    # Declare the python imports field.
    python_imports: str
    # Declare the coding model field.
    coding_model: bool
    coding_options: dict
    # Declare the model field.
    model: str
    # Declare the provider field.
    provider: Literal['ollama', 'api']
    # Declare the api url field.
    api_url: str
    # Declare the api model field.
    api_model: str


# Tag key.
def _tag_key(tag: str) -> str:
    # Return tag.lstrip('#').casefold().
    return tag.lstrip('#').casefold()


def filter_tags(records, tags=(), match='any'):
    """The CLI also uses this filter, without requiring the Obsidian #quiz tag."""
    # Enforce the following requirement: Tag match must be any or all.
    if match not in ('any', 'all'):
        # Report Value Error.
        raise ValueError('Tag match must be any or all.')
    # Collect selected from tags.
    selected = {_tag_key(tag) for tag in tags}
    # Prepare result for this operation.
    result = []
    # Read each record from records.
    for record in records:
        # Take this branch when not record.get('active', True).
        if not record.get('active', True):
            # Advance to the next iteration.
            continue
        # Collect available from record.get('tags', []).
        available = {_tag_key(tag) for tag in record.get('tags', [])}
        # Choose matches based on match == 'any'.
        matches = bool(selected & available) if match == 'any' else selected <= available
        # Take this branch when not selected or matches.
        if not selected or matches:
            # Append record to result.
            result.append(record)
    # Return result.
    return result


def tag_index(records) -> tuple[dict[str, str], Counter[str]]:
    """Return one stable display spelling and a per-record count for each tag key."""
    # Prepare labels for this operation.
    labels: dict[str, str] = {}
    # Use Counter() to obtain counts.
    counts: Counter[str] = Counter()
    # Read each row from records.
    for row in records:
        # Take this branch when not row.get('active', True).
        if not row.get('active', True):
            # Advance to the next iteration.
            continue
        # Collect distinct items in keys.
        keys = set()
        # Read each tag from row.get('tags', []).
        for tag in row.get('tags', []):
            # Use _tag_key(tag) to obtain key.
            key = _tag_key(tag)
            # Take this branch when not key.
            if not key:
                # Advance to the next iteration.
                continue
            # Use tag.lstrip('#') to obtain label.
            label = tag.lstrip('#')
            # Pick the same display spelling regardless of note scan order.
            labels[key] = min(labels.get(key, label), label)
            # Call keys.add with key.
            keys.add(key)
        # Call counts.update with keys.
        counts.update(keys)
    # Return (labels, counts).
    return labels, counts


# Available tags.
def available_tags(records) -> list[str]:
    # Use tag_index(records) to obtain (labels, _).
    labels, _ = tag_index(records)
    # Return [labels[key] for key in sorted(labels)].
    return [labels[key] for key in sorted(labels)]


def catalog_selection(tags: list[str], labels: dict[str, str]) -> list[str]:
    """Resolve known labels and preserve custom filter tags using Python's case folding."""
    # Prepare matches for this operation.
    matches = {}
    # Read each tag from tags.
    for tag in tags:
        # Use _tag_key(tag) to obtain key.
        key = _tag_key(tag)
        # Take this branch for usable non-reserved tags.
        if key and key != 'quiz':
            # Preserve a custom tag when it is not present in the source catalog.
            matches[key] = labels.get(key, tag.strip().removeprefix('#').strip())
    # Return list(matches.values()).
    return list(matches.values())


# Eligible.
def eligible(backend, kind='multiple-choice', *, filters=None):
    # Enforce the following requirement: Choose Multiple Choice or Coding.
    if kind not in ('multiple-choice', 'coding'):
        # Report Value Error.
        raise ValueError('Choose Multiple Choice or Coding.')
    # Choose rows based on kind == 'multiple-choice'.
    rows = backend.terms if kind == 'multiple-choice' else backend.codes
    # Inline practice opts in to one note; the block hash and occurrence are matched below.
    if kind == 'coding' and filters and filters.get('source_file') and filters.get('code_hash'):
        return [row for row in rows if row.get('active') and row['source_file'] == filters['source_file']]
    return [row for row in rows if row.get('active') and
            'quiz' in {_tag_key(tag) for tag in row.get('tags', [])}]


def filter_questions(backend, filters: QuizFilters):
    """Apply one pipeline for catalog counts, session starts and later questions."""
    # Use filters.get('quiz_type', 'multiple-choice') to obtain kind.
    kind = filters.get('quiz_type', 'multiple-choice')
    # Use _selected_tags(filters.get('tags', [])) to obtain included.
    included = _selected_tags(filters.get('tags', []))
    # Use _selected_tags(filters.get('exclude_tags', [])) to obtain excluded.
    excluded = _selected_tags(filters.get('exclude_tags', []))
    # Enforce the following requirement: A tag cannot be both included and excluded.
    if included & excluded:
        # Report Value Error.
        raise ValueError('A tag cannot be both included and excluded.')
    # Use filter_tags(eligible(backend, kind), included) to obtain rows.
    rows = filter_tags(eligible(backend, kind, filters=filters), included)
    # Collect rows from rows.
    rows = [row for row in rows if not excluded.intersection(_tag_key(tag) for tag in row['tags'])]
    # Handle Value Error, Type Error during this operation.
    try:
        # Choose start based on filters.get('date_from').
        start = date.fromisoformat(filters['date_from']) if filters.get('date_from') else None
        # Choose end based on filters.get('date_to').
        end = date.fromisoformat(filters['date_to']) if filters.get('date_to') else None
    except (ValueError, TypeError):  # Handle (ValueError, TypeError) from the preceding operation.
        # Report Value Error.
        raise ValueError('Use dates in YYYY-MM-DD format.')
    # Enforce the following requirement: Start date must be on or before end date.
    if start and end and start > end:
        # Report Value Error.
        raise ValueError('Start date must be on or before end date.')

    # Take this branch when start or end.
    if start or end:
        # Collect rows from rows.
        rows = [row for row in rows if _has_date(row['tags'], start, end)]
    # Take this branch when filters.get('source_file').
    if filters.get('source_file'):
        # Collect rows from rows.
        rows = [row for row in rows if row['source_file'] == filters['source_file']]
    # Take this branch when filters.get('due_only').
    if filters.get('due_only'):
        # Collect rows from rows.
        rows = [row for row in rows if priority(row) <= 1]
    # Use filters.get('question_ids', filters.get('term_ids')) to obtain identities.
    identities = filters.get('question_ids', filters.get('term_ids'))
    # Take this branch when identities.
    if identities:
        # Collect rows from rows.
        rows = [row for row in rows if row['source_id'] in identities]
    # Take this branch when kind == 'coding' and filters.get('code_hash').
    if kind == 'coding' and filters.get('code_hash'):
        # Collect rows from rows.
        rows = [row for row in rows if digest(normalize_code(row['original_code'])) == filters['code_hash']
                and row.get('occurrence', 1) == filters.get('occurrence', 1)]  # Complete the inputs for rows.
    # Difficulty selects generated blanks, not a subset of source programs.
    if filters.get('difficulty', 'medium') not in ('easy', 'medium', 'hard'):
        # Report Value Error.
        raise ValueError('Difficulty must be easy, medium, or hard.')
    # Return rows.
    return rows


# Selected tags.
def _selected_tags(values):
    # Enforce the following requirement: Tags must be a list of strings.
    if not isinstance(values, list) or not all(isinstance(tag, str) for tag in values):
        # Report Value Error.
        raise ValueError('Tags must be a list of strings.')
    # Return {_tag_key(tag) for tag in values} - {'quiz'}.
    return {_tag_key(tag) for tag in values} - {'quiz'}


# Has date.
def _has_date(tags, start, end):
    # Read each tag from tags.
    for tag in tags:
        # Handle Value Error during this operation.
        try:
            # Use date.fromisoformat(tag.removeprefix('date/').replace('/', '-')) to obtain day.
            day = date.fromisoformat(tag.removeprefix('date/').replace('/', '-'))
        except ValueError:  # Handle ValueError from the preceding operation.
            # Advance to the next iteration.
            continue
        # Take this branch when (not start or day >= start) and (not end or day <= end).
        if (not start or day >= start) and (not end or day <= end):
            # Return True.
            return True
    # Return False.
    return False
