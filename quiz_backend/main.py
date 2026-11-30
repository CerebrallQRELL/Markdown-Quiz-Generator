"""Terminal presentation only; application operations live in the backend."""
# Load argparse.
import argparse
# Use replace from dataclasses.
from dataclasses import replace
# Load json.
import json
# Load logging.
import logging
# Load random.
import random

# Use QuizBackend from backend.
from .backend import QuizBackend
# Use load_settings, save_settings from config.
from .config import load_settings, save_settings
# Use select_question from quiz.spaced_repetition.
from .quiz.spaced_repetition import select_question
# Use available_tags, filter_tags from quiz.selection.
from .quiz.selection import available_tags, filter_tags
# Use reset_quiz_data from notes.storage.
from .notes.storage import reset_quiz_data
# Use check_sandbox_available from services.sandbox.
from .services.sandbox import check_sandbox_available


# Choose.
def choose(label, choices, default=1):
    # Show '\n' + label in the terminal.
    print('\n' + label)
    # Read each (index, choice) from enumerate(choices, 1).
    for index, choice in enumerate(choices, 1):
        # Show f'{index}. {choice}' in the terminal.
        print(f'{index}. {choice}')
    # Repeat while True.
    while True:
        # Set answer from input(f'Choice [{default}]: ').strip() or str(default).
        answer = input(f'Choice [{default}]: ').strip() or str(default)
        # Take this branch when answer.isdigit() and 1 <= int(answer) <= len(choices).
        if answer.isdigit() and 1 <= int(answer) <= len(choices):
            # Return int(answer) - 1.
            return int(answer) - 1
        # Show 'Enter a listed number.' in the terminal.
        print('Enter a listed number.')


# Select tags.
def select_tags(records):
    # Use available_tags(records) to obtain tags.
    tags = available_tags(records)
    # Show '\nAvailable tags:' in the terminal.
    print('\nAvailable tags:')
    # Read each (i, tag) from enumerate(tags, 1).
    for i, tag in enumerate(tags, 1):
        # Show f'{i}. {tag}' in the terminal.
        print(f'{i}. {tag}')
    # Repeat while True.
    while True:
        # Use input('Tags (numbers separated by commas; Enter = All): ').strip() to obtain value.
        value = input('Tags (numbers separated by commas; Enter = All): ').strip()
        # Take this branch when not value.
        if not value:
            # Return filter_tags(records).
            return filter_tags(records)
        # Use value.replace(',', ' ').split() to obtain parts.
        parts = value.replace(',', ' ').split()
        # Take this branch when all((v.isdigit() and 1 <= int(v) <= len(tags) for v in parts)).
        if all(v.isdigit() and 1 <= int(v) <= len(tags) for v in parts):
            # Return filter_tags(records, [tags[int(v) - 1] for v in parts]).
            return filter_tags(records, [tags[int(v) - 1] for v in parts])
        # Show 'Enter available tag numbers.' in the terminal.
        print('Enter available tag numbers.')


# Quiz length.
def quiz_length(default):
    # Repeat while True.
    while True:
        # Set value from the values of str, default, input.
        value = input(f'Quiz length [{default}] (0 = until quitting): ').strip() or str(default)
        # Take this branch when value.isdigit().
        if value.isdigit():
            # Return int(value).
            return int(value)
        # Show 'Enter a nonnegative whole number.' in the terminal.
        print('Enter a nonnegative whole number.')


# Play terms.
def play_terms(backend):
    # Use select_tags(backend.terms) to obtain records.
    records = select_tags(backend.terms)
    # Take this branch when not records.
    if not records:
        # Show 'No matching terms. Rescan Markdown first.' in the terminal.
        print('No matching terms. Rescan Markdown first.')
        # Finish this operation early.
        return
    # Set direction from the values of choose.
    direction = ['random', 'forward', 'reverse'][choose('Question direction',
        ['Random', 'Term → Definition', 'Definition → Term'])]  # Complete the inputs for direction.
    # Use quiz_length(backend.settings.default_quiz_length) to obtain length.
    length = quiz_length(backend.settings.default_quiz_length)
    # Prepare (count, previous) for this operation.
    count, previous = 0, None
    # Repeat while records and (length == 0 or count < length).
    while records and (length == 0 or count < length):
        # Set eligible from [r for r in records if r['source_id'] != previous] or records.
        eligible = [r for r in records if r['source_id'] != previous] or records
        # Use select_question(eligible) to obtain record.
        record = select_question(eligible)
        # Handle Value Error, Runtime Error during this operation.
        try:
            # Use backend.term_question(record, direction) to obtain question.
            question = backend.term_question(record, direction)
        except (ValueError, RuntimeError) as exc:  # Handle (ValueError, RuntimeError) from the preceding operation.
            # Show f"Skipping {record['term']}: {exc}" in the terminal.
            print(f"Skipping {record['term']}: {exc}")
            # Remove record from records.
            records.remove(record)
            # Advance to the next iteration.
            continue
        # Show '\n' + question['prompt'] in the terminal.
        print('\n' + question['prompt'])
        # Read each (letter, choice) from zip('ABCD', question['choices']).
        for letter, choice in zip('ABCD', question['choices']):
            # Show f'{letter}. {choice}' in the terminal.
            print(f'{letter}. {choice}')
        # Repeat while True.
        while True:
            # Use input('Answer A–D (q = quit): ').strip().upper() to obtain answer.
            answer = input('Answer A–D (q = quit): ').strip().upper()
            # Take this branch when answer == 'Q'.
            if answer == 'Q':
                # Finish this operation early.
                return
            # Take this branch when answer in ('A', 'B', 'C', 'D').
            if answer in ('A', 'B', 'C', 'D'):
                # Leave this loop.
                break
            # Show 'Enter A, B, C, D, or q.' in the terminal.
            print('Enter A, B, C, D, or q.')
        # Use backend.answer_term(question, 'ABCD'.index(answer)) to obtain correct.
        correct = backend.answer_term(question, 'ABCD'.index(answer))
        # Show the values of correct, question in the terminal.
        print('Correct!' if correct else 'Incorrect. Correct answer: ' + question['choices'][question['correct_index']])
        # Update count.
        count += 1
        # Set previous from record['source_id'].
        previous = record['source_id']


# Play code.
def play_code(backend):
    # Use select_tags(backend.codes) to obtain records.
    records = select_tags(backend.codes)
    # Take this branch when not records.
    if not records:
        # Show 'No matching Python blocks. Rescan Markdown first.' in the terminal.
        print('No matching Python blocks. Rescan Markdown first.')
        # Finish this operation early.
        return
    # Call check_sandbox_available with backend.settings.
    check_sandbox_available(backend.settings)
    # Prepare modes for this operation.
    modes = ['easy', 'medium', 'hard', 'random']
    # Set mode from the values of modes, choose, backend.
    mode = modes[choose('Code difficulty', ['Easy', 'Medium', 'Hard', 'Random'],
                        modes.index(backend.settings.default_code_difficulty) + 1)]  # Complete the inputs for mode.
    # Use quiz_length(backend.settings.default_quiz_length) to obtain length.
    length = quiz_length(backend.settings.default_quiz_length)
    # Set count to 0.
    count = 0
    # Repeat while records and (length == 0 or count < length).
    while records and (length == 0 or count < length):
        # Use select_question(records) to obtain record.
        record = select_question(records)
        # Choose difficulty based on mode == 'random'.
        difficulty = random.choice(modes[:3]) if mode == 'random' else mode
        # Handle Value Error, Runtime Error during this operation.
        try:
            # Call backend.code_question with record.
            backend.code_question(record, difficulty)
            # Repeat while True.
            while True:
                # Show f"\n{record['source_file']} — {difficulty}\n{record['blank_code']}" in the terminal.
                print(f"\n{record['source_file']} — {difficulty}\n{record['blank_code']}")
                # Show 'Expected output:\n' + record['expected_output'] in the terminal.
                print('Expected output:\n' + record['expected_output'])
                # Use input('Fill <BLANK> (:q quit, :r regenerate, :multi multiline): ') to obtain answer.
                answer = input('Fill <BLANK> (:q quit, :r regenerate, :multi multiline): ')
                # Take this branch when answer == ':q'.
                if answer == ':q':
                    # Finish this operation early.
                    return
                # Take this branch when answer == ':r'.
                if answer == ':r':
                    # Call backend.code_question with record.
                    backend.code_question(record, difficulty, regenerate=True)
                    # Advance to the next iteration.
                    continue
                # Take this branch when answer == ':multi'.
                if answer == ':multi':
                    # Show 'Enter replacement lines; finish with :end on its own line.' in the terminal.
                    print('Enter replacement lines; finish with :end on its own line.')
                    # Prepare lines for this operation.
                    lines = []
                    # Repeat while (line := input()) != ':end'.
                    while (line := input()) != ':end':
                        # Append line to lines.
                        lines.append(line)
                    # Use '\n'.join(lines) to obtain answer.
                    answer = '\n'.join(lines)
                # Use backend.answer_code(record, answer) to obtain (correct, result).
                correct, result = backend.answer_code(record, answer)
                # Show '\nProgram output:\n' + (result.stdout if result.stdout else '(no output)') in the terminal.
                print('\nProgram output:\n' + (result.stdout if result.stdout else '(no output)'))
                # Show the values of correct, record in the terminal.
                print('Correct!' if correct else 'Incorrect. Expected output:\n' + record['expected_output'])
                # Take this branch when result.stderr.
                if result.stderr:
                    # Show 'Errors:\n' + result.stderr in the terminal.
                    print('Errors:\n' + result.stderr)
                # Take this branch when result.timed_out or result.output_limited.
                if result.timed_out or result.output_limited:
                    # Show 'Sandbox time/output limit exceeded.' in the terminal.
                    print('Sandbox time/output limit exceeded.')
                # Leave this loop.
                break
        except (ValueError, RuntimeError) as exc:  # Handle (ValueError, RuntimeError) from the preceding operation.
            # Show f'Skipping code block: {exc}' in the terminal.
            print(f'Skipping code block: {exc}')
            # Remove record from records.
            records.remove(record)
        # Update count.
        count += 1


# Manage terms.
def manage_terms(backend):
    # Take this branch when not backend.terms.
    if not backend.terms:
        # Show 'No stored terms. Rescan Markdown first.' in the terminal.
        print('No stored terms. Rescan Markdown first.')
        # Finish this operation early.
        return
    # Collect labels from backend.terms.
    labels = [r['term'] + f" ({r['source_file']})" + (' [inactive]' if not r.get('active') else '') for r in backend.terms]
    # Use choose('Stored terms', labels + ['Back']) to obtain selected.
    selected = choose('Stored terms', labels + ['Back'])
    # Take this branch when selected == len(labels).
    if selected == len(labels):
        # Finish this operation early.
        return
    # Set record from backend.terms[selected].
    record = backend.terms[selected]
    # Repeat while True.
    while True:
        # Use choose(…) to obtain action.
        action = choose('Term options', ['View term', 'Regenerate wrong answers', 'View mastery',
            'View statistics', 'Reset mastery', 'Back'])  # Complete the inputs for action.
        # Take this branch when action == 0.
        if action == 0:
            # Show json.dumps(record, indent=2, ensure_ascii=False) in the terminal.
            print(json.dumps(record, indent=2, ensure_ascii=False))
        # Take this branch when action == 1.
        elif action == 1:
            # Call backend.regenerate_term with record.
            backend.regenerate_term(record)
            # Show 'Wrong answers regenerated; progress preserved.' in the terminal.
            print('Wrong answers regenerated; progress preserved.')
        # Take this branch when action == 2.
        elif action == 2:
            # Show f"Mastery: {record['mastery']}; next review: {record.get('next_review')}" in the terminal.
            print(f"Mastery: {record['mastery']}; next review: {record.get('next_review')}")
        # Take this branch when action == 3.
        elif action == 3:
            # Show the values of record in the terminal.
            print(f"Correct: {record['correct_count']}; incorrect: {record['incorrect_count']}; last seen: {record.get('last_seen')}")
        # Take this branch when action == 4.
        elif action == 4:
            # Call backend.reset with record.
            backend.reset(record)
            # Show 'Mastery reset; historical statistics preserved.' in the terminal.
            print('Mastery reset; historical statistics preserved.')
        else:  # Use the alternative path when the preceding condition does not apply.
            # Finish this operation early.
            return


# Edit settings.
def edit_settings(backend):
    # Use backend.settings.editable_values() to obtain values.
    values = backend.settings.editable_values()
    # Collect the items in keys.
    keys = list(values)
    # Use choose(…) to obtain index.
    index = choose('Settings (environment overrides apply on restart)',
        [f'{key}: {values[key]}' for key in keys] + ['Back'])  # Complete the inputs for index.
    # Take this branch when index == len(keys).
    if index == len(keys):
        # Return backend.
        return backend
    # Set key from keys[index].
    key = keys[index]
    # Take this branch when key == 'data_path'.
    if key == 'data_path':
        # Show the supplied literal in the terminal.
        print('To select another data directory, restart with DATA_PATH or --data. Data is not moved automatically.')
        # Return backend.
        return backend
    # Use type(values[key])(input(f'New {key}: ').strip()) to obtain value.
    value = type(values[key])(input(f'New {key}: ').strip())
    # Use replace(backend.settings, **{key: value}).validate() to obtain updated.
    updated = replace(backend.settings, **{key: value}).validate()
    # Call save_settings with updated.
    save_settings(updated)
    # Set backend.settings from updated.
    backend.settings = updated
    # Show 'Settings saved. Rescan after changing vault_path.' in the terminal.
    print('Settings saved. Rescan after changing vault_path.')
    # Return backend.
    return backend


# Run the main entry point.
def main(argv=None):
    # Use argparse.ArgumentParser(description='Markdown Quiz Generator') to obtain parser.
    parser = argparse.ArgumentParser(description='Markdown Quiz Generator')
    # Call parser.add_argument with '--vault'.
    parser.add_argument('--vault', help='Markdown notes directory')
    # Call parser.add_argument with '--data'.
    parser.add_argument('--data', help='JSON data directory')
    # Call parser.add_argument with '--verbose'.
    parser.add_argument('--verbose', action='store_true')
    # Call parser.add_argument with 'command'.
    parser.add_argument('command', nargs='?', choices=['rescan', 'terms', 'tags', 'term-quiz', 'code-quiz', 'reset-json'])
    # Use parser.parse_args(argv) to obtain args.
    args = parser.parse_args(argv)
    # Basic Config on logging.
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format='%(levelname)s: %(message)s')  # Supply format.
    # Handle EOFError, Keyboard Interrupt, Value Error, Runtime Error, OSError during this operation.
    try:
        # Take this branch when args.data.
        if args.data:
            # Load the settings belonging to the chosen data directory.
            import os
            # Set os.environ['DATA_PATH'] from args.data.
            os.environ['DATA_PATH'] = args.data
        # Use load_settings() to obtain settings.
        settings = load_settings()
        # Take this branch when args.vault.
        if args.vault:
            # Set settings.vault_path from args.vault.
            settings.vault_path = args.vault
        # Take this branch when args.command == 'reset-json'.
        if args.command == 'reset-json':
            # Set kind from the values of choose.
            kind = ['terms', 'code', 'all'][choose('Reset JSON data',
                ['Multiple-choice data', 'Code quiz data', 'Both'], default=3)]  # Supply default.
            # Show the values of kind in the terminal.
            print(f'This clears {kind} quiz data, including generated questions, mastery, and history.')
            # Show the values of settings in the terminal.
            print(f'Data folder: {settings.data_path}. A backup will be saved; settings are preserved.')
            # Take this branch when input('Type RESET to continue: ').strip() != 'RESET'.
            if input('Type RESET to continue: ').strip() != 'RESET':
                # Show 'Reset canceled.' in the terminal.
                print('Reset canceled.')
                # Return 0.
                return 0
            # Use reset_quiz_data(settings.data_path, kind) to obtain backup.
            backup = reset_quiz_data(settings.data_path, kind)
            # Show f'Quiz JSON reset. Backup: {backup}' in the terminal.
            print(f'Quiz JSON reset. Backup: {backup}')
            # Show 'The quiz launchers will read your Markdown again on their next run.' in the terminal.
            print('The quiz launchers will read your Markdown again on their next run.')
            # Return 0.
            return 0
        # Use QuizBackend(settings) to obtain backend.
        backend = QuizBackend(settings)
        # Call save_settings with settings.
        save_settings(settings)
        # Take this branch when args.command in ('term-quiz', 'code-quiz').
        if args.command in ('term-quiz', 'code-quiz'):
            # Choose rows based on args.command == 'term-quiz'.
            rows = backend.terms if args.command == 'term-quiz' else backend.codes
            # Take this branch when not rows.
            if not rows:
                # Read each error from backend.rescan().
                for error in backend.rescan():
                    # Show error in the terminal.
                    print(error)
            # Call play_terms if args.command == 'term-quiz' else play_code with backend.
            (play_terms if args.command == 'term-quiz' else play_code)(backend)
            # Return 0.
            return 0
        # Take this branch when args.command == 'rescan'.
        if args.command == 'rescan':
            # Read each error from backend.rescan().
            for error in backend.rescan():
                # Show error in the terminal.
                print(error)
            # Show the values of len, filter_tags, backend in the terminal.
            print(f'{len(filter_tags(backend.terms))} active terms; {len(filter_tags(backend.codes))} active Python blocks.')
            # Return 0.
            return 0
        # Take this branch when args.command in ('terms', 'tags').
        if args.command in ('terms', 'tags'):
            # Show json.dumps(…) in the terminal.
            print(json.dumps(available_tags(backend.terms) if args.command == 'tags' else backend.terms, indent=2, ensure_ascii=False))
            # Return 0.
            return 0
        # Repeat while True.
        while True:
            # Use choose(…) to obtain action.
            action = choose('Markdown Quiz Generator', ['Term Quiz', 'Code Quiz', 'Rescan Markdown',
                'View Terms', 'Settings', 'Exit'])  # Complete the inputs for action.
            # Handle Value Error, Runtime Error, OSError during this operation.
            try:
                # Take this branch when action == 0.
                if action == 0:
                    # Call play_terms with backend.
                    play_terms(backend)
                # Take this branch when action == 1.
                elif action == 1:
                    # Call play_code with backend.
                    play_code(backend)
                # Take this branch when action == 2.
                elif action == 2:
                    # Read each error from backend.rescan().
                    for error in backend.rescan():
                        # Show error in the terminal.
                        print(error)
                    # Show the values of len, filter_tags, backend in the terminal.
                    print(f'Scan complete: {len(filter_tags(backend.terms))} terms, {len(filter_tags(backend.codes))} Python blocks.')
                # Take this branch when action == 3.
                elif action == 3:
                    # Call manage_terms with backend.
                    manage_terms(backend)
                # Take this branch when action == 4.
                elif action == 4:
                    # Call edit_settings with backend.
                    edit_settings(backend)
                else:  # Use the alternative path when the preceding condition does not apply.
                    # Return 0.
                    return 0
            except (ValueError, RuntimeError, OSError) as exc:  # Handle (ValueError, RuntimeError, OSError) from the preceding operation.
                # Show f'Unable to complete action: {exc}' in the terminal.
                print(f'Unable to complete action: {exc}')
    except (EOFError, KeyboardInterrupt):  # Handle (EOFError, KeyboardInterrupt) from the preceding operation.
        # Show '\nGoodbye. Answered questions have been saved.' in the terminal.
        print('\nGoodbye. Answered questions have been saved.')
        # Return 0.
        return 0
    except (ValueError, RuntimeError, OSError) as exc:  # Handle (ValueError, RuntimeError, OSError) from the preceding operation.
        # Show f'Error: {exc}' in the terminal.
        print(f'Error: {exc}')
        # Return 1.
        return 1


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Report System Exit.
    raise SystemExit(main())
