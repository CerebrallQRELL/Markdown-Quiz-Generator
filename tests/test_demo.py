"""Check the files included in the demo and how seeding treats existing study progress."""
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

# Use seed from deployment.seed_demo.
from deployment.seed_demo import seed
# Use package_demo from scripts.package_demo.
from scripts.package_demo import package_demo


# Define Demo Tests.
class DemoTests(unittest.TestCase):
    # Fixture.
    def fixture(self, root):
        # Prepare files for this operation.
        files = {
            'obsidian_plugin/supervisor.cjs': '',
            'obsidian_plugin/main.js': '// plugin',  # Supply obsidian_plugin/main.js.
            'obsidian_plugin/manifest.json': json.dumps({'id': 'markdown-quiz-generator', 'version': '1.3.9'}),  # Supply obsidian_plugin/manifest.json, id, version.
            'obsidian_plugin/styles.css': '',  # Supply obsidian_plugin/styles.css.
            'obsidian_plugin/package.json': '{}', 'obsidian_plugin/pnpm-lock.yaml': '',  # Supply obsidian_plugin/package.json, obsidian_plugin/pnpm-lock.yaml.
            'obsidian_plugin/pnpm-workspace.yaml': '', 'obsidian_plugin/esbuild.config.mjs': '',  # Supply obsidian_plugin/pnpm-workspace.yaml, obsidian_plugin/esbuild.config.mjs.
            'obsidian_plugin/tsconfig.json': '{}', 'obsidian_plugin/src/main.ts': '// source',  # Supply obsidian_plugin/tsconfig.json, obsidian_plugin/src/main.ts.
            'deployment/demo-notes/Python Basics.md': '#quiz\nLoop:: Repeats code.',  # Supply deployment/demo-notes/Python Basics.md.
            'deployment/demo-notes/Biology.md': '#quiz\nCell:: A unit of life.',  # Supply deployment/demo-notes/Biology.md.
            'deployment/demo-notes/Chemistry.md': '# Chemistry',
            'deployment/demo-notes/Membranes.md': '# Membranes',
            'deployment/demo-notes/Python Input.md': '# Python Input',
            'deployment/demo-notes/Personal.md': 'private-test-value',  # Supply deployment/demo-notes/Personal.md.
            'quiz_backend/__init__.py': '',  # Supply quiz_backend/__init__.py.
            'docker-compose.demo.yml': 'name: markdown-quiz-demo',  # Supply docker-compose.demo.yml.
            'deployment/demo.env.example': 'OLLAMA_MODEL=qwen2.5-coder:7b',  # Supply deployment/demo.env.example.
            'deployment/start-demo.ps1': '', 'deployment/start-demo.cmd': '',  # Supply deployment/start-demo.ps1, deployment/start-demo.cmd.
            'deployment/compose.runner.yaml': 'services: {}',  # Supply deployment/compose.runner.yaml.
            'deployment/quiz-compose.cmd': '', 'deployment/quiz-compose.sh': '',
            'deployment/compose.ollama-hardware.yaml': 'services: {}',
            'deployment/compose.ollama.yaml': 'services: {}',  # Supply deployment/compose.ollama.yaml.
            'deployment/Dockerfile': '',  # Supply deployment/Dockerfile.
            'deployment/stop-demo.cmd': '', 'deployment/Dockerfile.demo': '',  # Supply deployment/stop-demo.cmd, deployment/Dockerfile.demo.
            'deployment/bootstrap_server.py': '', 'deployment/seed_demo.py': '', 'deployment/run_demo_backend.py': '',  # Supply deployment/seed_demo.py, deployment/run_demo_backend.py.
            'deployment/watch_demo_plugin.mjs': '',  # Supply deployment/watch_demo_plugin.mjs.
            'vault/example.md': '', 'docs/DEMO.md': '# Demo', '.dockerignore': '*', 'LICENSE': '',  # Supply docs/DEMO.md, .dockerignore, LICENSE.
            '.env': 'API_KEY=private-test-value',  # Supply .env.
            'personal-vault/Private.md': 'Do not include personal notes.',  # Supply personal-vault/Private.md.
            'obsidian_plugin/data.json': '{"api_key":"private-test-value"}',  # Supply obsidian_plugin/data.json.
        }
        # Read each (name, value) from files.items().
        for name, value in files.items():
            # Set path from root / name.
            path = root / name
            # Call path.parent.mkdir().
            path.parent.mkdir(parents=True, exist_ok=True)
            # Write value to path.
            path.write_text(value, encoding='utf-8')

    # Verify that bundle excludes personal and runtime data.
    def test_bundle_excludes_personal_and_runtime_data(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Call fixture with root.
            self.fixture(root)
            # Use package_demo(root) to obtain (folder, _).
            folder, _ = package_demo(root)
            # Write 'PRIVATE' to the combined value.
            (folder / '.env').write_text('PRIVATE')
            # Call (folder / 'runtime-profile').mkdir().
            (folder / 'runtime-profile').mkdir()
            # Write 'PRIVATE' to the combined value.
            (folder / 'runtime-profile/token').write_text('PRIVATE')
            # Use package_demo(root) to obtain (_, archive_path).
            _, archive_path = package_demo(root)
            # Keep ZipFile(archive_path) active for this block.
            with ZipFile(archive_path) as archive:
                # Use archive.namelist() to obtain names.
                names = archive.namelist()
                # Call assertIn with 'markdown-quiz-demo-1.3.9/Start-Demo.cmd'.
                self.assertIn('markdown-quiz-demo-1.3.9/Start-Demo.cmd', names)
                # Call assertIn with 'markdown-quiz-demo-1.3.9/deployment/compose.runner.yaml'.
                self.assertIn('markdown-quiz-demo-1.3.9/deployment/compose.runner.yaml', names)
                # Call assertIn with 'markdown-quiz-demo-1.3.9/deployment/Dockerfile'.
                self.assertIn('markdown-quiz-demo-1.3.9/deployment/Dockerfile', names)
                # Call assertIn with 'markdown-quiz-demo-1.3.9/deployment/compose.ollama.yaml'.
                self.assertIn('markdown-quiz-demo-1.3.9/deployment/compose.ollama.yaml', names)
                # Call assertTrue with any((name.endswith('/Python Basics.md') for name in names)).
                for note in ('Python Basics.md', 'Chemistry.md', 'Membranes.md', 'Python Input.md'):
                    self.assertIn('markdown-quiz-demo-1.3.9/deployment/demo-notes/' + note, names)
                # Call assertFalse with any((name.endswith('/Personal.md') for name in names)).
                self.assertFalse(any(name.endswith('/Personal.md') for name in names))
                # Call assertFalse with any(…).
                self.assertFalse(any('personal-vault' in name or 'runtime-profile' in name or name.endswith(('.env', 'data.json', '.exe')) for name in names))
                # Check Not In for b'private-test-value'.
                self.assertNotIn(b'private-test-value', b''.join(archive.read(name) for name in names))

    # Verify that seed uses only test data and preserves demo progress.
    def test_seed_uses_only_test_data_and_preserves_demo_progress(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Set source from root / 'seed'.
            source = root / 'seed'
            # Call (source / 'plugin').mkdir().
            (source / 'plugin').mkdir(parents=True)
            # Call (source / 'notes').mkdir().
            (source / 'notes').mkdir()
            # Read each name from ('main.js', 'manifest.json', 'styles.css').
            for name in ('main.js', 'manifest.json', 'styles.css'):
                # Write 'test' to the combined value.
                (source / 'plugin' / name).write_text('test')
            # Write '# Test note' to the combined value.
            (source / 'notes/Python Basics.md').write_text('# Test note')
            # Set config from root / 'config'.
            config = root / 'config'
            # Keep patch('deployment.seed_demo.os.chown', create=True), patch.dict('os.environ', {'OLLAMA_MODEL': 'demo-model'}) active for this block.
            with patch('deployment.seed_demo.os.chown', create=True), \
                    patch.dict('os.environ', {'OLLAMA_MODEL': 'demo-model'}):  # Supply OLLAMA_MODEL.
                # Call seed with config.
                seed(config, source)
                # Set obsidian from config / 'vault/.obsidian'.
                obsidian = config / 'vault/.obsidian'
                # Verify json.loads((obsidian / 'community-plugins.json').read_text()) matches ['markdown-quiz-generator'].
                self.assertEqual(json.loads((obsidian / 'community-plugins.json').read_text()), ['markdown-quiz-generator'])
                # Verify [p.name for p in (obsidian / 'plugins').iterdir()] matches ['markdown-quiz-generator'].
                self.assertEqual([p.name for p in (obsidian / 'plugins').iterdir()], ['markdown-quiz-generator'])
                # Set settings from obsidian / 'plugins/markdown-quiz-generator/data.json'.
                settings = obsidian / 'plugins/markdown-quiz-generator/data.json'
                # Decode the JSON into saved.
                saved = json.loads(settings.read_text())
                # Verify saved['quizModels']['multiple-choice'] matches 'demo-model'.
                self.assertEqual(saved['quizModels']['multiple-choice'], 'demo-model')
                # Prepare saved['sessionIds'] for this operation.
                saved['sessionIds'] = {'sidebar': 'saved-demo-session'}
                # Call settings.write_text with json.dumps(saved).
                settings.write_text(json.dumps(saved))
                # Write '# Edited demo' to the combined value.
                (config / 'vault/Python Basics.md').write_text('# Edited demo')
                # Call seed with config.
                seed(config, source)
            # Verify json.loads(settings.read_text())['sessionIds'] matches {'sidebar': 'saved-demo-session'}.
            self.assertEqual(json.loads(settings.read_text())['sessionIds'], {'sidebar': 'saved-demo-session'})
            # Verify (config / 'vault/Python Basics.md').read_text() matches '# Edited demo'.
            self.assertEqual((config / 'vault/Python Basics.md').read_text(), '# Edited demo')
            # Call assertFalse with (config / 'Local Storage').exists().
            self.assertFalse((config / 'Local Storage').exists())
            # Check Not In for 'api_key'.
            self.assertNotIn('api_key', saved)
            # Check Not In for 'apiToken'.
            self.assertNotIn('apiToken', saved)

    # Verify that seed refuses unrelated plugin volume.
    def test_seed_refuses_unrelated_plugin_volume(self):
        # Keep TemporaryDirectory() active for this block.
        with TemporaryDirectory() as directory:
            # Resolve the path for root.
            root = Path(directory)
            # Call (root / 'vault/.obsidian/plugins/another-plugin').mkdir().
            (root / 'vault/.obsidian/plugins/another-plugin').mkdir(parents=True)
            # Keep self.assertRaisesRegex(ValueError, 'fresh volume') active for this block.
            with self.assertRaisesRegex(ValueError, 'fresh volume'):
                # Call seed with root.
                seed(root, root / 'unused')
