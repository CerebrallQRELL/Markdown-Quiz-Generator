"""Subject context, deterministic checks and versioned receipts for reviewed choices."""
import json
import re
from pathlib import PurePosixPath

from ..notes.parser import digest, normalize_text

DISTRACTOR_FORMAT = 'subject-reviewed-v2'
GENERIC_TAGS = {'quiz', 'quizzes', 'study', 'notes', 'note', 'flashcard', 'flashcards', 'review'}


def study_item(row):
    subjects = set()
    for tag in row.get('tags', []):
        parts = [p for p in tag.lstrip('#').casefold().split('/') if p and p not in GENERIC_TAGS]
        if parts and not re.fullmatch(r'\d{4}(?:-\d{2}){0,2}', '/'.join(parts)):
            subjects.add('/'.join(parts))
    return {
        'term': row['term'], 'definition': row['definition'], 'subject_tags': sorted(subjects),
        'note_title': PurePosixPath(row.get('source_file', '')).stem,
        'details': row.get('details', [])[:12],
    }


def context_key(row):
    item = study_item(row)
    return {**item, 'term': normalize_text(item['term']), 'definition': normalize_text(item['definition']),
            'details': [normalize_text(detail) for detail in item['details']]}


def answer_key(text):
    return normalize_text(text).strip().rstrip('.!?').rstrip()


def foreign_choices(row, records):
    """Reject known other-subject answers locally, without disclosing other notes to the model."""
    def subjects(item):
        return {tag.split('/')[0] for tag in study_item(item)['subject_tags']}
    current = subjects(row)
    allowed, foreign = set(), set()
    for other in records:
        if not other.get('active', True):
            continue
        tags = subjects(other)
        distinct = (current.isdisjoint(tags) if current and tags else
                    row.get('source_file') != other.get('source_file'))
        target = foreign if distinct else allowed
        target.update(answer_key(other[key]) for key in ('term', 'definition'))
    return foreign - allowed


def validate_wrong_answers(value, correct, *, blocked=(), exclude=(), reverse=False):
    if not isinstance(value, list) or len(value) != 3 or not all(isinstance(v, str) for v in value):
        raise ValueError('Expected exactly three plain-text distractors.')
    choices = [v.strip() for v in value]
    for choice in choices:
        if not answer_key(choice) or not any(c.isalnum() for c in choice):
            raise ValueError('Expected three nonempty distractors.')
        if reverse and (re.search(r'[,;:]\s|\s[—–]\s|[.!?]$|\s\((?:which|a |an |the )', choice, re.I)
                        or len(choice.split()) > 12):
            raise ValueError('Return only term names, without explanations or sentences.')
        if (len(choice) > 600
                or re.search(r'[\r\n`]|\*\*|\[\[|!?(?:\[.*?\])\(|<[^>]+>', choice)
                or re.match(r'^(?:[\[{"\x27]|[-*•]\s|(?:[A-Da-d]|\d+)[.)]\s)', choice)):
            raise ValueError('Each distractor must be one unformatted answer.')
    keys = {answer_key(v) for v in choices}
    if len(keys) != 3 or '' in keys or answer_key(correct) in keys:
        raise ValueError('Duplicate distractors or correct answer.')
    if keys.intersection(blocked):
        raise ValueError('Choice belongs to a different subject in the vault.')
    if keys.intersection(answer_key(v) for v in exclude):
        raise ValueError('Distractor repeats a previously displayed answer.')
    return choices


def answer_field(reverse):
    return 'reverse_wrong_answers' if reverse else 'wrong_answers'


def receipt(row, reverse, choices):
    return digest(json.dumps([DISTRACTOR_FORMAT, context_key(row), reverse, choices], ensure_ascii=False))


def store_answers(row, reverse, choices):
    field = answer_field(reverse)
    row.update({field: choices, field + '_receipt': receipt(row, reverse, choices),
                'distractor_format': DISTRACTOR_FORMAT})


def cached_answers(row, reverse=False, *, blocked=()):
    field = answer_field(reverse)
    choices = validate_wrong_answers(row.get(field), row['term' if reverse else 'definition'], blocked=blocked, reverse=reverse)
    if row.get('distractor_format') != DISTRACTOR_FORMAT or row.get(field + '_receipt') != receipt(row, reverse, choices):
        raise ValueError('Distractors have no matching semantic review for this note and direction.')
    return choices
