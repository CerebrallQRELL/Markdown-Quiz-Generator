"""Run static checks, both test suites, and a real HTTP startup/persistence smoke test."""
# Load argparse.
import argparse
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Load shutil.
import shutil
# Load subprocess.
import subprocess
# Load sys.
import sys


# Run the run tests entry point.
def main():
    # Use argparse.ArgumentParser(description=__doc__) to obtain parser.
    parser = argparse.ArgumentParser(description=__doc__)
    # Call parser.add_argument with '--python-only'.
    parser.add_argument('--python-only', action='store_true',
                        help='Run the Python unit tests without frontend or smoke checks.')  # Supply help.
    # Use parser.parse_args() to obtain args.
    args = parser.parse_args()
    # Set root from Path(__file__).resolve().parents[1].
    root = Path(__file__).resolve().parents[1]
    # Prepare python_tests for this operation.
    python_tests = [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v']
    # Take this branch when args.python_only.
    if args.python_only:
        # Use subprocess.run(python_tests, cwd=root) to obtain result.
        result = subprocess.run(python_tests, cwd=root)
        # Take this branch when result.returncode == 0.
        if result.returncode == 0:
            # Show 'Python tests passed.' in the terminal.
            print('Python tests passed.', flush=True)
        # Return result.returncode.
        return result.returncode

    # Use shutil.which('pnpm') to obtain pnpm.
    pnpm = shutil.which('pnpm')
    # Enforce the following requirement: pnpm is required locally; use the documented Docker test command instead.
    if not pnpm:
        # Report System Exit.
        raise SystemExit('pnpm is required locally; use the documented Docker test command instead.')
    # Prepare commands for this operation.
    commands = [
        [sys.executable, '-m', 'ruff', 'check', '.'],  # Complete the inputs for commands.
        [pnpm, '--dir', 'obsidian_plugin', 'build'],  # Complete the inputs for commands.
        [pnpm, '--dir', 'obsidian_plugin', 'test'],  # Complete the inputs for commands.
        python_tests,  # Complete the inputs for commands.
        [sys.executable, 'scripts/smoke_http.py'],  # Complete the inputs for commands.
    ]
    # Take this branch when os.getenv('RUN_DOCKER_TESTS') == '1'.
    if os.getenv('RUN_DOCKER_TESTS') == '1':
        # Call subprocess.run with ['docker', 'pull', 'python:3.13-alpine'].
        subprocess.run(['docker', 'pull', 'python:3.13-alpine'], cwd=root, check=True)
    # Read each command from commands.
    for command in commands:
        # Show 'Running:' in the terminal.
        print('Running:', ' '.join(command), flush=True)
        # Call subprocess.run with command.
        subprocess.run(command, cwd=root, check=True)
    # Show the supplied literal in the terminal.
    print('PASS: lint, TypeScript type check/build, UI tests, Python tests, HTTP smoke test.', flush=True)


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Report System Exit.
    raise SystemExit(main())
