"""Create installable GitHub downloads, excluding user data and credentials."""
# Load json.
import json
# Use Path from pathlib.
from pathlib import Path
# Load shutil.
import shutil
# Use ZipFile, ZIP_DEFLATED from zipfile.
from zipfile import ZipFile, ZIP_DEFLATED

# Take this branch when __package__.
if __package__:
    # Use DEMO_NOTES, package_demo from package_demo.
    from .package_demo import DEMO_NOTES, package_demo
else:  # Use the alternative path when the preceding condition does not apply.
    # Use DEMO_NOTES, package_demo from package_demo.
    from package_demo import DEMO_NOTES, package_demo

# Set ROOT from Path(__file__).resolve().parents[1].
ROOT = Path(__file__).resolve().parents[1]
# Set SOURCE from ROOT / 'obsidian_plugin'.
SOURCE = ROOT / 'obsidian_plugin'
# Prepare SETUP_GUIDES for this operation.
SETUP_GUIDES = ('docs/ARCHITECTURE.md', 'docs/DEMO.md', 'docs/OBSIDIAN_SETUP.md')
# Prepare DEVELOPER_GUIDES for this operation.
DEVELOPER_GUIDES = ('docs/DOCKER_REFACTOR.md', 'docs/REPOSITORY_AUDIT.md', 'docs/REFACTORING_PROGRESS.md', 'docs/SOURCE_INDEX.md')
# Prepare DEPLOYMENT_FILES for this operation.
DEPLOYMENT_FILES = (
    'DEPLOYMENT.md',  # Complete the inputs for DEPLOYMENT_FILES.
    'Dockerfile',  # Complete the inputs for DEPLOYMENT_FILES.
    'Dockerfile.demo',  # Complete the inputs for DEPLOYMENT_FILES.
    'Dockerfile.tests',  # Complete the inputs for DEPLOYMENT_FILES.
    'bootstrap_server.py',  # Complete the inputs for DEPLOYMENT_FILES.
    'compose.runner.yaml', 'compose.ollama.yaml', 'compose.ollama-hardware.yaml',  # Complete the inputs for DEPLOYMENT_FILES.
    'Dockerfile.dockerignore',
    'demo.env.example',  # Complete the inputs for DEPLOYMENT_FILES.
    'install-local.ps1',  # Complete the inputs for DEPLOYMENT_FILES.
    'run_demo_backend.py',  # Complete the inputs for DEPLOYMENT_FILES.
    'seed_demo.py',  # Complete the inputs for DEPLOYMENT_FILES.
    'setup-server.sh', 'quiz-compose.cmd', 'quiz-compose.sh',  # Complete the inputs for DEPLOYMENT_FILES.
    'start-demo.cmd',  # Complete the inputs for DEPLOYMENT_FILES.
    'start-demo.ps1',  # Complete the inputs for DEPLOYMENT_FILES.
    'stop-demo.cmd',  # Complete the inputs for DEPLOYMENT_FILES.
    'watch_demo_plugin.mjs',  # Complete the inputs for DEPLOYMENT_FILES.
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
    required = [*(ROOT / name for name in SETUP_GUIDES), *(SOURCE / name for name in PLUGIN_INSTALL_FILES)]
    # Collect missing from required.
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    # Take this branch when missing.
    if missing:
        # Report File Not Found Error.
        raise FileNotFoundError(f'Release inputs missing: {", ".join(missing)}')
    # Set install from ROOT / 'plugin' / plugin_id.
    install = ROOT / 'plugin' / plugin_id
    # Call install.mkdir().
    install.mkdir(parents=True, exist_ok=True)
    # Read each name from PLUGIN_INSTALL_FILES.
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
    # Sort the items for python_files.
    python_files = sorted((ROOT / 'quiz_backend').rglob('*.py'))
    # Prepare bundled for this operation.
    output = ROOT / 'dist'
    # Call output.mkdir().
    output.mkdir(exist_ok=True)
    # Collect plugin_entries from PLUGIN_INSTALL_FILES.
    plugin_entries = [(install / name, f'{plugin_id}/{name}') for name in PLUGIN_INSTALL_FILES]
    # Collect installer_entries from ('install-local.ps1', 'DEPLOYMENT.md').
    with ZipFile(output / f'{plugin_id}-{version}.zip', 'w', ZIP_DEFLATED) as archive:
        for path, target in plugin_entries:
            archive.write(path, target)
    backend_files = [*python_files, *(ROOT / name for name in SETUP_GUIDES),
                     ROOT / 'requirements.txt',  # Complete the inputs for backend_files.
                     ROOT / '.dockerignore', ROOT / 'main.py', ROOT / 'deployment/DEPLOYMENT.md', ROOT / 'LICENSE',  # Complete the inputs for backend_files.
                     ROOT / 'vault' / 'example.md']  # Complete the inputs for backend_files.
    # Keep ZipFile(output / f'markdown-quiz-backend-{version}.zip', 'w', ZIP_DEFLATED) active for this block.
    deployment_files = [ROOT / 'deployment' / name for name in DEPLOYMENT_FILES]
    # Call deployment_files.extend with (ROOT / name for name in DEMO_NOTES).
    deployment_files.extend(ROOT / name for name in DEMO_NOTES)
    # Collect deployment_files from deployment_files.
    deployment_files = [path for path in deployment_files if path.is_file()]
    # Collect docker_files from the supplied literal.
    server_files = [ROOT / name for name in ('docker-compose.yml', 'docker-compose.truenas-gui.yml', '.env.example',
                                            'deployment/DEPLOYMENT.md', 'deployment/setup-server.sh', 'LICENSE')]
    docker_files = [ROOT / name for name in ('docker-compose.yml', 'docker-compose.dev.yml', '.env.example',
                                            'requirements-dev.txt', 'pyproject.toml')]
    # Read each name from the supplied literal.
    for name in ('docker-compose.demo.yml', 'docker-compose.demo.dev.yml', 'docker-compose.truenas.yml',
                 'docker-compose.truenas-gui.yml', 'Start-Demo.cmd', 'Stop-Demo.cmd'):
        # Take this branch when (ROOT / name).exists().
        if (ROOT / name).exists():
            # Append ROOT / name to docker_files.
            docker_files.append(ROOT / name)
    # Collect plugin_source from PLUGIN_SOURCE_FILES.
    plugin_source = [SOURCE / name for name in PLUGIN_SOURCE_FILES if (SOURCE / name).is_file()]
    # Update plugin source.
    plugin_source += [*sorted((SOURCE / 'src').rglob('*.ts')),
                      *sorted((SOURCE / 'tests').glob('*.ts')), *sorted((SOURCE / 'tests').glob('*.mjs')), *sorted((SOURCE / 'tests').glob('*.cjs'))]
    # Prepare shared_sources for this operation.
    shared_sources = [*deployment_files, *docker_files, ROOT / 'README.md',
                      *sorted((ROOT / 'scripts').glob('*.py')), *sorted((ROOT / 'tests').rglob('*.py')),  # Complete the inputs for shared_sources.
                      *plugin_source]  # Complete the inputs for shared_sources.
    # Prepare source_files for this operation.
    source_files = [*backend_files, *shared_sources, ROOT / '.gitignore',
                    *(ROOT / name for name in DEVELOPER_GUIDES if (ROOT / name).is_file()),  # Complete the inputs for source_files.
                    ROOT / '.github' / 'pull_request_template.md',  # Complete the inputs for source_files.
                    *sorted((ROOT / '.github' / 'workflows').glob('*.yml'))]  # Complete the inputs for source_files.
    for bundle, paths in (('source', source_files), ('server', server_files)):
        # Keep ZipFile(output / f'markdown-quiz-{bundle}-{version}.zip', 'w', ZIP_DEFLATED) active for this block.
        with ZipFile(output / f'markdown-quiz-{bundle}-{version}.zip', 'w', ZIP_DEFLATED) as archive:
            # Read each path from sorted(set(paths)).
            for path in sorted(set(paths)):
                # Write path to archive.
                archive.write(path, path.relative_to(ROOT).as_posix())
    # Show f'Installable plugin: {install}' in the terminal.
    print(f'Installable plugin: {install}')
    # Take this branch when (ROOT / 'docker-compose.demo.yml').exists().
    if (ROOT / 'docker-compose.demo.yml').exists():
        # Call package_demo with ROOT.
        package_demo(ROOT)
    # Read each path from sorted(output.glob(f'*-{version}.zip')).
    for path in sorted(output.glob(f'*-{version}.zip')):
        # Show path in the terminal.
        print(path)


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Package.
    package()
