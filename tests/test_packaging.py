"""Release archives must follow the source folders without deleting study data."""
# Load io.
import io
# Load json.
import json
# Use Path from pathlib.
from pathlib import Path
# Use TemporaryDirectory from tempfile.
from tempfile import TemporaryDirectory
# Load unittest.
import unittest
# Use patch from unittest.mock.
from unittest.mock import patch
# Use ZipFile from zipfile.
from zipfile import ZipFile

# Use package_release from scripts.
from scripts import package_release


# Define Packaging Tests.
class PackagingTests(unittest.TestCase):
    # Verify that setup guides are present in the checkout.
    def test_setup_guides_are_present_in_the_checkout(self):
        # Set project from Path(__file__).resolve().parents[1].
        project = Path(__file__).resolve().parents[1]
        for name in ("INSTALLATION.md", "deployment/plugin/INSTALL.md"):
            # Keep self.subTest(guide=name) active for this block.
            with self.subTest(guide=name):
                # Use (project / 'docs' / name).read_text(encoding='utf-8') to obtain guide.
                guide = (project / name).read_text(encoding="utf-8")
                # Call assertTrue with guide.startswith('# ').
                self.assertTrue(guide.startswith("# "))

    # Verify that missing setup guide fails before writing artifacts.
    def test_missing_setup_guide_fails_before_writing_artifacts(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Set frontend from root / 'obsidian_plugin'.
            frontend = root / 'obsidian_plugin'
            # Call frontend.mkdir().
            frontend.mkdir()
            # Write the text to the combined value.
            (frontend / 'manifest.json').write_text(
                '{"id":"markdown-quiz-generator","version":"1.3.9"}', encoding='utf-8'  # Supply encoding.
            )
            # Keep patch.object(package_release, 'ROOT', root), patch.object(package_release, 'SOURCE', frontend) active for this block.
            with patch.object(package_release, 'ROOT', root), patch.object(package_release, 'SOURCE', frontend):
                # Keep assertRaisesRegex(…) active for this block.
                with self.assertRaisesRegex(FileNotFoundError, r'Release inputs missing:.*INSTALLATION\.md'):
                    # Package on package release.
                    package_release.package()
            # Call assertFalse with (root / 'dist').exists().
            self.assertFalse((root / 'dist').exists())
            # Call assertFalse with (root / 'plugin').exists().
            self.assertFalse((root / 'plugin').exists())

    # Verify that nested sources replace old copies and preserve data.
    def test_nested_sources_replace_old_copies_and_preserve_data(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Set frontend from root / 'obsidian_plugin'.
            frontend = root / 'obsidian_plugin'
            # Prepare files for this operation.
            files = {
                'backend.py': '# launcher', 'scripts/run_backend.py': '# launcher',  # Supply backend.py, scripts/run_backend.py.
                'main.py': '# launcher', 'scripts/run_multiple_choice.py': '# launcher',  # Supply main.py, scripts/run_multiple_choice.py.
                'scripts/run_code_quiz.py': '# launcher', 'scripts/reset_json.py': '# launcher',  # Supply scripts/run_code_quiz.py, scripts/reset_json.py.
                'requirements.txt': '', 'Dockerfile': '', '.dockerignore': '',  # Supply requirements.txt, Dockerfile, .dockerignore.
                'deployment/server/docker-compose.yml': '', 'deployment/server/.env.example': 'QUIZ_API_TOKEN=',
                'deployment/local-docker/compose.local.yaml': '', 'deployment/local-docker/docker-compose.yml': '',
                'deployment/local-docker/INSTALL.md': '# Local Docker',
                'deployment/server/INSTALL.md': '# Server Docker', 'deployment/server/setup-server.sh': '',
                'deployment/server-with-obsidian/docker-compose.yml': '',
                'deployment/server-with-obsidian/.env.example': '',
                'deployment/server-with-obsidian/configure-browser-vault.cjs': '',
                'deployment/server-with-obsidian/INSTALL.md': '# Server with Obsidian',
                'requirements-dev.txt': '', 'pyproject.toml': '',  # Supply requirements-dev.txt, pyproject.toml.
                '.github/pull_request_template.md': '',  # Supply .github/pull_request_template.md.
                'deployment/server/.env': 'QUIZ_API_TOKEN=private-test-value',  # Supply deployment/server/.env.
                'deployment/server/.env.backup': 'QUIZ_API_TOKEN=private-test-value',  # Supply deployment/server/.env.backup.
                'deployment/certs/ca.key': 'private-test-key',  # Supply deployment/certs/ca.key.
                'deployment/local-token.txt': 'private-test-value',  # Supply deployment/local-token.txt.
                'LICENSE': '', 'README.md': '', '.gitignore': '', 'INSTALLATION.md': '# Install',
                'deployment/plugin/INSTALL.md': '# Plugin', 'media/demo-video.mp4': 'video',
                'media/demo-preview.png': 'preview',
                'docs/personal-notes.md': 'private-test-value',
                'vault/example.md': '#quiz',  # Supply vault/example.md.
                'deployment/local-docker/install-local.ps1': '', 'deployment/server/DEPLOYMENT.md': '',  # Supply deployment/local-docker/install-local.ps1, deployment/server/DEPLOYMENT.md.
                'deployment/local-docker/install-local.cmd': '',
                'deployment/local-docker/install-local.sh': '',
                'deployment/local-docker/configure-vault.cjs': '',
                'deployment/images/Dockerfile.plugin': '',
                'deployment/images/Dockerfile.plugin.dockerignore': '',
                'deployment/images/Dockerfile': '', 'deployment/images/Dockerfile.dockerignore': '',
                'deployment/images/bootstrap_server.py': '',
                'quiz_backend/__init__.py': '', 'quiz_backend/api.py': '# API',  # Supply quiz_backend/__init__.py, quiz_backend/api.py.
                'quiz_backend/notes/__init__.py': '',  # Supply quiz_backend/notes/__init__.py.
                'quiz_backend/notes/parser.py': '# nested parser',  # Supply quiz_backend/notes/parser.py.
                'quiz_backend/quiz/__init__.py': '',  # Supply quiz_backend/quiz/__init__.py.
                'quiz_backend/quiz/engine.py': '# nested engine',  # Supply quiz_backend/quiz/engine.py.
                'quiz_backend/services/__init__.py': '',  # Supply quiz_backend/services/__init__.py.
                'quiz_backend/services/sandbox.py': '# nested sandbox',  # Supply quiz_backend/services/sandbox.py.
                'obsidian_plugin/supervisor.cjs': '', 'obsidian_plugin/main.js': '// generated',  # Supply obsidian_plugin/main.js.
                'obsidian_plugin/styles.css': '',  # Supply obsidian_plugin/styles.css.
                'obsidian_plugin/data.json': '{"api_key":"private-test-value"}',  # Supply obsidian_plugin/data.json.
                'obsidian_plugin/.gitignore': '',  # Supply obsidian_plugin/.gitignore.
                'obsidian_plugin/src/views/QuizView.ts': '// nested frontend',  # Supply obsidian_plugin/src/views/QuizView.ts.
                'obsidian_plugin/manifest.json': json.dumps({  # Supply obsidian_plugin/manifest.json.
                    'id': 'markdown-quiz-generator', 'version': '1.3.9'}),  # Supply id, version.
            }
            # Read each (relative, content) from files.items().
            for relative, content in files.items():
                # Set path from root / relative.
                path = root / relative
                # Call path.parent.mkdir().
                path.parent.mkdir(parents=True, exist_ok=True)
                # Write content to path.
                path.write_text(content, encoding='utf-8')

            # Set installed from root / 'dist/plugin/markdown-quiz-generator/backend'.
            installed = root / 'dist/plugin/markdown-quiz-generator/backend'
            # Set obsolete from installed / 'quiz_backend/engine.py'.
            obsolete = installed / 'quiz_backend/engine.py'
            # Call obsolete.parent.mkdir().
            obsolete.parent.mkdir(parents=True)
            # Write '# previous flat layout' to obsolete.
            obsolete.write_text('# previous flat layout')
            # Set saved from installed / 'data/vaults/example/sessions.json'.
            saved = installed / 'data/vaults/example/sessions.json'
            # Call saved.parent.mkdir().
            saved.parent.mkdir(parents=True)
            # Write b'{"study_progress":"preserve"}' to saved.
            saved.write_bytes(b'{"study_progress":"preserve"}')

            # Keep patch.object(package_release, 'ROOT', root), patch.object(package_release, 'SOURCE', frontend), patch('sys.stdout', new_callable=io.StringIO) active for this block.
            with patch.object(package_release, 'ROOT', root), patch.object(package_release, 'SOURCE', frontend), patch('sys.stdout', new_callable=io.StringIO):
                # Package on package release.
                package_release.package()

            # Call assertFalse with obsolete.exists().
            self.assertFalse(obsolete.exists())
            # Verify saved.read_bytes() matches b'{"study_progress":"preserve"}'.
            self.assertEqual(saved.read_bytes(), b'{"study_progress":"preserve"}')
            # Verify (installed / 'quiz_backend/quiz/engine.py').read_text() matches '# nested engine'.
            self.assertFalse((installed / 'quiz_backend/quiz/engine.py').exists())
            self.assertTrue((root / 'dist/plugin/markdown-quiz-generator-1.3.9.zip').is_file())
            self.assertTrue((root / 'dist/local-docker/markdown-quiz-local-docker-1.3.9.zip').is_file())
            self.assertTrue((root / 'dist/server-with-obsidian/markdown-quiz-server-with-obsidian-1.3.9.zip').is_file())
            # Read each path from (root / 'dist').glob('*/*.zip').
            for path in (root / 'dist').glob('*/*.zip'):
                # Keep self.subTest(archive=path.name), ZipFile(path) active for this block.
                with self.subTest(archive=path.name), ZipFile(path) as archive:
                    # Call assertIsNone with archive.testzip().
                    self.assertIsNone(archive.testzip())
                    # Call assertTrue with any(…).
                    self.assertEqual('quiz_backend/quiz/engine.py' in archive.namelist(),
                                     '-source-' in path.name or '-local-docker-' in path.name or
                                     '-server-' in path.name)
                    # Call assertFalse with any(('/data/' in name for name in archive.namelist())).
                    self.assertFalse(any('/data/' in name for name in archive.namelist()))
                    # Call assertFalse with any(…).
                    self.assertFalse(any(name.endswith(('.key', '/.env', '/.env.backup')) for name in archive.namelist()))
                    # Call assertFalse with any(…).
                    self.assertFalse(any(name.endswith(('/local-token.txt', '/personal-notes.md', '/data.json')) for name in archive.namelist()))
            # Keep ZipFile(root / 'dist/source-code/markdown-quiz-source-1.3.9.zip') active for this block.
            with ZipFile(root / 'dist/source-code/markdown-quiz-source-1.3.9.zip') as archive:
                # Call assertIn with 'obsidian_plugin/src/views/QuizView.ts'.
                self.assertIn('obsidian_plugin/src/views/QuizView.ts', archive.namelist())
                self.assertIn('deployment/plugin/INSTALL.md', archive.namelist())
                self.assertFalse(any(name.startswith('docs/') for name in archive.namelist()))
                self.assertIn('deployment/server/docker-compose.yml', archive.namelist())
                self.assertIn('deployment/local-docker/compose.local.yaml', archive.namelist())
                self.assertIn('deployment/server/.env.example', archive.namelist())
                self.assertIn('deployment/local-docker/install-local.cmd', archive.namelist())
                self.assertIn('deployment/local-docker/install-local.ps1', archive.namelist())
                self.assertIn('deployment/local-docker/install-local.sh', archive.namelist())
                self.assertIn('deployment/local-docker/configure-vault.cjs', archive.namelist())
                self.assertIn('deployment/images/Dockerfile.plugin', archive.namelist())
                self.assertIn('deployment/images/Dockerfile.plugin.dockerignore', archive.namelist())
                self.assertNotIn('docker-compose.yml', archive.namelist())
            with ZipFile(root / 'dist/server-deployment/markdown-quiz-server-1.3.9.zip') as archive:
                # Call assertIn with '.env.example'.
                self.assertIn('.env.example', archive.namelist())
                # Call assertIn with 'docker-compose.yml'.
                self.assertIn('docker-compose.yml', archive.namelist())
                self.assertTrue({
                    'docker-compose.yml', '.env.example', 'DEPLOYMENT.md', 'setup-server.sh', 'LICENSE',
                    'INSTALL.md', 'demo-video.mp4',
                }.issubset(set(archive.namelist())))
                self.assertIn('deployment/images/Dockerfile', archive.namelist())
                self.assertIn('quiz_backend/quiz/engine.py', archive.namelist())
            with ZipFile(root / 'dist/plugin/markdown-quiz-generator-1.3.9.zip') as archive:
                self.assertIn('markdown-quiz-generator/INSTALL.md', archive.namelist())
                self.assertIn('markdown-quiz-generator/demo-video.mp4', archive.namelist())
            with ZipFile(root / 'dist/local-docker/markdown-quiz-local-docker-1.3.9.zip') as archive:
                self.assertIn('INSTALL.md', archive.namelist())
                self.assertIn('deployment/local-docker/docker-compose.yml', archive.namelist())
                self.assertIn('demo-video.mp4', archive.namelist())
            with ZipFile(root / 'dist/server-with-obsidian/markdown-quiz-server-with-obsidian-1.3.9.zip') as archive:
                self.assertIn('INSTALL.md', archive.namelist())
                self.assertIn('docker-compose.yml', archive.namelist())
                self.assertIn('plugin/main.js', archive.namelist())
                self.assertIn('demo-video.mp4', archive.namelist())
                self.assertIn('deployment/images/Dockerfile', archive.namelist())


# Run the entry point when this file is launched directly.
if __name__ == '__main__':
    # Main on unittest.
    unittest.main()
