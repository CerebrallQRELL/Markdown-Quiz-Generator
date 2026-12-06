// Import dependencies from esbuild.
import esbuild from 'esbuild';
import {globSync, readFileSync} from 'node:fs';
import {resolve, sep} from 'node:path';
import {gzipSync} from 'node:zlib';

// Embed the backend build context so a manually copied plugin can run the installer.
const root = resolve('..');
const inputs = [
  'deployment/local-docker/install-local.ps1', 'deployment/local-docker/install-local.sh',
  'deployment/local-docker/compose.local.yaml', 'deployment/server/docker-compose.yml',
  'deployment/server/compose.ollama-hardware.yaml', 'deployment/images/Dockerfile',
  'deployment/images/Dockerfile.dockerignore', 'deployment/images/bootstrap_server.py',
  'vault/example.md', ...globSync('quiz_backend/**/*.py', {cwd: root}).sort()
];
const installer = Object.fromEntries(inputs.map(path =>
  [path.split(sep).join('/'), readFileSync(resolve(root, path), 'utf8').replace(/\r\n/g, '\n')]));
// Initialize options from the configured fields.
const options = {
  define: {__LOCAL_INSTALLER__: JSON.stringify(gzipSync(JSON.stringify(installer)).toString('base64'))},
  // Supply entry points for the enclosing object.
  entryPoints: ['src/main.ts'], bundle: true, external: ['node:*', 'obsidian', '@codemirror/state', '@codemirror/view'],
  // Supply format for the enclosing object.
  format: 'cjs', target: 'es2022', platform: 'browser', outfile: 'main.js',
  // Supply banner for the enclosing object.
  banner: {js: '/* Markdown Quiz Generator — generated from TypeScript source. */'},
  // Supply log level for the enclosing object.
  logLevel: 'info'
};
// Take this branch when process.argv.includes('--watch').
if (process.argv.includes('--watch')) {
  // Initialize context from await esbuild.context(options).
  const context = await esbuild.context(options);
  // Wait for context.watch.
  await context.watch();
} else await esbuild.build(options);
