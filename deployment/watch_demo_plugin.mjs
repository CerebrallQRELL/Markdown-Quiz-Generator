// Build the checkout's plugin inside Docker without writing to the checkout.
import { createRequire } from 'node:module';
import { mkdir, readFile, writeFile, rename, unlink, chmod, chown } from 'node:fs/promises';
import { randomUUID } from 'node:crypto';
import path from 'node:path';

const source = path.resolve(process.env.DEMO_PLUGIN_SOURCE || '/source/obsidian_plugin');
const target = path.resolve(process.env.DEMO_PLUGIN_TARGET || '/config/vault/.obsidian/plugins/markdown-quiz-generator');
const dependencies = path.resolve(process.env.DEMO_PLUGIN_DEPENDENCIES || '/plugin');
const readyFile = process.env.DEMO_PLUGIN_READY_FILE || '/tmp/plugin-dev-ready';
const require = createRequire(path.join(dependencies, 'package.json'));
const esbuild = require('esbuild');

async function existing(file) {
  try { return await readFile(file); }
  catch (error) { if (error.code === 'ENOENT') return null; throw error; }
}

async function publish(name, bytes) {
  const destination = path.join(target, name);
  if ((await existing(destination))?.equals(bytes)) return false;
  const temporary = path.join(target, `.${name}.${randomUUID()}.tmp`);
  try {
    await writeFile(temporary, bytes);
    await chmod(temporary, 0o644);
    // The LinuxServer desktop user must retain ownership of its plugin files.
    if (process.getuid?.() === 0) await chown(temporary, 1000, 1000);
    await rename(temporary, destination);
  } finally {
    await unlink(temporary).catch(error => { if (error.code !== 'ENOENT') throw error; });
  }
  console.log(`Updated Docker Obsidian plugin: ${name}`);
  return true;
}

async function syncAssets() {
  const manifest = await readFile(path.join(source, 'manifest.json'));
  if (JSON.parse(manifest.toString('utf8')).id !== 'markdown-quiz-generator') {
    throw new Error('The development source must be Markdown Quiz Generator.');
  }
  await publish('manifest.json', manifest);
  await publish('styles.css', await readFile(path.join(source, 'styles.css')));
}

await mkdir(target, { recursive: true });
await unlink(readyFile).catch(error => { if (error.code !== 'ENOENT') throw error; });
await syncAssets();

// Keep these build options aligned with obsidian_plugin/esbuild.config.mjs.
// Resolve packages from the Linux image, never a Windows checkout's node_modules.
const context = await esbuild.context({
  absWorkingDir: source,
  entryPoints: ['src/main.ts'],
  bundle: true,
  external: ['node:child_process', 'node:path', 'obsidian', '@codemirror/state', '@codemirror/view'],
  nodePaths: [path.join(dependencies, 'node_modules')],
  format: 'cjs', target: 'es2022', platform: 'browser',
  outfile: path.join(target, 'main.js'), write: false,
  banner: { js: '/* Markdown Quiz Generator — generated from TypeScript source. */' },
  logLevel: 'info',
  plugins: [{
    name: 'publish-demo-plugin',
    setup(build) {
      build.onEnd(async result => {
        if (result.errors.length) return;
        const output = result.outputFiles.find(file => path.basename(file.path) === 'main.js');
        await publish('main.js', Buffer.from(output.contents));
        await writeFile(readyFile, 'ready\n');
      });
    }
  }]
});

// esbuild watches by polling, including edits through Windows Docker bind mounts.
await context.watch();
let syncing = false;
const timer = setInterval(async () => {
  if (syncing) return;
  syncing = true;
  try { await syncAssets(); }
  catch (error) { console.error(`Plugin asset update failed: ${error.message}`); }
  finally { syncing = false; }
}, 1000);

let stopping = false;
async function stop() {
  if (stopping) return;
  stopping = true;
  clearInterval(timer);
  await context.dispose();
}
process.on('SIGTERM', () => void stop());
process.on('SIGINT', () => void stop());
console.log(`Watching plugin source: ${source}`);
