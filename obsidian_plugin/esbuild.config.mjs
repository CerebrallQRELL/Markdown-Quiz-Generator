// Import dependencies from esbuild.
import esbuild from 'esbuild';
// Initialize options from the configured fields.
const options = {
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
