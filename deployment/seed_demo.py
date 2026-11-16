"""Create a fresh demo vault/profile from test fixtures, never personal data."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

PLUGIN = 'markdown-quiz-generator'


def seed(config=Path('/config'), source=Path('/seed')):
    config, source = Path(config), Path(source)
    vault = config / 'vault'
    obsidian = vault / '.obsidian'
    plugins = obsidian / 'plugins'
    plugins.mkdir(parents=True, exist_ok=True)
    if any(p.name != PLUGIN for p in plugins.iterdir()):
        raise ValueError('This demo requires a fresh volume with only Markdown Quiz Generator.')
    target = plugins / PLUGIN
    target.mkdir(exist_ok=True)
    for name in ('main.js', 'manifest.json', 'styles.css'):
        shutil.copy2(source / 'plugin' / name, target / name)

    def initial_json(path, value):
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value, indent=2), encoding='utf-8')

    marker = config / '.markdown-quiz-demo.json'
    if not marker.exists():
        model = os.getenv('OLLAMA_MODEL', 'qwen2.5-coder:7b')
        for note in (source / 'notes').glob('*.md'):
            if not (vault / note.name).exists():
                shutil.copy2(note, vault / note.name)
        initial_json(obsidian / 'community-plugins.json', [PLUGIN])
        initial_json(obsidian / 'core-plugins.json', ['file-explorer', 'switcher', 'command-palette', 'editor-status'])
        initial_json(target / 'data.json', {
            'connectionMode': 'local', 'backendUrl': 'http://127.0.0.1:8765',
            'pythonPath': 'python3', 'length': 5, 'direction': 'reverse',
            'difficulty': 'easy', 'quizType': 'multiple-choice',
            'generationProvider': 'ollama', 'ollamaModel': model,
            'quizModels': {'multiple-choice': model, 'coding': model},
            'collapsed': {'generation-multiple-choice': True, 'generation-coding': True},
            'inline': True, 'reading': True, 'livePreview': True,
        })
        initial_json(obsidian / 'workspace.json', {
            'main': {'id': 'demo-main', 'type': 'split', 'direction': 'horizontal', 'children': [
                {'id': 'demo-notes', 'type': 'tabs', 'children': [{'id': 'demo-note', 'type': 'leaf',
                    'state': {'type': 'markdown', 'state': {'file': 'Python Basics.md', 'mode': 'preview'}, 'title': 'Python Basics'}}]},
            ]},
            'left': {'id': 'demo-left', 'type': 'split', 'direction': 'horizontal', 'width': 200, 'collapsed': False,
                'children': [{'id': 'demo-files', 'type': 'tabs', 'children': [{'id': 'demo-explorer', 'type': 'leaf',
                    'state': {'type': 'file-explorer', 'state': {}}}]}]},
            'active': 'demo-note',
        })
        identity = hashlib.sha256(str(vault).encode()).hexdigest()[:16]
        initial_json(config / '.config' / 'obsidian' / 'obsidian.json', {
            'vaults': {identity: {'path': str(vault), 'ts': int(time.time() * 1000), 'open': True}},
        })
        initial_json(marker, {'test_data_only': True, 'plugin': PLUGIN})
    # Deliberately do not seed trust decisions, accounts, local storage, or keys.
    if os.name != 'nt' and os.geteuid() == 0:
        for path in [config, *config.rglob('*')]:
            if not path.is_symlink():
                os.chown(path, 1000, 1000)
    print('Demo vault/profile prepared; only test notes and Markdown Quiz Generator are installed.')


if __name__ == '__main__':
    seed()
