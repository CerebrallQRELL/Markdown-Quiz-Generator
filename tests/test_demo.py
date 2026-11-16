import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from deployment.seed_demo import seed
from scripts.package_demo import package_demo


class DemoTests(unittest.TestCase):
    def fixture(self, root):
        files = {
            'obsidian_plugin/main.js': '// plugin',
            'obsidian_plugin/manifest.json': json.dumps({'id': 'markdown-quiz-generator', 'version': '1.3.9'}),
            'obsidian_plugin/styles.css': '',
            'obsidian_plugin/package.json': '{}', 'obsidian_plugin/pnpm-lock.yaml': '',
            'obsidian_plugin/pnpm-workspace.yaml': '', 'obsidian_plugin/esbuild.config.mjs': '',
            'obsidian_plugin/tsconfig.json': '{}', 'obsidian_plugin/src/main.ts': '// source',
            'deployment/demo-notes/Python Basics.md': '#quiz\nLoop:: Repeats code.',
            'quiz_backend/__init__.py': '',
            'docker-compose.demo.yml': 'name: markdown-quiz-demo',
            'deployment/demo.env.example': 'OLLAMA_MODEL=qwen2.5-coder:7b',
            'deployment/start-demo.ps1': '', 'deployment/start-demo.cmd': '',
            'deployment/stop-demo.cmd': '', 'deployment/Dockerfile.demo': '',
            'deployment/seed_demo.py': '', 'deployment/run_demo_backend.py': '',
            'deployment/watch_demo_plugin.mjs': '',
            'docs/DEMO.md': '# Demo', '.dockerignore': '*', 'LICENSE': '',
            '.env': 'API_KEY=private-test-value',
            'personal-vault/Private.md': 'Do not include personal notes.',
            'obsidian_plugin/data.json': '{"api_key":"private-test-value"}',
        }
        for name, value in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value, encoding='utf-8')

    def test_bundle_excludes_personal_and_runtime_data(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            folder, _ = package_demo(root)
            (folder / '.env').write_text('PRIVATE')
            (folder / 'runtime-profile').mkdir()
            (folder / 'runtime-profile/token').write_text('PRIVATE')
            _, archive_path = package_demo(root)
            with ZipFile(archive_path) as archive:
                names = archive.namelist()
                self.assertIn('markdown-quiz-demo-1.3.9/Start-Demo.cmd', names)
                self.assertTrue(any(name.endswith('/Python Basics.md') for name in names))
                self.assertFalse(any('personal-vault' in name or 'runtime-profile' in name or name.endswith(('.env', 'data.json', '.exe')) for name in names))
                self.assertNotIn(b'private-test-value', b''.join(archive.read(name) for name in names))

    def test_seed_uses_only_test_data_and_preserves_demo_progress(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'seed'
            (source / 'plugin').mkdir(parents=True)
            (source / 'notes').mkdir()
            for name in ('main.js', 'manifest.json', 'styles.css'):
                (source / 'plugin' / name).write_text('test')
            (source / 'notes/Python Basics.md').write_text('# Test note')
            config = root / 'config'
            with patch('deployment.seed_demo.os.chown', create=True), \
                    patch.dict('os.environ', {'OLLAMA_MODEL': 'demo-model'}):
                seed(config, source)
                obsidian = config / 'vault/.obsidian'
                self.assertEqual(json.loads((obsidian / 'community-plugins.json').read_text()), ['markdown-quiz-generator'])
                self.assertEqual([p.name for p in (obsidian / 'plugins').iterdir()], ['markdown-quiz-generator'])
                settings = obsidian / 'plugins/markdown-quiz-generator/data.json'
                saved = json.loads(settings.read_text())
                self.assertEqual(saved['quizModels']['multiple-choice'], 'demo-model')
                saved['sessionIds'] = {'sidebar': 'saved-demo-session'}
                settings.write_text(json.dumps(saved))
                (config / 'vault/Python Basics.md').write_text('# Edited demo')
                seed(config, source)
            self.assertEqual(json.loads(settings.read_text())['sessionIds'], {'sidebar': 'saved-demo-session'})
            self.assertEqual((config / 'vault/Python Basics.md').read_text(), '# Edited demo')
            self.assertFalse((config / 'Local Storage').exists())
            self.assertNotIn('api_key', saved)
            self.assertNotIn('apiToken', saved)

    def test_seed_refuses_unrelated_plugin_volume(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'vault/.obsidian/plugins/another-plugin').mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, 'fresh volume'):
                seed(root, root / 'unused')
