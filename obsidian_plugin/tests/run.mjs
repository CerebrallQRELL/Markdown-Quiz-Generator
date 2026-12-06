// Import dependencies from esbuild.
import { build } from 'esbuild';
// Import dependencies from happy-dom.
import { Window } from 'happy-dom';
// Import dependencies from node:url.
import { pathToFileURL } from 'node:url';
// Import dependencies from node:fs/promises.
import { mkdtemp, rm } from 'node:fs/promises';
// Import dependencies from node:path.
import path from 'node:path';

// Initialize window from new Window().
const window = new Window();
// Process each entry from the listed values.
for (const key of ['window', 'document', 'HTMLElement', 'Element', 'Node', 'Event', 'KeyboardEvent', 'MutationObserver', 'ResizeObserver']) {
  // Update globalThis[key].
  globalThis[key] = key === 'window' ? window : window[key];
}
// Make.
function make(tag, options = {}) {
  // Initialize el from this.ownerDocument.createElement(tag).
  const el = this.ownerDocument.createElement(tag);
  // Take this branch when options.text !== undefined.
  if (options.text !== undefined) el.textContent = options.text;
  // Take this branch when options.cls.
  if (options.cls) el.className = options.cls;
  // Process each entry from Object.entries(options.attr ?? {}).
  for (const [key, value] of Object.entries(options.attr ?? {})) el.setAttribute(key, value);
  // Process each entry from ['type', 'value', 'placeholder'].
  for (const key of ['type', 'value', 'placeholder']) if (options[key] !== undefined) el[key] = options[key];
  // Call this.append with el.
  this.append(el); return el;
}
// Update window.HTMLElement.prototype.createEl.
window.HTMLElement.prototype.createEl = make;
// Update window.HTMLElement.prototype.createDiv.
window.HTMLElement.prototype.createDiv = function (opts) { return make.call(this, 'div', opts); };
// Update window.HTMLElement.prototype.createSpan.
window.HTMLElement.prototype.createSpan = function (opts) { return make.call(this, 'span', opts); };
// Update window.HTMLElement.prototype.empty.
window.HTMLElement.prototype.empty = function () { this.replaceChildren(); };
// Update window.HTMLElement.prototype.addClass.
window.HTMLElement.prototype.addClass = function (...names) { this.classList.add(...names); };

// Initialize folder from await mkdtemp(path.join(process.cwd(), 'tests', '.build-')).
const folder = await mkdtemp(path.join(process.cwd(), 'tests', '.build-'));
// Ensure cleanup runs on every exit.
try {
  // Initialize outfile from path.join(folder, 'tests.mjs').
  const outfile = path.join(folder, 'tests.mjs');
  // Wait for build with the configured fields.
  await build({entryPoints: ['tests/ui.ts'], bundle: true, platform: 'node', format: 'esm', target: 'node22', outfile,
    // Supply alias for the enclosing object.
    plugins: [{name: 'mock-https', setup(build) {
      build.onResolve({filter: /^\.\/backend\/installer$/}, () => ({path: 'installer', namespace: 'setup-test'}));
      build.onLoad({filter: /.*/, namespace: 'setup-test'}, () => ({contents:
        'export const installLocalBackend = progress => globalThis.__installLocal(progress);'}));
      build.onResolve({filter: /^\.\/transport$/}, () => ({path: 'transport', namespace: 'mock'}));
      build.onLoad({filter: /.*/, namespace: 'mock'}, () => ({contents: 'export class ServerTransport { send(options) { return globalThis.__quizRequest(options); } }'}));
    }}], alias: {obsidian: path.resolve('tests/obsidian-stub.ts')}});
  // Wait for import with pathToFileURL(outfile).href.
  await import(pathToFileURL(outfile).href);
} finally {
  // Take this branch when path.dirname(path.resolve(folder)) !== path.resolve('tests').
  if (path.dirname(path.resolve(folder)) !== path.resolve('tests')) throw new Error('Unexpected test output folder');
  // Wait for rm with folder.
  await rm(folder, {recursive: true, force: true});
  // Wait for window.happyDOM.close.
  await window.happyDOM.close();
}
