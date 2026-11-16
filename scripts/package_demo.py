"""Bundle a Docker GUI demo with only test fixtures and this plugin."""
import json
from pathlib import Path
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def package_demo(root=ROOT):
    root = Path(root)
    version = json.loads((root / 'obsidian_plugin/manifest.json').read_text(encoding='utf-8'))['version']
    name = f'markdown-quiz-demo-{version}'
    output = root / 'dist'
    folder = output / name
    files = {
        'docker-compose.demo.yml': 'compose.yaml',
        'deployment/demo.env.example': '.env.example',
        'deployment/start-demo.ps1': 'start-demo.ps1',
        'deployment/start-demo.cmd': 'Start-Demo.cmd',
        'deployment/stop-demo.cmd': 'Stop-Demo.cmd',
        'docs/DEMO.md': 'README.md',
        'deployment/Dockerfile.demo': 'deployment/Dockerfile.demo',
        'deployment/seed_demo.py': 'deployment/seed_demo.py',
        'deployment/run_demo_backend.py': 'deployment/run_demo_backend.py',
        'deployment/watch_demo_plugin.mjs': 'deployment/watch_demo_plugin.mjs',
        '.dockerignore': '.dockerignore',
        'LICENSE': 'LICENSE',
    }
    files.update({p.relative_to(root).as_posix(): p.relative_to(root).as_posix()
                  for p in (root / 'quiz_backend').rglob('*.py')})
    files.update({p.relative_to(root).as_posix(): p.relative_to(root).as_posix()
                  for p in (root / 'deployment/demo-notes').glob('*.md')})
    for item in ('main.js', 'manifest.json', 'styles.css', 'package.json', 'pnpm-lock.yaml',
                 'pnpm-workspace.yaml', 'esbuild.config.mjs', 'tsconfig.json'):
        files[f'obsidian_plugin/{item}'] = f'obsidian_plugin/{item}'
    files.update({p.relative_to(root).as_posix(): p.relative_to(root).as_posix()
                  for p in (root / 'obsidian_plugin/src').rglob('*.ts')})
    for relative, target in files.items():
        path = folder / target
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / relative, path)
    # Explicit file list excludes runtime volumes, profiles, .env, personal data,
    # executables, credentials, and anything a previous demo run may have created.
    archive_path = output / f'{name}.zip'
    with ZipFile(archive_path, 'w', ZIP_DEFLATED) as archive:
        for target in sorted(files.values()):
            archive.write(folder / target, f'{name}/{target}')
    print(folder)
    print(archive_path)
    return folder, archive_path


if __name__ == '__main__':
    package_demo()
