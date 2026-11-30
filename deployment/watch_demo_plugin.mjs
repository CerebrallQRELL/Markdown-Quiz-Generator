// Build the checkout's plugin inside Docker without writing to the checkout.
import { createRequire } from 'node:module';
// Import dependencies from node:fs/promises.
import { mkdir, readFile, writeFile, rename, unlink, chmod, chown } from 'node:fs/promises';
// Import dependencies from node:crypto.
import { randomUUID } from 'node:crypto';
// Import dependencies from node:path.
import path from 'node:path';

// Initialize source from path.resolve(…).
const source = path.resolve(process.env.DEMO_PLUGIN_SOURCE || '/source/obsidian_plugin');
// Initialize target from path.resolve(…).
const target = path.resolve(process.env.DEMO_PLUGIN_TARGET || '/config/vault/.obsidian/plugins/markdown-quiz-generator');
// Initialize dependencies from path.resolve(process.env.DEMO_PLUGIN_DEPENDENCIES || '/plugin').
const dependencies = path.resolve(process.env.DEMO_PLUGIN_DEPENDENCIES || '/plugin');
// Initialize readyFile from process.env.DEMO_PLUGIN_READY_FILE || '/tmp/plugin-dev-ready'.
const readyFile = process.env.DEMO_PLUGIN_READY_FILE || '/tmp/plugin-dev-ready';
// Initialize require from createRequire(path.join(dependencies, 'package.json')).
const require = createRequire(path.join(dependencies, 'package.json'));
// Initialize esbuild from require('esbuild').
const esbuild = require('esbuild');

// Existing.
async function existing(file) {
  // Handle errors raised by this operation.
  try { return await readFile(file); }
  catch (error) { if (error.code === 'ENOENT') return null; throw error; }
}

// Publish.
async function publish(name, bytes) {
  // Initialize destination from path.join(target, name).
  const destination = path.join(target, name);
  // Take this branch when (await existing(destination))?.equals(bytes).
  if ((await existing(destination))?.equals(bytes)) return false;
  // Initialize temporary from path.join(target, `.${name}.${randomUUID()}.tmp`).
  const temporary = path.join(target, `.${name}.${randomUUID()}.tmp`);
  // Ensure cleanup runs on every exit.
  try {
    // Wait for writeFile with temporary.
    await writeFile(temporary, bytes);
    // Wait for chmod with temporary.
    await chmod(temporary, 0o644);
    // The LinuxServer desktop user must retain ownership of its plugin files.
    if (process.getuid?.() === 0) await chown(temporary, 1000, 1000);
    // Wait for rename with temporary.
    await rename(temporary, destination);
  } finally {
    // Wait for unlink(temporary).catch with error => { if (error.code !== 'ENOENT') throw error; }.
    await unlink(temporary).catch(error => { if (error.code !== 'ENOENT') throw error; });
  }
  // Call console.log with `Updated Docker Obsidian plugin: ${name}`.
  console.log(`Updated Docker Obsidian plugin: ${name}`);
  // Return true.
  return true;
}

// Sync assets.
async function syncAssets() {
  // Initialize manifest from await readFile(path.join(source, 'manifest.json')).
  const manifest = await readFile(path.join(source, 'manifest.json'));
  // Take this branch when JSON.parse(manifest.toString('utf8')).id !== 'markdown-quiz-gene….
  if (JSON.parse(manifest.toString('utf8')).id !== 'markdown-quiz-generator') {
    // Report the failure to the caller.
    throw new Error('The development source must be Markdown Quiz Generator.');
  }
  // Wait for publish with 'manifest.json'.
  await publish('manifest.json', manifest);
  // Wait for publish with 'styles.css'.
  await publish('styles.css', await readFile(path.join(source, 'styles.css')));
}

// Wait for mkdir with target.
await mkdir(target, { recursive: true });
// Wait for unlink(readyFile).catch with error => { if (error.code !== 'ENOENT') throw error; }.
await unlink(readyFile).catch(error => { if (error.code !== 'ENOENT') throw error; });
// Wait for syncAssets.
await syncAssets();

// Keep these build options aligned with obsidian_plugin/esbuild.config.mjs.
// Resolve packages from the Linux image, never a Windows checkout's node_modules.
const context = await esbuild.context({
  // Supply abs working dir for the enclosing object.
  absWorkingDir: source,
  // Supply entry points for the enclosing object.
  entryPoints: ['src/main.ts'],
  // Supply bundle for the enclosing object.
  bundle: true,
  // Supply external for the enclosing object.
  external: ['node:child_process', 'node:path', 'obsidian', '@codemirror/state', '@codemirror/view'],
  // Supply node paths for the enclosing object.
  nodePaths: [path.join(dependencies, 'node_modules')],
  // Supply format for the enclosing object.
  format: 'cjs', target: 'es2022', platform: 'browser',
  // Supply outfile for the enclosing object.
  outfile: path.join(target, 'main.js'), write: false,
  // Supply banner for the enclosing object.
  banner: { js: '/* Markdown Quiz Generator — generated from TypeScript source. */' },
  // Supply log level for the enclosing object.
  logLevel: 'info',
  // Supply plugins for the enclosing object.
  plugins: [{
    // Supply name for the enclosing object.
    name: 'publish-demo-plugin',
    // Setup.
    setup(build) {
      // Call build.onEnd with the callback.
      build.onEnd(async result => {
        // Take this branch when result.errors.length.
        if (result.errors.length) return;
        // Initialize output from result.outputFiles.find(…).
        const output = result.outputFiles.find(file => path.basename(file.path) === 'main.js');
        // Wait for publish with 'main.js'.
        await publish('main.js', Buffer.from(output.contents));
        // Wait for writeFile with readyFile.
        await writeFile(readyFile, 'ready\n');
      });
    }
  }]
});

// esbuild watches by polling, including edits through Windows Docker bind mounts.
await context.watch();
// Initialize syncing from false.
let syncing = false;
// Initialize timer from setInterval(…).
const timer = setInterval(async () => {
  // Take this branch when syncing.
  if (syncing) return;
  // Update syncing.
  syncing = true;
  // Ensure cleanup runs on every exit.
  try { await syncAssets(); }
  catch (error) { console.error(`Plugin asset update failed: ${error.message}`); }
  finally { syncing = false; }
}, 1000);

// Initialize stopping from false.
let stopping = false;
// Stop.
async function stop() {
  // Take this branch when stopping.
  if (stopping) return;
  // Update stopping.
  stopping = true;
  // Call clearInterval with timer.
  clearInterval(timer);
  // Wait for context.dispose.
  await context.dispose();
}
// Call process.on with 'SIGTERM'.
process.on('SIGTERM', () => void stop());
// Call process.on with 'SIGINT'.
process.on('SIGINT', () => void stop());
// Call console.log with `Watching plugin source: ${source}`.
console.log(`Watching plugin source: ${source}`);
