"""Question construction and cached distractors, independent of the CLI."""
# Load json.
import json
# Load logging.
import logging
# Load random.
import random
import re

# Use request_json from services.ollama.
from ..services.ollama import request_json
# Use normalize_text from notes.parser.
from ..notes.storage import DISTRACTOR_FORMAT
from ..notes.parser import normalize_text
# Compatibility import for existing callers; new code uses selection.py.
from .selection import filter_tags

# Prepare WRONG_SCHEMA for this operation.
WRONG_SCHEMA = {"type": "object", "required": ["wrong_answers"], "properties": {
    "wrong_answers": {"type": "array", "minItems": 3, "maxItems": 3, "items": {"type": "string"}}}}  # Supply wrong_answers, type, minItems, maxItems.


def _answer_key(text: str) -> str:
    return normalize_text(text).rstrip('.!?').rstrip()


def validate_wrong_answers(value, definition: str) -> list[str]:
    """Validate plain definitions before they can be shown or cached."""
    # Enforce the following requirement: Expected exactly three nonempty wrong definitions.
    if not isinstance(value, list) or len(value) != 3 or not all(isinstance(v, str) for v in value):
        # Report Value Error.
        raise ValueError('Expected exactly three nonempty wrong definitions.')
    for answer in value:
        # Models sometimes put escaped objects or arrays inside the schema's strings.
        candidate = answer.strip().lstrip('`').lstrip()
        candidate = re.sub(r'^json\s+', '', candidate, flags=re.IGNORECASE)
        if re.match(r"""^(?:\{\s*\\?["']|\[\s*(?:\{|\\?["']))""", candidate):
            raise ValueError('Each wrong answer must be one plain-text definition.')
        if candidate.startswith(('{', '[')):
            try:
                structured = json.loads(candidate)
            except ValueError:
                continue
            if isinstance(structured, (dict, list)):
                raise ValueError('Each wrong answer must be one plain-text definition.')
    # Markdown formatting can make a provider answer look nonempty before normalization.
    normalized = [_answer_key(answer) for answer in value]
    # Enforce the following requirement: Expected exactly three nonempty wrong definitions.
    if not all(normalized):
        # Report Value Error.
        raise ValueError('Expected exactly three nonempty wrong definitions.')
    # Use normalize_text(definition).rstrip('.!?').rstrip() to obtain correct.
    correct = _answer_key(definition)
    # Enforce the following requirement: Wrong answers duplicate one another or the correct definition.
    if len(set(normalized)) != 3 or correct in normalized:
        # Report Value Error.
        raise ValueError('Wrong answers duplicate one another or the correct definition.')
    # Return [v.strip() for v in value].
    return [v.strip() for v in value]


def generate_wrong_answers(record, settings, request=None, *, exclude=(), reverse=False):
    """Generate three alternatives. Only forward definitions belong in the term cache."""
    pair = {key: record[key] for key in ('term', 'definition')}
    task = ('three related term names with meanings that contradict the clue. '
            'Exclude synonyms and instances of the correct term' if reverse else
            'three related definitions that do not describe the term')
    prompt = (f'Return {task}. Format the wrong_answers array as three distinct plain-text strings.\n'
              + json.dumps(pair, ensure_ascii=False))
    correct = pair['term' if reverse else 'definition']
    excluded = {_answer_key(choice) for choice in exclude}
    fresh = {}
    for attempt in range(3):
        try:
            result = (request or request_json)(settings, prompt, WRONG_SCHEMA)
            for answer in validate_wrong_answers(result.get('wrong_answers'), correct):
                key = _answer_key(answer)
                if key not in excluded:
                    fresh.setdefault(key, answer)
            if len(fresh) < 3:
                raise ValueError('The model repeated previously displayed choices.')
            answers = list(fresh.values())[:3]
            if not reverse:
                record.update(wrong_answers=answers, distractor_format=DISTRACTOR_FORMAT)
                record.pop('needs_regeneration', None)
            return answers
        except (ValueError, TypeError, AttributeError) as exc:
            error = exc
            logging.getLogger(__name__).warning('Distractor attempt %s failed: %s', attempt + 1, exc)
    raise ValueError(f'Could not generate valid wrong answers after 3 attempts: {error}')


def build_question(record, records, settings, direction='random', rng=None, request=None, *, cache=(), previous_choices=()):
    """Create a shuffled four-choice question for record. direction selects the prompt, and rng controls sampling. Forward questions can reuse cache or call request with settings. The returned correct_index points into the shuffled choices."""
    # Set rng from rng or random.
    rng = rng or random
    if direction == 'random':
        direction = rng.choice(['forward', 'reverse'])
    if direction == 'reverse':
        correct = record['term']
        wrong = generate_wrong_answers(record, settings, request, reverse=True, exclude=previous_choices)
        choices = [correct, *wrong]
        prompt = 'Which term matches this definition?\n' + record['definition']
    # Take this branch when direction == 'forward'.
    elif direction == 'forward':
        # Handle Value Error during this operation.
        for cached in (record, *cache):
            if (cached.get('distractor_format') != DISTRACTOR_FORMAT
                    or cached['term'] != record['term'] or cached['definition'] != record['definition']):
                continue
            try:
                wrong = validate_wrong_answers(cached.get('wrong_answers'), record['definition'])
            except ValueError:
                continue
            record.update(wrong_answers=wrong, distractor_format=DISTRACTOR_FORMAT)
            break
        else:
            wrong = generate_wrong_answers(record, settings, request)
        correct = record['definition']
        # Prepare choices for this operation.
        choices = [correct, *wrong]
        # Set prompt from 'What is ' + record['term'] + '?'.
        prompt = 'What is ' + record['term'] + '?'
    else:  # Use the alternative path when the preceding condition does not apply.
        # Report Value Error.
        raise ValueError('Direction must be random, forward, or reverse.')
    # Call rng.shuffle with choices.
    rng.shuffle(choices)
    # Return dict(…).
    return dict(source_id=record['source_id'], prompt=prompt, choices=choices,
                correct_index=choices.index(correct), direction=direction)  # Supply correct_index, direction.
