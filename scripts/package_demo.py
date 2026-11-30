"""Bundle a Docker GUI demo with only test fixtures and this plugin."""
# Load json.
import json
# Use Path from pathlib.
from pathlib import Path
# Load shutil.
import shutil
# Use ZipFile, ZIP_DEFLATED from zipfile.
from zipfile import ZipFile, ZIP_DEFLATED

# Set ROOT from Path(__file__).resolve().parents[1].
ROOT = Path(__file__).resolve().parents[1]
# Prepare DEMO_NOTES for this operation.
DEMO_NOTES = (
    'deployment/demo-notes/Chemistry.md',
    'deployment/demo-notes/Membranes.md',
    'deployment/demo-notes/Python Input.md',
    'deployment/demo-notes/Biology.md',  # Complete the inputs for DEMO_NOTES.
    'deployment/demo-notes/Python Basics.md',  # Complete the inputs for DEMO_NOTES.
)


def package_demo(root=ROOT):
    """Stage a runnable, sample-only demo and return its directory and archive."""
    # Resolve the path for root.
    root = Path(root)
    # Set version from the values of json, root.
    version = json.loads((root / 'obsidian_plugin/manifest.json').read_text(encoding='utf-8'))['version']
    # Set name from f'markdown-quiz-demo-{version}'.
    name = f'markdown-quiz-demo-{version}'
    # Set output from root / 'dist'.
    output = root / 'dist'
    # Set folder from output / name.
    folder = output / name
    # Prepare files for this operation.
    files = {
        'docker-compose.demo.yml': 'compose.yaml',  # Supply docker-compose.demo.yml.
        'deployment/demo.env.example': '.env.example',  # Supply deployment/demo.env.example.
        'deployment/start-demo.ps1': 'start-demo.ps1',  # Supply deployment/start-demo.ps1.
        'deployment/start-demo.cmd': 'Start-Demo.cmd',  # Supply deployment/start-demo.cmd.
        'deployment/stop-demo.cmd': 'Stop-Demo.cmd',  # Supply deployment/stop-demo.cmd.
        'docs/DEMO.md': 'README.md',  # Supply docs/DEMO.md.
    }
    # Prepare unchanged for this operation.
    unchanged = [*DEMO_NOTES, 'vault/example.md', '.dockerignore', 'LICENSE']
    # Call unchanged.extend with the values of name.
    unchanged.extend(f'deployment/{name}' for name in (
        'compose.runner.yaml', 'compose.ollama.yaml', 'compose.ollama-hardware.yaml', 'quiz-compose.cmd', 'quiz-compose.sh', 'Dockerfile', 'Dockerfile.demo', 'seed_demo.py',  # Complete the inputs for unchanged.extend.
        'bootstrap_server.py', 'run_demo_backend.py', 'watch_demo_plugin.mjs'))  # Complete the inputs for unchanged.extend.
    # Call unchanged.extend with the values of name.
    unchanged.extend(f'obsidian_plugin/{name}' for name in (
        'main.js', 'manifest.json', 'styles.css', 'supervisor.cjs', 'package.json', 'pnpm-lock.yaml',  # Complete the inputs for unchanged.extend.
        'pnpm-workspace.yaml', 'esbuild.config.mjs', 'tsconfig.json'))  # Complete the inputs for unchanged.extend.
    # Read each (directory, pattern) from (('quiz_backend', '*.py'), ('obsidian_plugin/src', '*.ts')).
    for directory, pattern in (('quiz_backend', '*.py'), ('obsidian_plugin/src', '*.ts')):
        # Call unchanged.extend with the values of path, pattern, root, directory.
        unchanged.extend(path.relative_to(root).as_posix() for path in (root / directory).rglob(pattern))
    # Call files.update with ((name, name) for name in unchanged).
    files.update((name, name) for name in unchanged)
    # Collect missing from files.
    missing = [name for name in files if not (root / name).is_file()]
    # Take this branch when missing.
    if missing:
        # Report File Not Found Error.
        raise FileNotFoundError(f'Demo inputs missing: {", ".join(missing)}')
    # Read each (relative, target) from files.items().
    for relative, target in files.items():
        # Set path from folder / target.
        path = folder / target
        # Call path.parent.mkdir().
        path.parent.mkdir(parents=True, exist_ok=True)
        # Call shutil.copy2 with root / relative.
        shutil.copy2(root / relative, path)
    # Explicit file list excludes runtime volumes, profiles, .env, personal data,
    # executables, credentials, and anything a previous demo run may have created.
    archive_path = output / f'{name}.zip'
    # Keep ZipFile(archive_path, 'w', ZIP_DEFLATED) active for this block.
    with ZipFile(archive_path, 'w', ZIP_DEFLATED) as archive:
        # Read each target from sorted(files.values()).
        for target in sorted(files.values()):
            # Write the combined value to archive.
            archive.write(folder / target, f'{name}/{target}')
    # Show folder in the terminal.
    print(folder)
    # Show archive_path in the terminal.
    print(archive_path)
    # Return (folder, archive_path).
    return folder, archive_path


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Package demo.
    package_demo()
