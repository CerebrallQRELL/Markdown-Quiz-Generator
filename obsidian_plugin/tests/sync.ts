// Import dependencies from node:assert/strict.
import assert from 'node:assert/strict';
// Import dependencies from obsidian.
import { TFile } from 'obsidian';
// Import dependencies from ../src/main.
import QuizPlugin from '../src/main';

// Deferred.
function deferred() {
  // Reserve resolve for the result.
  let resolve!: () => void;
  // Initialize promise from new Promise<void>(done => { resolve = done; }).
  const promise = new Promise<void>(done => { resolve = done; });
  // Return {promise, resolve}.
  return {promise, resolve};
}

// Define the after debounce callback.
const afterDebounce = () => new Promise<void>(resolve => window.setTimeout(resolve, 15));

// Fixture.
function fixture() {
  // Initialize plugin from new QuizPlugin() as any.
  const plugin = new QuizPlugin() as any;
  // Initialize files from new Map<string, TFile>().
  const files = new Map<string, TFile>();
  // Call Object.assign with plugin.
  Object.assign(plugin, {
    // Supply active for the enclosing object.
    active: true, connected: true,
    // Supply ready for the enclosing object.
    ready: true,
    // Supply settings for the enclosing object.
    settings: {...plugin.settings, connectionMode: 'server', debounceMs: 0, autoSync: true},
    // Supply save settings for the enclosing object.
    saveSettings: async () => {},
    // Supply app for the enclosing object.
    app: {
      // Supply vault for the enclosing object.
      vault: {
        // Supply get markdown files for the enclosing object.
        getMarkdownFiles: () => [...files.values()],
        // Supply get abstract file by path for the enclosing object.
        getAbstractFileByPath: (path: string) => files.get(path),
        // Supply read for the enclosing object.
        read: async (file: TFile) => `#quiz\nTerm:: ${file.path}`,
      },
      // Supply workspace for the enclosing object.
      workspace: {getLeavesOfType: () => []},
    },
  });
  // Define the add callback.
  const add = (path: string) => { files.set(path, Object.assign(new TFile(), {path})); };
  // Return {plugin, files, add}.
  return {plugin, files, add};
}

{
  // Initialize {plugin, add} from fixture().
  const {plugin, add} = fixture();
  // Call add with 'original.md'.
  add('original.md');
  // Initialize enteredManifest from deferred().
  const enteredManifest = deferred();
  // Initialize finishManifest from deferred().
  const finishManifest = deferred();
  // Initialize writes from [].
  const writes: {path: string; payload: any}[] = [];
  // Initialize revision from 0.
  let revision = 0;
  // Update plugin.api.
  plugin.api = {
    // Supply health for the enclosing object.
    health: async () => ({capabilities: ['note-sync-revisions-v1']}),
    // Supply call for the enclosing object.
    call: async (path: string, payload: any) => {
      // Take this branch when path === '/sync/revision'.
      if (path === '/sync/revision') return {sync_revision: revision};
      // Append {path, payload} to writes.
      writes.push({path, payload});
      // Take this branch when path === '/sync/manifest'.
      if (path === '/sync/manifest') {
        // Call enteredManifest.resolve.
        enteredManifest.resolve();
        await finishManifest.promise;
        // Return {ok: true, sync_revision: revision}.
        return {ok: true, sync_revision: revision};
      }
      // Return {ok: true, sync_revision: ++revision}.
      return {ok: true, sync_revision: ++revision};
    },
  };
  // Initialize snapshot from plugin.fullSync().
  const snapshot = plugin.fullSync();
  await enteredManifest.promise;
  // Call add with 'newer.md'.
  add('newer.md');
  // Call plugin.queueSync with 'newer.md'.
  plugin.queueSync('newer.md');
  // Wait for afterDebounce.
  await afterDebounce();
  // Initialize duringSnapshot from writes.map(({payload}) => payload.source_file ?? 'manifest').
  const duringSnapshot = writes.map(({payload}) => payload.source_file ?? 'manifest');
  // Call finishManifest.resolve.
  finishManifest.resolve();
  await snapshot;
  // Wait for plugin.flushSync.
  await plugin.flushSync();
  // Call assert.deepEqual with duringSnapshot.
  assert.deepEqual(duringSnapshot, ['original.md', 'manifest'], 'The incremental write waits for its snapshot');
  // Call assert.deepEqual with writes.map(({payload}) => payload.source_file ?? 'manifest').
  assert.deepEqual(writes.map(({payload}) => payload.source_file ?? 'manifest'), ['original.md', 'manifest', 'newer.md']);
  // Call assert.deepEqual with writes.map(({payload}) => payload.expected_revision).
  assert.deepEqual(writes.map(({payload}) => payload.expected_revision), [0, 1, 1]);
  // Call assert.deepEqual with writes.map(({payload}) => payload.regenerate).
  assert.deepEqual(writes.map(({payload}) => payload.regenerate), [undefined, true, true]);
}

{
  // Initialize {plugin, add} from fixture().
  const {plugin, add} = fixture();
  // Call add with 'retry.md'.
  add('retry.md');
  // Call add with 'unrelated.md'.
  add('unrelated.md');
  // Initialize attempted from [].
  const attempted: string[] = [];
  // Initialize unrelated from deferred().
  const unrelated = deferred();
  // Initialize retried from deferred().
  const retried = deferred();
  // Update plugin.api.
  plugin.api = {
    // Supply health for the enclosing object.
    health: async () => ({capabilities: ['managed-vault-sync']}),
    // Supply call for the enclosing object.
    call: async (path: string, payload: any) => {
      if (path === '/sync/revision') return {sync_revision: 0};
      // Append payload.source_file to attempted.
      attempted.push(payload.source_file);
      // Take this branch when attempted.length === 1.
      if (attempted.length === 1) throw new Error('temporary transport failure');
      // Take this branch when payload.source_file === 'unrelated.md'.
      if (payload.source_file === 'unrelated.md') unrelated.resolve();
      // Take this branch when payload.source_file === 'retry.md'.
      if (payload.source_file === 'retry.md') retried.resolve();
      // Return {ok: true}.
      return {ok: true, sync_revision: 1};
    },
  };
  // Call plugin.queueSync with 'retry.md'.
  plugin.queueSync('retry.md');
  // Call plugin.queueSync with 'unrelated.md'.
  plugin.queueSync('unrelated.md');
  // Initialize recovery from await Promise.race([ Promise.all([unrelated.promise, retried.pro….
  const recovery = await Promise.race([
    Promise.all([unrelated.promise, retried.promise]).then(() => 'recovered'),
    new Promise<string>(resolve => window.setTimeout(() => resolve('timed out'), 2000)),
  ]);
  // Call assert.equal with recovery.
  assert.equal(recovery, 'recovered', 'One failure neither starves unrelated notes nor requires another edit');
  // Call assert.deepEqual with attempted.
  assert.deepEqual(attempted, ['retry.md', 'unrelated.md', 'retry.md']);
}

{
  // Initialize {plugin, files, add} from fixture().
  const {plugin, files, add} = fixture();
  // Call add with 'middle.md'.
  add('middle.md');
  // Initialize enteredRename from deferred().
  const enteredRename = deferred();
  // Initialize finishRename from deferred().
  const finishRename = deferred();
  // Initialize renames from [].
  const renames: [string, string][] = [];
  // Update plugin.api.
  plugin.api = {
    // Supply health for the enclosing object.
    health: async () => ({capabilities: ['managed-vault-sync']}),
    // Supply call for the enclosing object.
    call: async (path: string, payload: any) => {
      if (path === '/sync/revision') return {sync_revision: 0};
      const {source_file, old_path} = payload;
      // Append [source_file, old_path] to renames.
      renames.push([source_file, old_path]);
      // Take this branch when renames.length === 1.
      if (renames.length === 1) { enteredRename.resolve(); await finishRename.promise; }
      // Return {ok: true}.
      return {ok: true, sync_revision: 1};
    },
  };
  // Call plugin.queueSync with 'middle.md'.
  plugin.queueSync('middle.md', 'original.md');
  await enteredRename.promise;
  // Call files.delete with 'middle.md'.
  files.delete('middle.md');
  // Call add with 'final.md'.
  add('final.md');
  // Call plugin.queueSync with 'final.md'.
  plugin.queueSync('final.md', 'middle.md');
  // Wait for afterDebounce.
  await afterDebounce();
  // Call finishRename.resolve.
  finishRename.resolve();
  // Wait for plugin.flushSync.
  await plugin.flushSync();
  // Wait for plugin.flushSync.
  await plugin.flushSync();
  // Call assert.deepEqual with renames.
  assert.deepEqual(renames, [['middle.md', 'original.md'], ['final.md', 'middle.md']]);
}

// Exercise the event queue with a visible coding question and an open filter pane.
{
  const {plugin, add} = fixture();
  add('edited.md');
  const controller = plugin.session('sidebar');
  controller.state = {session_id: 'live', question: {question_id: 'old'}, quiz_type: 'coding'};
  plugin.settings.sessionIds = {};
  let filterUpdates = 0;
  let resumes = 0;
  let stale: string[] = [];
  plugin.app.workspace.getLeavesOfType = () => [{view: {refreshTags: () => { filterUpdates++; }}}];
  plugin.api = {
    health: async () => ({capabilities: []}),
    call: async () => ({stale_questions: stale, sync_revision: 1}),
    quiz: async (action: string) => {
      assert.equal(action, 'resume');
      resumes++;
      return {...controller.state, question: {question_id: 'updated'}};
    },
  };
  plugin.queueSync('edited.md');
  await afterDebounce();
  assert.equal(filterUpdates, 1, 'A tag-only edit refreshes the open filter list');
  assert.equal(resumes, 0, 'Editing tags keeps the active question and its draft');
  stale = ['old'];
  plugin.queueSync('edited.md');
  await afterDebounce();
  assert.equal(resumes, 1, 'The displayed question refreshes without a user action');
  assert.equal(controller.state.question.question_id, 'updated');
}
