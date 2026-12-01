"""Build multiple-choice questions from a single study item and reviewed distractors."""
import json
import logging
from itertools import chain
import random
import re

from ..services.ollama import request_json
from .distractors import (answer_field, answer_key, cached_answers, context_key, foreign_choices, store_answers, study_item,
                          validate_wrong_answers)
from .selection import filter_tags  # Public compatibility import.

log = logging.getLogger(__name__)
WRONG_SCHEMA = {'type': 'object', 'required': ['wrong_answers'], 'properties': {
    'wrong_answers': {'type': 'array', 'minItems': 3, 'maxItems': 3, 'items': {'type': 'string'}}}}
VERDICTS = ['pass', 'unrelated', 'also_correct', 'synonym_or_duplicate', 'ambiguous', 'wrong_format', 'repeated']
REVIEW_SCHEMA = {'type': 'object', 'required': ['verdict'], 'properties': {
    'verdict': {'type': 'string', 'enum': VERDICTS}}}


def generate_wrong_answers(record, settings, request=None, *, exclude=(), reverse=False, blocked=()):
    request = request or request_json
    correct = record['term' if reverse else 'definition']
    prior = [v for v in exclude if answer_key(v) != answer_key(correct)]
    material = study_item(record)
    if prior:
        material['previous_distractors_to_avoid'] = prior
    clue = ('The learner sees the definition and selects a term. Use only the bare term names, '
            'with no descriptions, punctuation or explanations.'
            if reverse else 'The learner sees the term and selects its definition. Think of three other specific concepts '
            'in its subject first. For each, write only its accurate dictionary definition, omitting '
            'its name. Match the style of the given definition. A wrong choice must be true of a '
            'different concept. Do not invent false factual statements about the study term.')
    prompt = (clue + ' Write three plausible alternatives from the same subject and conceptual category. '
              'Each must be clearly incorrect for the clue and distinct in meaning. Avoid synonyms, alternative '
              'correct answers, jokes, explanations, answer labels and rewordings of previous distractors.')
    context = json.dumps(material, ensure_ascii=False)
    last_error = ''
    for attempt in range(1, 4):
        retry = f' Revise the set. Last failure: {last_error}' if last_error else ''
        try:
            log.info('MC generation source=%s reverse=%s attempt=%d', record.get('source_id'), reverse, attempt)
            result = request(settings, prompt + retry + '\n' + context, WRONG_SCHEMA)
            choices = validate_wrong_answers(result.get('wrong_answers'), correct, blocked=blocked, exclude=prior, reverse=reverse)
            if not reverse and len(answer_key(record['term'])) > 2:
                term = re.escape(answer_key(record['term']))
                if any(re.match(rf'(?:the |a |an )?{term}(?:s|es)?\b', answer_key(v))
                       for v in choices):
                    raise ValueError('Define a different concept without naming the supplied term.')
            review = (clue + ' Independently grade the proposed distractors against the supplied answer and note. '
                      'Try to answer the clue with each proposed option. Reject the set if a second answer can fit. '
                      'For definitions, reject fabricated statements and descriptions that name the subject instead '
                      'of defining a different concept. Return pass only if all are plausible yet wrong for the clue, '
                      'none are synonyms of one another or of the answer, none could also be correct under a '
                      'reasonable interpretation, and none merely rephrase a previous distractor. Otherwise '
                      'return the applicable rejection verdict.\n'
                      + json.dumps({**material, 'proposed_distractors': choices}, ensure_ascii=False))
            log.info('MC semantic review source=%s attempt=%d', record.get('source_id'), attempt)
            verdict = request(settings, review, REVIEW_SCHEMA).get('verdict')
            if verdict != 'pass':
                raise ValueError('Semantic review: ' + (verdict if verdict in VERDICTS else 'invalid verdict'))
            store_answers(record, reverse, choices)
            if not reverse:
                record.pop('needs_regeneration', None)
            return choices
        except (ValueError, RuntimeError, TypeError, AttributeError) as exc:
            # Provider errors may include private response text. Feed back only validation reasons.
            last_error = str(exc) if type(exc) is ValueError and not str(exc).startswith('Invalid Ollama') else 'Invalid or unavailable provider response.'
            log.warning('MC validation/request failure attempt=%d retry=%s: %s', attempt, attempt < 3, last_error)
    log.warning('MC exhausted retries. No fallback answers used for source=%s', record.get('source_id'))
    raise ValueError(f'Could not generate valid wrong answers after 3 attempts: {last_error}')


def build_question(record, records, settings, direction='random', rng=None, request=None, *, cache=(), previous_choices=()):
    rng = rng or random
    if direction == 'random':
        direction = rng.choice(['forward', 'reverse'])
    if direction not in ('forward', 'reverse'):
        raise ValueError('Direction must be random, forward, or reverse.')
    reverse = direction == 'reverse'
    correct = record['term' if reverse else 'definition']
    blocked = foreign_choices(record, records)
    wrong = None
    if not previous_choices:
        # A reviewed set is reusable only for identical study material, including its subject and note context.
        material = context_key(record)
        for candidate in chain((record,), (r for r in cache if r is not record)):
            if (not candidate.get('active', True) or candidate['term'] != record['term']
                    or context_key(candidate) != material):
                continue
            try:
                wrong = cached_answers(candidate, reverse, blocked=blocked)
            except ValueError as exc:
                field = answer_field(reverse)
                if candidate is record and record.get(field):
                    log.info('MC cache invalid source=%s direction=%s: %s', record.get('source_id'), direction, exc)
                    record[field] = []
                    record.pop(field + '_receipt', None)
                continue
            log.info('MC cache hit source=%s direction=%s', record.get('source_id'), direction)
            if candidate is not record:
                store_answers(record, reverse, wrong)
            break
    if wrong is None:
        log.info('MC cache %s source=%s direction=%s', 'bypassed' if previous_choices else 'miss',
                 record.get('source_id'), direction)
        wrong = generate_wrong_answers(record, settings, request, reverse=reverse, exclude=previous_choices, blocked=blocked)
    choices = [correct, *wrong]
    rng.shuffle(choices)
    prompt = 'Which term matches this definition?\n' + record['definition'] if reverse else 'What is ' + record['term'] + '?'
    return dict(source_id=record['source_id'], prompt=prompt, choices=choices,
                correct_index=choices.index(correct), direction=direction)
