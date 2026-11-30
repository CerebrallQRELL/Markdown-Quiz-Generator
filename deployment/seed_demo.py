"""Create a fresh demo vault/profile from test fixtures, never personal data."""
# Load hashlib.
import hashlib
# Load json.
import json
# Load os.
import os
# Use Path from pathlib.
from pathlib import Path
# Load shutil.
import shutil
# Load time.
import time

# Set PLUGIN to 'markdown-quiz-generator'.
PLUGIN = 'markdown-quiz-generator'


# Seed.
def seed(config=Path('/config'), source=Path('/seed')):
    # Prepare (config, source) for this operation.
    config, source = Path(config), Path(source)
    # Set vault from config / 'vault'.
    vault = config / 'vault'
    # Set obsidian from vault / '.obsidian'.
    obsidian = vault / '.obsidian'
    # Set plugins from obsidian / 'plugins'.
    plugins = obsidian / 'plugins'
    # Call plugins.mkdir().
    plugins.mkdir(parents=True, exist_ok=True)
    # Enforce the following requirement: This demo requires a fresh volume with only Markdown Quiz Generator.
    if any(p.name != PLUGIN for p in plugins.iterdir()):
        # Report Value Error.
        raise ValueError('This demo requires a fresh volume with only Markdown Quiz Generator.')
    # Set target from plugins / PLUGIN.
    target = plugins / PLUGIN
    # Call target.mkdir().
    target.mkdir(exist_ok=True)
    # Read each name from ('main.js', 'manifest.json', 'styles.css').
    for name in ('main.js', 'manifest.json', 'styles.css'):
        # Call shutil.copy2 with source / 'plugin' / name.
        shutil.copy2(source / 'plugin' / name, target / name)

    # Initial json.
    def initial_json(path, value):
        # Take this branch when not path.exists().
        if not path.exists():
            # Call path.parent.mkdir().
            path.parent.mkdir(parents=True, exist_ok=True)
            # Call path.write_text with json.dumps(value, indent=2).
            path.write_text(json.dumps(value, indent=2), encoding='utf-8')

    # Set marker from config / '.markdown-quiz-demo.json'.
    marker = config / '.markdown-quiz-demo.json'
    # Take this branch when not marker.exists().
    if not marker.exists():
        # Read the environment override for model.
        model = os.getenv('OLLAMA_MODEL', 'qwen2.5-coder:7b')
        # Read each note from (source / 'notes').glob('*.md').
        initial_json(obsidian / 'community-plugins.json', [PLUGIN])
        # Call initial_json with obsidian / 'core-plugins.json'.
        initial_json(obsidian / 'core-plugins.json', ['file-explorer', 'switcher', 'command-palette', 'editor-status'])
        # Call initial_json with target / 'data.json'.
        initial_json(target / 'data.json', {
            'connectionMode': 'local', 'backendUrl': 'https://127.0.0.1:8765',  # Supply connectionMode, backendUrl.
            'length': 5, 'direction': 'reverse',  # Supply pythonPath, length, direction.
            'difficulty': 'easy', 'quizType': 'multiple-choice',  # Supply difficulty, quizType.
            'generationProvider': 'ollama', 'ollamaModel': model,  # Supply generationProvider, ollamaModel.
            'quizModels': {'multiple-choice': os.getenv('MULTIPLE_CHOICE_MODEL') or model, 'coding': model},  # Supply quizModels, multiple-choice, coding.
            'collapsed': {'generation-multiple-choice': True, 'generation-coding': True},  # Supply collapsed, generation-multiple-choice, generation-coding.
            'inline': True, 'reading': True, 'livePreview': True,  # Supply inline, reading, livePreview.
        })
        # Call initial_json with obsidian / 'workspace.json'.
        initial_json(obsidian / 'workspace.json', {
            'main': {'id': 'demo-main', 'type': 'split', 'direction': 'horizontal', 'children': [  # Supply main, id, type, direction.
                {'id': 'demo-notes', 'type': 'tabs', 'children': [{'id': 'demo-note', 'type': 'leaf',  # Supply id, type, children.
                    'state': {'type': 'markdown', 'state': {'file': 'Python Basics.md', 'mode': 'preview'}, 'title': 'Python Basics'}}]},  # Supply state, type, title.
            ]},
            'left': {'id': 'demo-left', 'type': 'split', 'direction': 'horizontal', 'width': 200, 'collapsed': False,  # Supply left, id, type, direction.
                'children': [{'id': 'demo-files', 'type': 'tabs', 'children': [{'id': 'demo-explorer', 'type': 'leaf',  # Supply children, id, type.
                    'state': {'type': 'file-explorer', 'state': {}}}]}]},  # Supply state, type.
            'active': 'demo-note',  # Supply active.
        })
        # Set identity from hashlib.sha256(str(vault).encode()).hexdigest()[:16].
        identity = hashlib.sha256(str(vault).encode()).hexdigest()[:16]
        # Call initial_json with config / '.config' / 'obsidian' / 'obsidian.json'.
        initial_json(config / '.config' / 'obsidian' / 'obsidian.json', {
            'vaults': {identity: {'path': str(vault), 'ts': int(time.time() * 1000), 'open': True}},  # Supply vaults, path, ts, open.
        })
        # Call initial_json with marker.
    # Older volumes already received the two original notes. Install new samples
    # once while respecting any edits, name collisions, or deliberate deletions.
    profile = json.loads(marker.read_text(encoding='utf-8')) if marker.exists() else {}
    installed = set(profile.get('sample_notes', ['Biology.md', 'Python Basics.md'] if profile else []))
    for note in sorted((source / 'notes').glob('*.md')):
        if note.name not in installed:
            if not (vault / note.name).exists():
                shutil.copy2(note, vault / note.name)
            installed.add(note.name)
    if sorted(installed) != profile.get('sample_notes'):
        profile.update(test_data_only=True, plugin=PLUGIN, sample_notes=sorted(installed))
        pending = marker.with_suffix('.tmp')
        pending.write_text(json.dumps(profile, indent=2), encoding='utf-8')
        pending.replace(marker)
    # Deliberately do not seed trust decisions, accounts, local storage, or keys.
    if os.name != 'nt' and os.geteuid() == 0:
        # Read each path from [config, *config.rglob('*')].
        for path in [config, *config.rglob('*')]:
            # Take this branch when not path.is_symlink().
            if not path.is_symlink():
                # Call os.chown with path.
                os.chown(path, 1000, 1000)
    # Show the supplied literal in the terminal.
    print('Demo vault/profile prepared; only test notes and Markdown Quiz Generator are installed.')


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Seed.
    seed()
