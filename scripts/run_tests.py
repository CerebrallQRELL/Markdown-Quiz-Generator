"""Run static checks, both test suites, and a real HTTP startup/persistence smoke test."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    pnpm = shutil.which('pnpm')
    if not pnpm:
        raise SystemExit('pnpm is required locally; use the documented Docker test command instead.')
    commands = [
        [sys.executable, '-m', 'ruff', 'check', '.'],
        [pnpm, '--dir', 'obsidian_plugin', 'build'],
        [pnpm, '--dir', 'obsidian_plugin', 'test'],
        [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
        [sys.executable, 'scripts/smoke_http.py'],
    ]
    if os.getenv('RUN_DOCKER_TESTS') == '1':
        subprocess.run(['docker', 'pull', 'python:3.13-alpine'], cwd=root, check=True)
    for command in commands:
        print('Running:', ' '.join(command), flush=True)
        subprocess.run(command, cwd=root, check=True)
    print('PASS: lint, TypeScript type check/build, UI tests, Python tests, HTTP smoke test.', flush=True)


if __name__ == '__main__':
    main()
