"""One persisted session/attempt engine for sidebar quizzes and inline practice."""
# Use deepcopy from copy.
from copy import deepcopy
# Use replace from dataclasses.
from dataclasses import replace
# Use datetime, timezone from datetime.
from datetime import datetime, timezone
# Load json.
import json
# Use chain from itertools.
from itertools import chain
# Use Path from pathlib.
from pathlib import Path
# Load random.
import random
# Load time.
import time
# Load uuid.
import uuid
# Use NotRequired, TypedDict from typing.
from typing import NotRequired, TypedDict

# Use questions from the package.
from ..services.terminal import terminal_request
from ..services.sandbox import RunResult
from . import questions
# Use catalog_selection, eligible, filter_questions, QuizFilters, tag_index from selection.
from .selection import catalog_selection, eligible, filter_questions, QuizFilters, tag_index
# Use build_question from term_quiz.
from ..notes.storage import DISTRACTOR_FORMAT
from .term_quiz import build_question
from .distractors import answer_key, foreign_choices, receipt, validate_wrong_answers
# Use record_answer, priority from spaced_repetition.
from .spaced_repetition import record_answer, priority
# Use load_records, read_json, write_json from notes.storage.
from ..notes.storage import load_records, read_json, write_json
# Use digest from notes.parser.
from ..notes.parser import digest


# Set SOURCE_READ_ERROR to the supplied text.
SOURCE_READ_ERROR = 'Could not read the source note. Retry after it is available or skip this question.'


class SessionState(TypedDict):
    """Private sessions.json shape; public responses omit question solutions."""
    # Declare the session id field.
    session_id: str
    # Declare the quiz type field.
    quiz_type: str
    # Declare the filters field.
    filters: QuizFilters
    # Declare the queue field.
    queue: list[str]  # Persistent source IDs, not generated question IDs.
    # Declare the index field.
    index: int
    # Declare the total field.
    total: int | None
    # Declare the question field.
    question: dict | None
    # Declare the answers field.
    answers: dict[str, dict]
    # Declare the requests field.
    requests: dict[str, dict]  # Request ID â†’ original response for safe retries.
    # Declare the updated field.
    updated: float
    # Declare the no output ids field.
    no_output_ids: list[str]
    # Declare the invalid ids field.
    invalid_ids: NotRequired[list[str]]
    # Declare the outdated questions field.
    outdated_questions: NotRequired[int]
    # Declare the preparation error field.
    preparation_error: NotRequired[str]


# Define Quiz Engine.
class QuizEngine:
    # Initialize the state used by this instance.
    def __init__(self, backend):
        # Set backend from backend.
        self.backend = backend
        # Set file from Path(backend.settings.data_path) / 'sessions.json'.
        self.file = Path(backend.settings.data_path) / 'sessions.json'
        # Use self.file.with_name('pending-attempt.json') to obtain pending_file.
        self.pending_file = self.file.with_name('pending-attempt.json')
        # Read stored JSON into sessions.
        self.sessions: dict[str, SessionState] = read_json(self.file, dict)
        # Recover attempt.
        self.recover_attempt()

    # Save.
    def save(self):
        # Preserve recent completed sessions and bounded abandoned inline practices.
        ordered = sorted(self.sessions, key=lambda k: self.sessions[k]['updated'], reverse=True)
        # Collect sessions from ordered[:256].
        self.sessions = {k: self.sessions[k] for k in ordered[:256]}
        # Call write_json with file.
        write_json(self.file, self.sessions)

    # Attempt state digest.
    @staticmethod
    def _attempt_state_digest(data: dict, *, session: bool = False) -> str:
        # Accessing a session updates its eviction timestamp before an attempt starts.
        stable = {key: value for key, value in data.items() if key != 'updated'} if session else data
        # Return digest(â€¦).
        return digest(json.dumps(stable, sort_keys=True, ensure_ascii=True, separators=(',', ':')))

    def recover_attempt(self) -> None:
        """Finish an interrupted quiz attempt before another operation touches vault state."""
        # Take this branch when not self.pending_file.exists().
        if not self.pending_file.exists():
            # Finish this operation early.
            return
        # Read stored JSON into pending.
        pending = read_json(self.pending_file, dict)
        # Enforce the following requirement: Invalid pending attempt. Keep the vault files for recovery.
        if (pending.get('version') != 1 or pending.get('kind') not in ('term', 'code')
                or not isinstance(pending.get('record'), dict) or not isinstance(pending.get('session'), dict)
                or not isinstance(pending.get('record_before'), str) or not isinstance(pending.get('session_before'), str)):
            # Report Runtime Error.
            raise RuntimeError('Invalid pending attempt. Keep the vault files for recovery.')
        # Use load_records(self.file.parent, pending['kind']) to obtain rows.
        rows = load_records(self.file.parent, pending['kind'])
        # Read stored JSON into sessions.
        sessions = read_json(self.file, dict)
        # Call _commit_attempt with pending.
        self._commit_attempt(pending, rows, sessions)

    def _commit_attempt(self, pending: dict, rows: list[dict], sessions: dict) -> None:
        """Apply row and session postimages exactly once, then remove the journal."""
        # Prepare (next_row, next_session) for this operation.
        next_row, next_session = pending['record'], pending['session']
        # Use next(â€¦) to obtain row.
        row = next((item for item in rows if item['source_id'] == next_row.get('source_id')), None)
        # Use sessions.get(next_session.get('session_id')) to obtain session.
        session = sessions.get(next_session.get('session_id'))
        # Enforce the following requirement: Quiz data changed while an attempt was pending. Keep the vault files for recovery.
        if (row is None or session is None
                or self._attempt_state_digest(row) not in (pending['record_before'], self._attempt_state_digest(next_row))
                or self._attempt_state_digest(session, session=True) not in  # Supply session.
                (pending['session_before'], self._attempt_state_digest(next_session, session=True))):  # Supply session.
            # Report Runtime Error.
            raise RuntimeError('Quiz data changed while an attempt was pending. Keep the vault files for recovery.')

        # Clear row.
        row.clear()
        # Call row.update with next_row.
        row.update(next_row)
        # Clear session.
        session.clear()
        # Call session.update with next_session.
        session.update(next_session)
        # Take this branch when pending['kind'] == 'term'.
        if pending['kind'] == 'term':
            # Set self.backend.terms from rows.
            self.backend.terms = rows
        else:  # Use the alternative path when the preceding condition does not apply.
            # Set self.backend.codes from rows.
            self.backend.codes = rows
        # Set sessions from sessions.
        self.sessions = sessions
        # Call self.backend.save with pending['kind'].
        self.backend.save(pending['kind'])
        # Save.
        self.save()
        # Unlink pending file.
        self.pending_file.unlink()

    def catalog(self, filters):
        """Return filtered counts plus the current tag options and surviving selections."""
        # Use filter_questions(self.backend, filters) to obtain rows.
        rows = filter_questions(self.backend, filters)
        # Use tag_index(eligible(self.backend, filters.get('quiz_type', 'multiple-choice'))) to obtain (labels, counts).
        labels, counts = tag_index(eligible(self.backend, filters.get('quiz_type', 'multiple-choice')))
        # Remove 'quiz' from labels.
        labels.pop('quiz', None)
        # Sort the items for ranked.
        ranked = sorted(labels, key=lambda key: (-counts[key], key))
        # Prepare fields for this operation.
        fields = ('tags', 'exclude_tags')
        # Set remembered_labels from labels.
        remembered_labels = labels
        # Take this branch when any((filters.get(field) for field in fields)).
        if any(filters.get(field) for field in fields):
            # The plugin remembers filters across quiz types. Drop only tags absent from all active sources.
            remembered_labels, _ = tag_index(chain(self.backend.terms, self.backend.codes))
            # Call remembered_labels.update with labels.
            remembered_labels.update(labels)
            # Remove 'quiz' from remembered labels.
            remembered_labels.pop('quiz', None)
        # Collect selection from fields.
        selection = {field: catalog_selection(filters.get(field, []), remembered_labels) for field in fields}
        # Return dict(â€¦).
        return dict(count=len(rows), tags=[labels[key] for key in ranked],
                    stats=self.statistics(rows), selection=selection)  # Supply stats, selection.

    # Statistics.
    @staticmethod
    def statistics(rows):
        # Return dict(â€¦).
        return dict(total=len(rows), due=sum(priority(row) <= 1 for row in rows),
                    mastered=sum(row['mastery'] >= 4 for row in rows),  # Supply mastered.
                    learning=sum(bool(row.get('last_seen')) and row['mastery'] < 4 for row in rows),  # Supply learning.
                    new=sum(not row.get('last_seen') for row in rows),  # Supply new.
                    correct=sum(row.get('correct_count', 0) for row in rows),  # Supply correct.
                    incorrect=sum(row.get('incorrect_count', 0) for row in rows))  # Supply incorrect.

    # Start.
    def start(self, filters: QuizFilters):
        # Recover attempt.
        self.recover_attempt()
        # Use filters.get('quiz_type', 'multiple-choice') to obtain kind.
        kind = filters.get('quiz_type', 'multiple-choice')
        # Use filters.get('length', 10) to obtain length.
        length = filters.get('length', 10)
        # Enforce the following requirement: Invalid quiz length.
        if length not in ('all', 'until') and (type(length) is not int or not 1 <= length <= 10000):
            # Report Value Error.
            raise ValueError('Invalid quiz length.')
        # Use filters.get('direction', 'random') to obtain direction.
        direction = filters.get('direction', 'random')
        # Enforce the following requirement: Unsupported direction for this quiz type.
        if direction not in (('random', 'forward', 'reverse') if kind == 'multiple-choice' else ('random', 'source')):
            # Report Value Error.
            raise ValueError('Unsupported direction for this quiz type.')
        # Take this branch when kind == 'coding'.
        if kind == 'coding':
            # Enforce the following requirement: Coding model preference must be true or false.
            if type(filters.get('coding_model', False)) is not bool:
                # Report Value Error.
                raise ValueError('Coding model preference must be true or false.')
            # Call questions.validate_imports with filters.get('python_imports', '').
            questions.validate_imports(filters.get('python_imports', ''))
            questions.PracticeOptions.read(filters.get('coding_options'))
        # Use filter_questions(self.backend, filters) to obtain rows.
        rows = filter_questions(self.backend, filters)
        # Take this branch when not rows.
        if not rows:
            if kind == 'coding' and filters.get('code_hash') and filters.get('source_file'):
                raise ValueError('This code block could not be found in the synced note.')
            # Report Value Error.
            raise ValueError('No due questions match these filters.' if filters.get('due_only') else 'No questions match these filters.')
        # Take this branch when direction == 'source'.
        if direction == 'source':
            # Sort on rows.
            rows.sort(key=lambda row: (row['source_file'], row.get('source_line', 0)))
        else:  # Use the alternative path when the preceding condition does not apply.
            # Call random.shuffle with rows.
            random.shuffle(rows)
        # Collect ids from rows.
        ids = [row['source_id'] for row in rows]
        # Take this branch when type(length) is int and kind != 'coding'.
        if type(length) is int and kind != 'coding':
            # Set ids from ids[:length].
            ids = ids[:length]
        # Set identity from uuid.uuid4().hex.
        identity = uuid.uuid4().hex
        # Take this branch when length == 'until'.
        if length == 'until':
            # Set total to None.
            total = None
        # Take this branch when type(length) is int.
        elif type(length) is int:
            # Use min(length, len(ids)) to obtain total.
            total = min(length, len(ids))
        else:  # Use the alternative path when the preceding condition does not apply.
            # Count the entries for total.
            total = len(ids)
        # Build the mapping for session.
        session: SessionState = dict(session_id=identity, quiz_type=kind, filters=deepcopy(filters), queue=ids,
                                    index=0, total=total, question=None, no_output_ids=[],  # Supply index, total, question, no_output_ids.
                                    answers={}, requests={}, updated=time.time())  # Supply answers, requests, updated.
        # Set self.sessions[identity] from session.
        self.sessions[identity] = session
        # Handle Exception during this operation.
        try:
            # Call prepare_question with session.
            self.prepare_question(session)
        except Exception:  # Handle Exception from the preceding operation.
            # Remove sessions entry for identity.
            del self.sessions[identity]
            # Report the original error.
            raise
        # Save.
        self.save()
        # Return self.public_session(session).
        return self.public_session(session)

    # Find source record.
    def find_source_record(self, session, identity):
        # Return next(â€¦).
        return next((row for row in eligible(self.backend, session['quiz_type'], filters=session['filters'])
                     if row['source_id'] == identity), None)

    # Apply session model.
    def apply_session_model(self, session):
        # Use session['filters'].get('provider', 'ollama') to obtain self.backend.settings.generation_provider.
        self.backend.settings.generation_provider = session['filters'].get('provider', 'ollama')
        # Use session['filters'].get('api_url', '') to obtain self.backend.settings.api_url.
        self.backend.settings.api_url = session['filters'].get('api_url', '')
        # Use session['filters'].get('api_model', '') to obtain self.backend.settings.api_model.
        self.backend.settings.api_model = session['filters'].get('api_model', '')
        # Use session['filters'].get('model') to obtain model.
        model = session['filters'].get('model')
        # Take this branch when isinstance(model, str) and model.strip().
        if isinstance(model, str) and model.strip():
            # Set self.backend.settings.ollama_model from model.
            self.backend.settings.ollama_model = model

    # Prepare question.
    def prepare_question(self, session, *, previous_code=None):
        # Remove 'preparation_error' from session.
        session.pop('preparation_error', None)
        # Handle Value Error, Runtime Error, OSError during this operation.
        try:
            # Call _prepare_question with session.
            self._prepare_question(session, previous_code=previous_code)
        except (ValueError, RuntimeError, OSError) as exc:  # Handle (ValueError, RuntimeError, OSError) from the preceding operation.
            # Keep the failed queue position available for explicit skip or retry.
            session['question'] = None
            # Convert the value to text for session['preparation_error'].
            session['preparation_error'] = str(exc)

    # Prepare question.
    def _prepare_question(self, session, *, previous_code=None, previous_mc=None):
        # Call apply_session_model with session.
        self.apply_session_model(session)
        # Repeat while the values of session, len.
        while session['index'] < len(session['queue']) and (session['total'] is None or session['index'] < session['total']):
            # Use self.find_source_record(session, session['queue'][session['index']]) to obtain row.
            row = self.find_source_record(session, session['queue'][session['index']])
            # Take this branch when row.
            if row:
                # Set source_id from row['source_id'].
                source_id = row['source_id']
                # Take this branch when not self.rescan_source(row['source_file']).
                if not self.rescan_source(row['source_file']):
                    # Report Value Error.
                    raise ValueError(SOURCE_READ_ERROR)
                # Use next(â€¦) to obtain row.
                row = next((candidate for candidate in filter_questions(self.backend, session['filters'])
                            if candidate['source_id'] == source_id), None)  # Complete the inputs for row.
            # Take this branch when not row.
            if not row:
                # Update session entry for 'index'.
                session['index'] += 1
                # Advance to the next iteration.
                continue
            # Set kind from session['quiz_type'].
            kind = session['quiz_type']
            # Take this branch when kind == 'multiple-choice'.
            if kind == 'multiple-choice':
                # Use build_question(â€¦) to obtain data.
                direction = session['filters'].get('direction', 'random')
                previous_choices = ()
                if previous_mc:
                    direction = previous_mc['direction']
                    previous_choices = list(dict.fromkeys([*previous_mc.get('previous_choices', []),
                                                           *previous_mc['choices']]))
                data = build_question(row, self.backend.terms, self.backend.settings, direction,
                                      cache=self.backend.terms, previous_choices=previous_choices)
                # Call self.backend.save with 'term'.
                if previous_choices:
                    data['previous_choices'] = previous_choices
                self.backend.save('term')
                # Collect answers from data['choices'].
                answers = [dict(id=uuid.uuid4().hex, text=t) for t in data['choices']]
                # Set correct_id from answers[data['correct_index']]['id'].
                correct_id = answers[data['correct_index']]['id']
                # Call data.update().
                data.update(answers=answers, correct_answer_id=correct_id, explanation=row['definition'],
                            distractor_format=DISTRACTOR_FORMAT,
                            choice_receipt=receipt(row, data['direction'] == 'reverse', data['choices']))
                # Set fingerprint from row['definition_hash'].
                fingerprint = row['definition_hash']
            else:  # Use the alternative path when the preceding condition does not apply.
                # Handle questions Invalid Question Error during this operation.
                try:
                    # Use questions.coding_instance(â€¦) to obtain data.
                    previous = session.get('question') if previous_code else None
                    data = self.prepare_coding(row, session, previous=previous)
                except questions.InvalidQuestionError as exc:  # Handle questions.InvalidQuestionError from the preceding operation.
                    # Call discard_invalid_source with session.
                    # Inline practice targets one block, so there is nothing to backfill.
                    if session['filters'].get('code_hash'):
                        raise
                    self.discard_invalid_source(session, row['source_id'], exc)
                    # Advance to the next iteration.
                    continue
                # Set data['sandbox_image'] from self.backend.settings.sandbox_image.
                # Set fingerprint from row['code_hash'].
                fingerprint = row['code_hash']
            # Build the mapping for session['question'].
            session['question'] = dict(data, type=kind, question_id=uuid.uuid4().hex,
                source_id=row['source_id'], source_file=row['source_file'], source_line=row.get('source_line', 1),  # Supply source_id, source_file, source_line.
                tags=row['tags'], mastery=row['mastery'], next_review=row.get('next_review'),  # Supply tags, mastery, next_review.
                fingerprint=fingerprint, started=time.time(), attempts=[], draft={}, result=None, completed=False)  # Supply fingerprint, started, attempts, draft.
            # Finish this operation early.
            return
        # Set session['question'] to None.
        session['question'] = None

    def prepare_coding(self, row, session, *, previous=None, stdin=None):
        filters = session['filters']
        self.apply_session_model(session)
        data = questions.coding_instance(
            row, self.backend.settings, filters.get('difficulty', 'medium'),
            defer_input=True, imports=filters.get('python_imports', ''),
            use_model=filters.get('coding_model', False), options=filters.get('coding_options'),
            previous_code=previous and previous['generated_code'],
            stdin_text=stdin if stdin is not None else (previous or {}).get('stdin_text', ''),
            previous_answers=tuple((previous or {}).get('solutions', {}).values()),
            exact_source=bool(filters.get('code_hash')), regenerate_code=filters.get('regenerate_code') is True,
        )
        data['sandbox_image'] = self.backend.settings.sandbox_image
        data['sandbox_limits'] = {key: getattr(self.backend.settings, key) for key in
                                  ('sandbox_timeout', 'sandbox_memory', 'sandbox_cpus')}
        if not data['needs_input']:
            self.backend.save('code')
        return data

    def execution_settings(self, question):
        limits = question.get('sandbox_limits', {})
        return replace(self.backend.settings,
                       sandbox_image=question.get('sandbox_image', self.backend.settings.sandbox_image),
                       **{key: limits[key] for key in ('sandbox_timeout', 'sandbox_memory', 'sandbox_cpus') if key in limits})

    def discard_invalid_source(self, session, source_id, error):
        """Backfill a rejected coding source without counting a student attempt."""
        # Choose reason based on isinstance(error, questions.NoOutputError).
        reason = 'no_output_ids' if isinstance(error, questions.NoOutputError) else 'invalid_ids'
        # Append source_id to session.setdefault(reason, []).
        session.setdefault(reason, []).append(source_id)
        # Remove session entry for 'index' from session entry for 'queue'.
        session['queue'].pop(session['index'])
        # Take this branch when session['total'] is not None.
        if session['total'] is not None:
            # Use min(session['total'], len(session['queue'])) to obtain session['total'].
            session['total'] = min(session['total'], len(session['queue']))

    def rescan_source(self, source_file: str) -> bool:
        """Refresh one file without asking a provider to regenerate quiz material."""
        # Return not self.backend.rescan([source_file], regenerate_changed=False).
        return not self.backend.rescan([source_file], regenerate_changed=False)

    def snapshot_source(self, session, question):
        """Find the indexed record only when it still matches the saved content version."""
        # Use self.find_source_record(session, question['source_id']) to obtain row.
        row = self.find_source_record(session, question['source_id'])
        # Choose key based on question['type'] == 'multiple-choice'.
        key = 'definition_hash' if question['type'] == 'multiple-choice' else 'code_hash'
        # Return row if row and row[key] == question['fingerprint'] else None.
        return row if row and row[key] == question['fingerprint'] else None

    # Current question.
    def current_question(self, session):
        # Use session.get('question') to obtain question.
        question = session.get('question')
        # Enforce the following requirement: No active question. Start another quiz.
        if not question:
            # Report Value Error.
            raise ValueError('No active question. Start another quiz.')
        # Take this branch when not self.rescan_source(question['source_file']).
        if not self.rescan_source(question['source_file']):
            # Report Value Error.
            raise ValueError(SOURCE_READ_ERROR)
        # Use self.snapshot_source(session, question) to obtain row.
        row = self.snapshot_source(session, question)
        # Enforce the following requirement: This question changed or was deleted. Skip it or start over.
        if not row:
            # Report Value Error.
            raise ValueError('This question changed or was deleted. Skip it or start over.')
        # Return (question, row).
        return question, row

    def synced_questions(self, paths, destination, changed):
        """Identify stale snapshots and keep an edited item in its current queue slot."""
        stale = []
        queue_changed = False
        # Each snapshot is compared to the index that the file sync just committed.
        for session in self.sessions.values():
            question = session.get('question')
            if not question or question['source_file'] not in paths or self.snapshot_source(session, question):
                continue
            stale.append(question['question_id'])
            # Completed attempts keep their original credit. Deleted sources use normal skip handling.
            if question['completed'] or self.find_source_record(session, question['source_id']):
                continue
            # Editing code or renaming a term changes its identity. Match only newly indexed
            # material at the same note location, within this quiz's filters.
            replacements = [
                row['source_id'] for row in filter_questions(self.backend, session['filters'])
                if row['source_id'] in changed and row['source_file'] == destination
                and row.get('source_line') == question.get('source_line')
                and row['source_id'] not in session['queue']
            ]
            if len(replacements) == 1:
                session['queue'][session['index']] = replacements[0]
                queue_changed = True
        if queue_changed:
            self.save()  # A reconnect must resume the replacement at the same position.
        return stale

    def refresh_saved_question(self, session):
        """Refresh an obsolete saved question while retaining historical answer credit."""
        # Use session.get('question') to obtain question.
        question = session.get('question')
        # Take this branch when not question.
        if not question:
            # Finish this operation early.
            return
        # Use self.rescan_source(question['source_file']) to obtain readable.
        readable = self.rescan_source(question['source_file'])
        row = self.snapshot_source(session, question) if readable else None
        invalid_choices = False
        if row and question['type'] == 'multiple-choice' and not question['completed']:
            reverse = question.get('direction') == 'reverse'
            correct = row['term' if reverse else 'definition']
            choices = question.get('choices', [])
            try:
                index = question['correct_index']
                answers = question.get('answers')
                if not isinstance(answers, list) or not all(isinstance(a, dict) for a in answers):
                    raise ValueError('Invalid saved answer list')
                ids = [a.get('id') for a in answers]
                if (len(ids) != 4 or not all(isinstance(i, str) and i for i in ids) or len(set(ids)) != 4
                        or [a.get('text') for a in answers] != choices):
                    raise ValueError('Saved answer identifiers or choices disagree')
                if (type(index) is not int or index not in range(4) or len(choices) != 4
                        or ids[index] != question.get('correct_answer_id')
                        or not isinstance(choices[index], str) or answer_key(choices[index]) != answer_key(correct)
                        or question.get('distractor_format') != DISTRACTOR_FORMAT
                        or question.get('choice_receipt') != receipt(row, reverse, choices)):
                    raise ValueError('Obsolete question')
                validate_wrong_answers([v for i, v in enumerate(choices) if i != index], correct,
                                       blocked=foreign_choices(row, self.backend.terms), reverse=reverse)
            except (ValueError, TypeError, KeyError):
                invalid_choices = True
        # Take this branch when readable and self.snapshot_source(session, question).
        if (row
                and question.get('exercise', 'complete') == 'complete' and not invalid_choices):
            # Finish this operation early.
            return

        # Responses from the retired revision may contain outdated choices or results.
        question_id = question['question_id']
        # Collect session['requests'] from session['requests'].items().
        session['requests'] = {
            key: response for key, response in session['requests'].items()  # Complete the inputs for session['requests'].
            if (response.get('question') or {}).get('question_id') != question_id  # Complete the inputs for session['requests'].
        }
        # Set session['question'] to None.
        session['question'] = None
        # Set session['outdated_questions'] from session.get('outdated_questions', 0) + 1.
        session['outdated_questions'] = session.get('outdated_questions', 0) + 1
        # Take this branch when the values of question, readable, session, self.
        if question['completed'] or (readable and not self.find_source_record(session, session['queue'][session['index']])):
            # Call advance with session.
            self.advance(session, {}, skip=True)
        # Take this branch when readable.
        elif readable:
            # Call prepare_question with session.
            self.prepare_question(session)
        else:  # Use the alternative path when the preceding condition does not apply.
            # A failed read intentionally leaves the indexed row active, but its version is unverified.
            session['preparation_error'] = SOURCE_READ_ERROR

    # Public session.
    def public_session(self, session):
        # Use session.get('question') to obtain question.
        question = session.get('question')
        # Set public to None.
        public = None
        # Take this branch when question.
        if question:
            # Prepare hidden for this operation.
            hidden = {'previous_choices', 'choice_receipt', 'distractor_format', 'solutions', 'generated_code', 'correct_answer_id', 'correct_index', 'fingerprint', 'started',
                      'explanation', 'test_cases', 'changed_values', 'sandbox_image', 'sandbox_limits', 'terminal_job', 'terminal_stdin', 'terminal_output', 'terminal_answers'}  # Complete the inputs for hidden.
            # Collect public from question.items().
            public = {k: deepcopy(v) for k, v in question.items() if k not in hidden}
        # Collect the items in results.
        results = list(session['answers'].values())
        # Use sum((row['correct'] for row in results)) to obtain correct.
        correct = sum(row['correct'] for row in results)
        # Build the mapping for summary.
        summary = dict(answered=len(results), correct=correct, incorrect=len(results) - correct,
            first_correct=sum(row['correct'] and row['attempts'] == 1 for row in results),  # Supply first_correct.
            retry_correct=sum(row['correct'] and row['attempts'] > 1 for row in results),  # Supply retry_correct.
            failed_runs=sum(row.get('failed_runs', 0) for row in results),  # Supply failed_runs.
            skipped=sum(row['status'] == 'skipped' for row in results),  # Supply skipped.
            percent=round(100 * correct / len(results)) if results else 0,  # Supply percent.
            improved=len({row['source_id'] for row in results if row['correct']}),  # Supply improved.
            missed=list(dict.fromkeys(row['source_id'] for row in results if not row['correct'])))  # Supply missed.
        # Return dict(â€¦).
        return dict(session_id=session['session_id'], quiz_type=session['quiz_type'], question=public,
                    complete=question is None and not session.get('preparation_error'), preparation_error=session.get('preparation_error', ''), difficulty=session['filters'].get('difficulty', 'medium'), index=session['index'], total=session['total'], progress=summary,  # Supply complete, preparation_error, difficulty, index.
                    notice=' '.join(filter(None, [  # Supply notice.
                        f"Skipped {len(session['no_output_ids'])} code block(s) that produce no output." if session.get('no_output_ids') else '',  # Complete the inputs for the returned value.
                        f"Skipped {len(session['invalid_ids'])} invalid code block(s)." if session.get('invalid_ids') else '',  # Complete the inputs for the returned value.
                        f"Removed {session['outdated_questions']} unavailable or outdated saved question(s)." if session.get('outdated_questions') else ''])),  # Complete the inputs for the returned value.
                    result=deepcopy(question['result']) if question else None)  # Supply result.

    # Get session.
    def get_session(self, data):
        # Use self.sessions.get(data.get('session_id')) to obtain session.
        session = self.sessions.get(data.get('session_id'))
        # Enforce the following requirement: Session not found. Start another quiz.
        if not session:
            # Report Value Error.
            raise ValueError('Session not found. Start another quiz.')
        # Use time.time() to obtain session['updated'].
        session['updated'] = time.time()
        # Return session.
        return session

    def record_attempt(self, session, question, row, result, payload, request_id: str | None = None):
        """Stage a single attempt and its replay receipt before changing persistent state."""
        # Choose kind based on question['type'] == 'multiple-choice'.
        kind = 'term' if question['type'] == 'multiple-choice' else 'code'
        # Choose rows based on kind == 'term'.
        rows = self.backend.terms if kind == 'term' else self.backend.codes
        # Use self._attempt_state_digest(row) to obtain row_before.
        row_before = self._attempt_state_digest(row)
        # Use self._attempt_state_digest(session, session=True) to obtain session_before.
        session_before = self._attempt_state_digest(session, session=True)
        # Make an independent copy for row.
        row = deepcopy(row)
        # Make an independent copy for question.
        question = deepcopy(question)
        # Build the mapping for session.
        session = dict(session, question=question, answers=session['answers'].copy(), requests=session['requests'].copy())
        # Take this branch when kind == 'code' and request_id is not None.
        if kind == 'code' and request_id is not None:
            # Make an independent copy for question['draft'].
            question['draft'] = deepcopy(payload)
        # Set final from result['completed'].
        final = result['completed']
        # Set count from len(question['attempts']) + 1.
        count = len(question['attempts']) + 1
        # Call result.update().
        result.update(question_id=question['question_id'], source_id=question['source_id'], question_type=question['type'],
                      attempts=count, response_time_ms=max(0, round((time.time() - question['started']) * 1000)),  # Supply attempts, response_time_ms.
                      timestamp=datetime.now(timezone.utc).isoformat(), first_attempt_correct=result['correct'] and count == 1,  # Supply timestamp, first_attempt_correct.
                      difficulty=question.get('difficulty'), mastery_before=row['mastery'],  # Supply difficulty, mastery_before.
                      run_count=(len(question['attempts']) + (result['status'] != 'skipped')) if question['type'] == 'coding' else 0,  # Supply run_count.
                      failed_runs=sum(not a['correct'] and a['status'] != 'skipped' for a in question['attempts']) + (not result['correct'] and result['status'] != 'skipped'),  # Supply failed_runs.
                      response=deepcopy(payload))  # Supply response.
        # Collect execution from ('stdout', 'stderr', 'expected_output').
        execution = {key: result[key] for key in ('stdout', 'stderr', 'expected_output') if key in result}
        # Use digest(question.get('generated_code', question.get('prompt', ''))) to obtain instance_hash.
        instance_hash = digest(question.get('generated_code', question.get('prompt', '')))
        # Build the mapping for details.
        details = dict(question_id=question['question_id'], question_type=question['type'], attempts=count,
                       response=deepcopy(payload), run_count=result['run_count'], execution=execution,  # Supply response, run_count, execution.
                       generation_hash=instance_hash, status=result['status'],  # Supply generation_hash, status.
                       response_time_ms=result['response_time_ms'], difficulty=question.get('difficulty'))  # Supply response_time_ms, difficulty.
        # Take this branch when final.
        if final:
            # Call record_answer with row.
            record_answer(row, result['correct'], **details, failed_runs=result['failed_runs'],
                          selected_answer_ids=[attempt.get('selected_answer_id') for attempt in question['attempts']]  # Supply selected_answer_ids.
                                              + [result.get('selected_answer_id')])  # Complete the inputs for record_answer.
        else:  # Use the alternative path when the preceding condition does not apply.
            # Append dict(â€¦) to row.setdefault('history', []).
            row.setdefault('history', []).append(dict(at=result['timestamp'], correct=False, completed=False,
                source_id=question['source_id'], **details,  # Supply source_id.
                mastery_before=row['mastery'], mastery_after=row['mastery'], next_review=row.get('next_review')))  # Supply mastery_before, mastery_after, next_review.
        # Call result.update().
        result.update(mastery=row['mastery'], mastery_after=row['mastery'], next_review=row.get('next_review'))
        # Append deepcopy(result) to question['attempts'].
        question['attempts'].append(deepcopy(result))
        # Call question.update().
        question.update(result=result, completed=final, mastery=row['mastery'], next_review=row.get('next_review'))
        # Take this branch when final.
        if final:
            # Make an independent copy for session['answers'][question['question_id']].
            session['answers'][question['question_id']] = deepcopy(result)
        # Use self.public_session(session) to obtain response.
        response = self.public_session(session)
        # Take this branch when request_id is not None.
        if request_id is not None:
            # Make an independent copy for session['requests'][request_id].
            session['requests'][request_id] = deepcopy(response)
        # Build the mapping for pending.
        pending = dict(version=1, kind=kind, record=row, session=session,
                       record_before=row_before, session_before=session_before)  # Supply record_before, session_before.
        # Call write_json with pending_file.
        write_json(self.pending_file, pending)
        # Call _commit_attempt with pending.
        self._commit_attempt(pending, rows, self.sessions)
        # Return response.
        return response

    # Answer.
    def answer(self, session, data, *, runner=None):
        # Use data.get('request_id') to obtain request_id.
        request_id = data.get('request_id')
        # Enforce the following requirement: An attempt request ID is required.
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 100:
            # Report Value Error.
            raise ValueError('An attempt request ID is required.')
        # Take this branch when request_id in session['requests'].
        if request_id in session['requests']:
            # Set response from session['requests'][request_id].
            response = session['requests'][request_id]
            # Use session.get('question') to obtain question.
            question = session.get('question')
            # Take this branch when the values of question, response.
            if question and question['question_id'] == (response.get('question') or {}).get('question_id'):
                # Call current_question with session.
                self.current_question(session)
            # Return deepcopy(response).
            return deepcopy(response)
        # Use self.current_question(session) to obtain (question, row).
        question, row = self.current_question(session)
        # Enforce the following requirement: This question is no longer current.
        if question['question_id'] != data.get('question_id'):
            # Report Value Error.
            raise ValueError('This question is no longer current.')
        # Take this branch when question['completed'].
        if question['completed']:
            # Return self.public_session(session).
            return self.public_session(session)
        # Take this branch when question['type'] == 'multiple-choice'.
        if question['type'] == 'multiple-choice':
            # Use data.get('answer_id') to obtain answer_id.
            answer_id = data.get('answer_id')
            # Enforce the following requirement: Choose one of the displayed answers.
            if answer_id not in {a['id'] for a in question['answers']}:
                # Report Value Error.
                raise ValueError('Choose one of the displayed answers.')
            # Take this branch when answer_id in {a.get('selected_answer_id') for a in question['attempts']}.
            if answer_id in {a.get('selected_answer_id') for a in question['attempts']}:
                # Return self.public_session(session).
                return self.public_session(session)
            # Set correct from answer_id == question['correct_answer_id'].
            correct = answer_id == question['correct_answer_id']
            # Set final from correct or len(question['attempts']) >= 1.
            final = correct or len(question['attempts']) >= 1
            # Build the mapping for result.
            result = dict(correct=correct, completed=final, status='correct' if correct else 'incorrect', selected_answer_id=answer_id)
            # Take this branch when final.
            if final:
                # Call result.update().
                result.update(correct_answer_id=question['correct_answer_id'], explanation=question['explanation'],
                    correct_answer=next(a['text'] for a in question['answers'] if a['id'] == question['correct_answer_id']))  # Supply correct_answer.
            # Prepare payload for this operation.
            payload = {'answer_id': answer_id}
        else:  # Use the alternative path when the preceding condition does not apply.
            # Enforce the following requirement: Apply program input before answering.
            if question.get('needs_input'):
                # Report Value Error.
                raise ValueError('Apply program input before answering.')
            # Use data.get('answers') to obtain payload.
            payload = data.get('answers')
            # Use questions.grade_coding(â€¦) to obtain result.
            result = questions.grade_coding(question, payload, self.execution_settings(question), runner=runner)
            # Set result['completed'] from result['correct'].
            result['completed'] = result['correct']
            # Take this branch when result['status'] == 'sandbox_failure'.
            if result['status'] == 'sandbox_failure':
                # Infrastructure failures do not count as student mistakes.
                result.update(attempts=len(question['attempts']), mastery=row['mastery'], next_review=row.get('next_review'))
                # Call question.update().
                question.update(result=result, draft=deepcopy(payload))
                # Save.
                self.save()
                # Return self.public_session(session).
                return self.public_session(session)
        # Return self.record_attempt(session, question, row, result, payload, request_id).
        return self.record_attempt(session, question, row, result, payload, request_id)

    # Skip.
    def skip(self, session):
        # Use session.get('question') to obtain question.
        question = session.get('question')
        # Take this branch when the values of question, self.
        if not question or question['completed'] or not self.rescan_source(question['source_file']):
            # Finish this operation early.
            return
        # Use self.snapshot_source(session, question) to obtain row.
        row = self.snapshot_source(session, question)
        # Take this branch when row.
        if row:
            # Call record_attempt with session.
            self.record_attempt(session, question, row, dict(correct=False, completed=True, status='skipped'), question.get('draft', {}))

    def advance(self, session, data, *, skip=False):
        """Finish or skip one queue position, then prepare the next question."""
        # Use session.get('question') to obtain question.
        question = session.get('question')
        # A repeated click must not advance a position the client has not seen.
        if 'index' in data and data['index'] != session['index']:
            # Return False.
            return False
        # Take this branch when the values of question, data.
        if question and data.get('question_id') and question['question_id'] != data['question_id']:
            # Return False.
            return False
        # Take this branch when question and (not question['completed']).
        if question and not question['completed']:
            # Enforce the following requirement: Finish this question or choose Skip.
            if not skip:
                # Report Value Error.
                raise ValueError('Finish this question or choose Skip.')
            # Call skip with session.
            self.skip(session)
        # Set within_queue from session['index'] < len(session['queue']).
        within_queue = session['index'] < len(session['queue'])
        # Set within_length from session['total'] is None or session['index'] < session['total'].
        within_length = session['total'] is None or session['index'] < session['total']
        # Take this branch when question or (skip and within_queue and within_length).
        if question or (skip and within_queue and within_length):
            # Update session entry for 'index'.
            session['index'] += 1
            # Set session['question'] to None.
            session['question'] = None
        # Take this branch when session['index'] >= len(session['queue']) and session['total'] is None.
        if session['index'] >= len(session['queue']) and session['total'] is None:
            # Use filter_questions(self.backend, session['filters']) to obtain rows.
            rows = filter_questions(self.backend, session['filters'])
            # Call random.shuffle with rows.
            random.shuffle(rows)
            # Set rejected from session.get('no_output_ids', []) + session.get('invalid_ids', []).
            rejected = session.get('no_output_ids', []) + session.get('invalid_ids', [])
            # Call session['queue'].extend with (row['source_id'] for row in rows if row['source_id'] not in rejected).
            session['queue'].extend(row['source_id'] for row in rows if row['source_id'] not in rejected)
        # Call prepare_question with session.
        self.prepare_question(session)
        # Return True.
        return True

    # Configure coding question.
    def configure_coding_question(self, session, action, data):
        # Use session.get('question') to obtain question.
        question = session.get('question')
        # Enforce the following requirement: This coding question is no longer current.
        if not question or question['type'] != 'coding' or question['question_id'] != data.get('question_id'):
            # Report Value Error.
            raise ValueError('This coding question is no longer current.')
        # Call current_question with session.
        _, row = self.current_question(session)
        # Take this branch when action == 'difficulty'.
        if action == 'difficulty':
            # Use data.get('difficulty') to obtain difficulty.
            difficulty = data.get('difficulty')
            # Enforce the following requirement: Difficulty must be easy, medium, or hard.
            if difficulty not in ('easy', 'medium', 'hard'):
                # Report Value Error.
                raise ValueError('Difficulty must be easy, medium, or hard.')
            # Set session['filters']['difficulty'] from difficulty.
            session['filters']['difficulty'] = difficulty
            # Take this branch when the values of question.
            if not question['attempts'] and not question['completed']:
                # Call question.update with questions.make_blanks(question['generated_code'], difficulty).
                question.update(self.prepare_coding(row, session, previous=question), draft={})
            return
        # Enforce the following requirement: Program input is fixed after the first answer.
        if question['attempts'] or question['completed']:
            # Report Value Error.
            raise ValueError('Program input is fixed after the first answer.')
        # Use replace(â€¦) to obtain settings.
        settings = self.execution_settings(question)  # Supply sandbox_image.
        # Handle questions Invalid Question Error during this operation.
        try:
            # Call question.update with questions.prepare_output(question, settings, data.get('stdin_text', '')).
            if question.get('needs_input'):
                question.update(self.prepare_coding(row, session, stdin=data.get('stdin_text', '')), draft={})
            else:
                question.update(questions.prepare_output(question, settings, data.get('stdin_text', '')))
        except questions.InvalidQuestionError as exc:  # Handle questions.InvalidQuestionError from the preceding operation.
            # Call discard_invalid_source with session.
            self.discard_invalid_source(session, question['source_id'], exc)
            # Set session['question'] to None.
            session['question'] = None
            # Call prepare_question with session.
            self.prepare_question(session)

    # Regenerate question.
    def terminal(self, session, data):
        question, _ = self.current_question(session)
        if (question['type'] != 'coding' or question['completed']
                or question['question_id'] != data.get('question_id')):
            raise ValueError("Select an active coding question.")
        settings = self.execution_settings(question)
        view = question.get('terminal', {})
        if 'line' in data:
            if not view.get('waiting') or data.get('sequence') != view['sequence']:
                raise ValueError("This prompt is no longer current.")
            line = data['line']
            if not isinstance(line, str) or len(line.encode()) > 4096 or '\n' in line or '\r' in line:
                raise ValueError("Enter one line of up to 4096 bytes.")
            stdin = question['terminal_stdin'] + line + '\n'
            if len(stdin.encode()) > 65536:
                raise ValueError("Program input exceeds 64 KB.")
            try:
                reply = terminal_request(settings, 'terminal_line', job=question['terminal_job'],
                                         sequence=view['sequence'], line=line)
            except (ValueError, RuntimeError) as exc:
                view.update(waiting=False, error=str(exc))
                self.save()
                return self.public_session(session)
            transcript = view['text'] + line + '\n'
            offset = question['terminal_output']
        else:
            answers = data.get('answers')
            code = questions.reconstruct(question, answers)
            try:
                questions.parse_program(code)
            except SyntaxError as exc:
                raise ValueError(f"Python syntax error: {exc.msg}") from exc
            reply = terminal_request(settings, 'terminal_start', code=code)
            question.update(terminal_answers=deepcopy(answers), draft=deepcopy(answers))
            stdin, transcript, offset = '', '', 0
        stdout = reply['stdout']
        view = dict(text=transcript + stdout[offset:], waiting=reply['waiting'],
                    sequence=reply.get('sequence', 0), error=reply.get('stderr', ''))
        question.update(terminal=view, terminal_job=reply['job'], terminal_stdin=stdin, terminal_output=len(stdout))
        if not view['waiting'] and reply.get('successful'):
            try:
                question.update(questions.prepare_output(question, settings, stdin, defer_input=False))
            except questions.InvalidQuestionError as exc:
                view['error'] = str(exc)
            else:
                actual = RunResult(stdout=stdout, exit_code=0)
                return self.answer(session, dict(question_id=question['question_id'],
                                   request_id=uuid.uuid4().hex, answers=question['terminal_answers']),
                                   runner=None if question.get('test_cases') else lambda *args, **kwargs: actual)
        self.save()
        return self.public_session(session)

    def regenerate_question(self, session, data):
        # Use session.get('question') to obtain question.
        question = session.get('question')
        # Enforce the following requirement: Start over to regenerate an attempted question.
        if not question or question['attempts']:
            # Report Value Error.
            raise ValueError('Start over to regenerate an attempted question.')
        # Use self.current_question(session) to obtain (_, row).
        self.current_question(session)
        # Read each key from ('provider', 'api_url', 'api_model').
        for key in ('provider', 'api_url', 'api_model'):
            # Take this branch when key in data.
            if key in data:
                # Set session['filters'][key] from data[key].
                session['filters'][key] = data[key]
        # Take this branch when data.get('model').
        if data.get('model'):
            # Set session['filters']['model'] from data['model'].
            session['filters']['model'] = data['model']
        # Take this branch when 'coding_model' in data.
        if 'coding_options' in data:
            questions.PracticeOptions.read(data['coding_options'])
            session['filters']['coding_options'] = data['coding_options']
        if 'coding_model' in data:
            # Enforce the following requirement: Coding model preference must be true or false.
            if type(data['coding_model']) is not bool:
                # Report Value Error.
                raise ValueError('Coding model preference must be true or false.')
            # Set session['filters']['coding_model'] from data['coding_model'].
            session['filters']['coding_model'] = data['coding_model']
        # Call apply_session_model with session.
        self.apply_session_model(session)
        # Take this branch when question['type'] == 'multiple-choice'.
        if question['type'] == 'multiple-choice':
            self._prepare_question(session, previous_mc=question)
            return
        # Call prepare_question with session.
        self.prepare_question(session, previous_code=question.get('generated_code'))

    def operate(self, action, data):
        """Translate a quiz action to the shared session lifecycle."""
        # Recover attempt.
        self.recover_attempt()
        # Take this branch when action == 'catalog'.
        if action == 'catalog':
            # Return self.catalog(data).
            return self.catalog(data)
        # Take this branch when action == 'start'.
        if action == 'start':
            # Return self.start(data).
            return self.start(data)
        # Use self.get_session(data) to obtain session.
        session = self.get_session(data)
        # Take this branch when action == 'answer'.
        if action == 'terminal':
            return self.terminal(session, data)
        if action == 'answer':
            # Return self.answer(session, data).
            return self.answer(session, data)
        # Use session.get('question') to obtain question.
        question = session.get('question')
        # Take this branch when action == 'resume'.
        if action == 'resume':
            # Call refresh_saved_question with session.
            self.refresh_saved_question(session)
        # Take this branch when action == 'draft'.
        elif action == 'fill':
            if (not question or question['question_id'] != data.get('question_id')
                    or question['type'] != 'coding' or question['completed']):
                raise ValueError('Select an active coding question to fill the blanks.')
            answers = data.get('answers')
            questions.reconstruct(question, answers)
            question['draft'] = answers.copy()
            for blank in question['blanks']:
                key = blank['id']
                if answers[key] == '':
                    question['draft'][key] = question['solutions'][key]
                    break
        elif action == 'draft':
            # Take this branch when the values of question, data.
            if question and question['question_id'] == data.get('question_id') and question['type'] == 'coding' and not question['completed']:
                questions.reconstruct(question, data.get('answers'))
                question['draft'] = deepcopy(data['answers'])
        # Take this branch when action == 'abandon'.
        elif action == 'abandon':
            # Call skip with session.
            self.skip(session)
            # Set session['question'] to None.
            session['question'] = None
        # Take this branch when action in ('skip', 'next').
        elif action in ('skip', 'next'):
            # Take this branch when not self.advance(session, data, skip=action == 'skip').
            if not self.advance(session, data, skip=action == 'skip'):
                # Return self.public_session(session).
                return self.public_session(session)
        # Take this branch when action in ('input', 'difficulty').
        elif action in ('input', 'difficulty'):
            # Call configure_coding_question with session.
            self.configure_coding_question(session, action, data)
        # Take this branch when action == 'retry'.
        elif action == 'retry':
            # Take this branch when session.get('preparation_error').
            if session.get('preparation_error'):
                # Call prepare_question with session.
                self.prepare_question(session)
        # Take this branch when action == 'regenerate'.
        elif action == 'regenerate':
            # Call regenerate_question with session.
            self.regenerate_question(session, data)
        else:  # Use the alternative path when the preceding condition does not apply.
            # Report Value Error.
            raise ValueError('Unknown quiz operation.')
        # Save.
        self.save()
        # Return self.public_session(session).
        return self.public_session(session)
