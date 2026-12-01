"""Mixed-subject MC generation through the engine, provider boundary, and persisted vault."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from quiz_backend.backend import QuizBackend
from quiz_backend.config import Settings
from quiz_backend.quiz.distractors import cached_answers
from quiz_backend.quiz.engine import QuizEngine
from quiz_backend.quiz.term_quiz import build_question


class SubjectDistractorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / 'Biology.md').write_text(
            '#quiz #Notes #Biology/Cells\nRibosome:: A structure that assembles proteins.\n'
            '- Found free in the cytoplasm or on the rough ER.\n', encoding='utf-8')
        (root / 'Python.md').write_text(
            '#Quiz #Notes #Python\nFunction:: A reusable block of code.\nLoop:: Repeats instructions.\n'
            'Variable:: A name bound to a value.\n', encoding='utf-8')
        self.settings = Settings(vault_path=str(root), data_path=str(root / 'data'))
        self.backend = QuizBackend(self.settings)
        self.backend.rescan(regenerate_changed=False)
        self.row = next(row for row in self.backend.terms if row['term'] == 'Ribosome')
        self.bio = {'reverse': ['Lysosome', 'Golgi apparatus', 'Mitochondrion'],
                    'forward': ['An organelle that digests cellular waste.', 'A stack that sorts secreted proteins.',
                                'An organelle that produces ATP by respiration.']}
        self.python = {'reverse': ['Function', 'Loop', 'Variable'],
                       'forward': ['A reusable block of code.', 'Repeats instructions.', 'A name bound to a value.']}

    def test_foreign_answers_rejected_before_review_and_directions_survive_restart(self):
        for direction in ('forward', 'reverse'):
            provider = Mock(side_effect=[{'wrong_answers': self.python[direction]},
                                         {'wrong_answers': self.bio[direction]}, {'verdict': 'pass'}])
            with patch('quiz_backend.quiz.term_quiz.request_json', provider):
                result = self.backend.term_question(self.row, direction)
            correct = self.row['term' if direction == 'reverse' else 'definition']
            self.assertEqual(result['choices'][result['correct_index']], correct)
            self.assertCountEqual(result['choices'], [correct, *self.bio[direction]])
            for call in provider.call_args_list:
                prompt = call.args[1]
                item = json.loads(prompt.split('\n', 1)[1])
                self.assertEqual(item['subject_tags'], ['biology/cells'])
                self.assertEqual(item['note_title'], 'Biology')
                self.assertEqual(item['term'], 'Ribosome')
                self.assertEqual(item['definition'], self.row['definition'])
                self.assertIn('rough ER', item['details'][0])
                self.assertNotIn('Python', prompt)
                self.assertNotIn('Function', prompt)

        restored = QuizBackend(self.settings)
        row = next(row for row in restored.terms if row['term'] == 'Ribosome')
        for direction in self.bio:
            with patch('quiz_backend.quiz.term_quiz.request_json', side_effect=AssertionError('Cache miss')):
                result = restored.term_question(row, direction)
            self.assertTrue(set(self.bio[direction]).issubset(result['choices']))

    def test_semantic_rejections_and_unavailable_provider_never_fall_back(self):
        candidates = ['Polyribosome', 'Protein factory', 'Ribosomal complex']
        for verdict in ('unrelated', 'also_correct', 'synonym_or_duplicate', 'ambiguous', 'wrong_format',
                        'repeated', None):
            with self.subTest(verdict=verdict):
                provider = Mock(side_effect=[{'wrong_answers': candidates}, {'verdict': verdict}] * 3)
                with self.assertLogs('quiz_backend.quiz.term_quiz', level='INFO') as logs:
                    with self.assertRaisesRegex(ValueError, 'after 3 attempts'):
                        build_question(self.row, self.backend.terms, self.settings, 'reverse', request=provider)
                self.assertIn('No fallback', logs.output[-1])
                self.assertEqual(self.row['reverse_wrong_answers'], [])
        for direction in self.bio:
            with self.assertRaisesRegex(ValueError, 'after 3 attempts'):
                build_question(self.row, self.backend.terms, self.settings, direction,
                               request=Mock(side_effect=RuntimeError('offline')))

    def test_regenerate_bypasses_cache_and_rejects_reuse_in_both_directions(self):
        engine = QuizEngine(self.backend)
        for direction, fresh in [('reverse', ['Peroxisome', 'Nucleolus', 'Centrosome']),
                                 ('forward', ['A compartment that breaks down peroxides.',
                                              'The nuclear region where rRNA is made.',
                                              'The main microtubule-organizing center in animal cells.'])]:
            original = self.bio[direction]
            provider = Mock(side_effect=[{'wrong_answers': original}, {'verdict': 'pass'},
                                         {'wrong_answers': list(reversed(original))},
                                         {'wrong_answers': fresh}, {'verdict': 'pass'}])
            with patch('quiz_backend.quiz.term_quiz.request_json', provider), patch.object(
                    engine, 'prepare_coding', side_effect=AssertionError('MC invoked coding generation')):
                state = engine.start(dict(quiz_type='multiple-choice', direction=direction, length=1,
                                          question_ids=[self.row['source_id']]))
                old = state['question']
                state = engine.operate('regenerate', dict(session_id=state['session_id'], question_id=old['question_id']))
            new = state['question']
            self.assertNotEqual(old['question_id'], new['question_id'])
            self.assertEqual(old['source_id'], new['source_id'])
            self.assertEqual(len(set(old['choices']) & set(new['choices'])), 1)
            self.assertCountEqual(cached_answers(self.row, direction == 'reverse'), fresh)
            self.assertEqual(provider.call_count, 5)
            repeat = Mock(return_value={'wrong_answers': original, 'verdict': 'pass'})
            with patch('quiz_backend.quiz.term_quiz.request_json', repeat), self.assertRaisesRegex(ValueError, 'after 3 attempts'):
                engine.operate('regenerate', dict(session_id=state['session_id'], question_id=new['question_id']))
            self.assertEqual(repeat.call_count, 3)
            self.assertEqual(engine.operate('resume', dict(session_id=state['session_id']))['question'], new)

    def test_resume_discards_displayed_options_that_disagree_with_reviewed_choices(self):
        engine = QuizEngine(self.backend)
        provider = Mock(side_effect=[{'wrong_answers': self.bio['reverse']}, {'verdict': 'pass'}])
        with patch('quiz_backend.quiz.term_quiz.request_json', provider):
            state = engine.start(dict(quiz_type='multiple-choice', direction='reverse', length=1,
                                      question_ids=[self.row['source_id']]))
        old_id = state['question']['question_id']
        saved = engine.sessions[state['session_id']]['question']
        saved['answers'][0]['text'] = 'Function'
        engine.save()
        resumed = QuizEngine(self.backend).operate('resume', dict(session_id=state['session_id']))
        self.assertNotEqual(resumed['question']['question_id'], old_id)
        self.assertCountEqual([a['text'] for a in resumed['question']['answers']], ['Ribosome', *self.bio['reverse']])

    def test_tampered_or_legacy_cache_expires_without_changing_study_history(self):
        for direction in self.bio:
            build_question(self.row, self.backend.terms, self.settings, direction,
                           request=Mock(return_value={'wrong_answers': self.bio[direction], 'verdict': 'pass'}))
        self.row.update(mastery=4, correct_count=8, incorrect_count=2, history=[{'correct': True}],
                        next_review='2030-01-01', last_seen='2026-11-01')
        progress = {k: deepcopy(self.row[k]) for k in ('mastery', 'correct_count', 'incorrect_count',
                                                        'history', 'next_review', 'last_seen')}
        for damage in ({'reverse_wrong_answers': self.python['reverse']}, {'distractor_format': 'pair-v1'},
                       {'reverse_wrong_answers': {'broken': True}}):
            self.row.update(damage)
            self.backend.save('term')
            row = next(r for r in QuizBackend(self.settings).terms if r['term'] == 'Ribosome')
            self.assertEqual(row['reverse_wrong_answers'], [])
            self.assertEqual({k: row[k] for k in progress}, progress)
            if 'distractor_format' in damage:
                self.assertEqual(row['wrong_answers'], [])
            disk = json.loads((Path(self.settings.data_path) / 'terms.json').read_text())
            self.assertEqual(next(r for r in disk if r['term'] == 'Ribosome'), row)
