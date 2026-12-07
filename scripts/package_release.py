"""Create installable GitHub downloads, excluding user data and credentials."""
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
# Set SOURCE from ROOT / 'obsidian_plugin'.
SOURCE = ROOT / 'obsidian_plugin'
# Prepare SETUP_GUIDES for this operation.
SETUP_GUIDES = ('INSTALLATION.md', 'deployment/plugin/INSTALL.md', 'deployment/local-docker/INSTALL.md',
                'deployment/server/INSTALL.md', 'deployment/server-with-obsidian/INSTALL.md')
VIDEO = 'media/demo-video.mp4'
VIDEO_URL = 'https://cdn.jsdelivr.net/gh/CerebrallQRELL/Markdown-Quiz-Generator@1.4.1/media/demo-video.mp4'
VIDEO_PREVIEW = 'media/demo-preview.png'
# Prepare DEPLOYMENT_FILES for this operation.
DEPLOYMENT_FILES = (
    'local-docker/install-local.cmd', 'local-docker/install-local.ps1',
    'local-docker/install-local.sh', 'local-docker/configure-vault.cjs', 'local-docker/compose.local.yaml',
    'local-docker/docker-compose.yml', 'local-docker/INSTALL.md',
    'plugin/INSTALL.md',
    'server/DEPLOYMENT.md', 'server/.env.example', 'server/docker-compose.yml', 'server/INSTALL.md',
    'server/setup-server.sh', 'server/compose.ollama-hardware.yaml',
    'server-with-obsidian/.env.example', 'server-with-obsidian/docker-compose.yml',
    'server-with-obsidian/configure-browser-vault.cjs', 'server-with-obsidian/INSTALL.md',
    'images/Dockerfile', 'images/Dockerfile.dockerignore', 'images/bootstrap_server.py',
    'images/Dockerfile.plugin', 'images/Dockerfile.plugin.dockerignore',
)
# Prepare PLUGIN_INSTALL_FILES for this operation.
PLUGIN_INSTALL_FILES = ('main.js', 'manifest.json', 'styles.css', 'supervisor.cjs')
# Prepare PLUGIN_SOURCE_FILES for this operation.
PLUGIN_SOURCE_FILES = (
    'supervisor.cjs', '.gitignore',
    'README.md',  # Complete the inputs for PLUGIN_SOURCE_FILES.
    'esbuild.config.mjs',  # Complete the inputs for PLUGIN_SOURCE_FILES.
    'manifest.json',  # Complete the inputs for PLUGIN_SOURCE_FILES.
    'package.json',  # Complete the inputs for PLUGIN_SOURCE_FILES.
    'pnpm-lock.yaml',  # Complete the inputs for PLUGIN_SOURCE_FILES.
    'pnpm-workspace.yaml',  # Complete the inputs for PLUGIN_SOURCE_FILES.
    'styles.css',  # Complete the inputs for PLUGIN_SOURCE_FILES.
    'tsconfig.json',  # Complete the inputs for PLUGIN_SOURCE_FILES.
    'versions.json',  # Complete the inputs for PLUGIN_SOURCE_FILES.
)


def package():
    """Build the plugin install folder and versioned downloads from release inputs."""
    # Decode the JSON into manifest.
    manifest = json.loads((SOURCE / 'manifest.json').read_text(encoding='utf-8'))
    # Prepare (version, plugin_id) for this operation.
    version, plugin_id = manifest['version'], manifest['id']
    # Enforce the following requirement: Unexpected plugin ID
    if plugin_id != 'markdown-quiz-generator':
        # Report Value Error.
        raise ValueError('Unexpected plugin ID')
    # Catch stale documentation references or a missing plugin build before writing output.
    required = [*(ROOT / name for name in SETUP_GUIDES), ROOT / VIDEO, ROOT / VIDEO_PREVIEW,
                *(ROOT / name for name in ('deployment/images/Dockerfile',
                                           'deployment/images/Dockerfile.dockerignore',
                                           'deployment/images/bootstrap_server.py', 'vault/example.md')),
                *(SOURCE / name for name in PLUGIN_INSTALL_FILES)]
    # Collect missing from required.
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    # Take this branch when missing.
    if missing:
        # Report File Not Found Error.
        raise FileNotFoundError(f'Release inputs missing: {", ".join(missing)}')
    output = ROOT / 'dist'
    install = output / 'plugin' / plugin_id
    # Call install.mkdir().
    install.mkdir(parents=True, exist_ok=True)
    for directory in ('local-docker', 'server-deployment', 'server-with-obsidian', 'source-code'):
        (output / directory).mkdir(exist_ok=True)
    # Clean generated code from earlier staging runs while preserving legacy data for import.
    old = install / 'backend'
    previous = [old / 'backend.py']
    for package_name in ('quiz_backend', 'markdown_quiz'):
        previous.extend((old / package_name).rglob('*.py'))
    for path in previous:
        if path.is_file() and path.resolve().is_relative_to(install.resolve()):
            path.unlink()
    for name in PLUGIN_INSTALL_FILES:
        # Call shutil.copy2 with SOURCE / name.
        shutil.copy2(SOURCE / name, install / name)
    shutil.copy2(ROOT / VIDEO, install / 'demo-video.mp4')
    (install / 'INSTALL.md').write_text(
        (ROOT / 'deployment/plugin/INSTALL.md').read_text(encoding='utf-8').replace(
            VIDEO_URL, 'demo-video.mp4'), encoding='utf-8')
    # Sort the items for python_files.
    python_files = sorted((ROOT / 'quiz_backend').rglob('*.py'))
    build_files = [*python_files, *(ROOT / name for name in (
        '.dockerignore', 'vault/example.md', 'deployment/images/Dockerfile',
        'deployment/images/Dockerfile.dockerignore', 'deployment/images/bootstrap_server.py'))]
    # Collect plugin_entries from PLUGIN_INSTALL_FILES.
    plugin_entries = [(install / name, f'{plugin_id}/{name}') for name in PLUGIN_INSTALL_FILES]
    with ZipFile(install.parent / f'{plugin_id}-{version}.zip', 'w', ZIP_DEFLATED) as archive:
        for path, target in plugin_entries:
            archive.write(path, target)
        archive.write(install / 'INSTALL.md', f'{plugin_id}/INSTALL.md')
        archive.write(install / 'demo-video.mp4', f'{plugin_id}/demo-video.mp4')
    backend_files = [*python_files, *(ROOT / name for name in SETUP_GUIDES),
                     ROOT / 'requirements.txt',  # Complete the inputs for backend_files.
                     ROOT / '.dockerignore', ROOT / 'main.py', ROOT / 'deployment/server/DEPLOYMENT.md', ROOT / 'LICENSE',  # Complete the inputs for backend_files.
                     ROOT / 'vault' / 'example.md']  # Complete the inputs for backend_files.
    # Keep ZipFile(output / f'markdown-quiz-backend-{version}.zip', 'w', ZIP_DEFLATED) active for this block.
    deployment_files = [ROOT / 'deployment' / name for name in DEPLOYMENT_FILES]
    # Collect deployment_files from deployment_files.
    deployment_files = [path for path in deployment_files if path.is_file()]
    server_files = {
        'deployment/server/docker-compose.yml': 'docker-compose.yml',
        'deployment/server/.env.example': '.env.example',
        'deployment/server/DEPLOYMENT.md': 'DEPLOYMENT.md',
        'deployment/server/setup-server.sh': 'setup-server.sh',
        'LICENSE': 'LICENSE',
    }
    # Collect plugin_source from PLUGIN_SOURCE_FILES.
    plugin_source = [SOURCE / name for name in PLUGIN_SOURCE_FILES if (SOURCE / name).is_file()]
    # Update plugin source.
    plugin_source += [*sorted((SOURCE / 'src').rglob('*.ts')),
                      *sorted((SOURCE / 'tests').glob('*.ts')), *sorted((SOURCE / 'tests').glob('*.mjs')), *sorted((SOURCE / 'tests').glob('*.cjs'))]
    # Prepare shared_sources for this operation.
    shared_sources = [*deployment_files, *(ROOT / name for name in ('requirements-dev.txt', 'pyproject.toml', 'README.md', VIDEO, VIDEO_PREVIEW)),
                      *sorted((ROOT / 'scripts').glob('*.py')), *sorted((ROOT / 'scripts').glob('*.sh')),
                      *sorted((ROOT / 'tests').rglob('*.py')),
                      *plugin_source]  # Complete the inputs for shared_sources.
    # Prepare source_files for this operation.
    source_files = [*backend_files, *shared_sources, ROOT / '.gitignore',
                    ROOT / '.github' / 'pull_request_template.md',  # Complete the inputs for source_files.
                    *sorted((ROOT / '.github' / 'workflows').glob('*.yml'))]  # Complete the inputs for source_files.
    with ZipFile(output / 'source-code' / f'markdown-quiz-source-{version}.zip', 'w', ZIP_DEFLATED) as archive:
        for path in sorted(set(source_files)):
            archive.write(path, path.relative_to(ROOT).as_posix())
    local_files = [*backend_files, *deployment_files, *plugin_source,
                   ROOT / '.dockerignore', ROOT / 'README.md', ROOT / 'INSTALLATION.md', ROOT / VIDEO, ROOT / VIDEO_PREVIEW]
    with ZipFile(output / 'local-docker' / f'markdown-quiz-local-docker-{version}.zip', 'w', ZIP_DEFLATED) as archive:
        for path in sorted(set(local_files)):
            archive.write(path, path.relative_to(ROOT).as_posix())
        archive.writestr('INSTALL.md', (ROOT / 'deployment/local-docker/INSTALL.md').read_text(encoding='utf-8').replace(
            VIDEO_URL, 'demo-video.mp4'))
        archive.write(ROOT / VIDEO, 'demo-video.mp4')
    with ZipFile(output / 'server-deployment' / f'markdown-quiz-server-{version}.zip', 'w', ZIP_DEFLATED) as archive:
        for source, target in server_files.items():
            archive.write(ROOT / source, target)
        for path in build_files:
            archive.write(path, path.relative_to(ROOT).as_posix())
        archive.writestr('INSTALL.md', (ROOT / 'deployment/server/INSTALL.md').read_text(encoding='utf-8').replace(
            VIDEO_URL, 'demo-video.mp4'))
        archive.write(ROOT / VIDEO, 'demo-video.mp4')
    browser_files = {
        'deployment/server-with-obsidian/docker-compose.yml': 'docker-compose.yml',
        'deployment/server-with-obsidian/.env.example': '.env.example',
        'deployment/server-with-obsidian/configure-browser-vault.cjs': 'configure-browser-vault.cjs',
        'deployment/server-with-obsidian/INSTALL.md': 'INSTALL.md',
        'LICENSE': 'LICENSE',
    }
    with ZipFile(output / 'server-with-obsidian' / f'markdown-quiz-server-with-obsidian-{version}.zip', 'w', ZIP_DEFLATED) as archive:
        for source, target in browser_files.items():
            if target == 'INSTALL.md':
                archive.writestr(target, (ROOT / source).read_text(encoding='utf-8').replace(
                    VIDEO_URL, 'demo-video.mp4'))
            else:
                archive.write(ROOT / source, target)
        for path in build_files:
            archive.write(path, path.relative_to(ROOT).as_posix())
        for name in PLUGIN_INSTALL_FILES:
            archive.write(SOURCE / name, f'plugin/{name}')
        archive.write(ROOT / VIDEO, 'demo-video.mp4')
    # Show f'Installable plugin: {install}' in the terminal.
    print(f'Installable plugin: {install}')
    # Read each path from sorted(output.glob(f'*/*-{version}.zip')).
    for path in sorted(output.glob(f'*/*-{version}.zip')):
        # Show path in the terminal.
        print(path)


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Package.
    package()
