// Import dependencies from node:assert/strict.
import assert from 'node:assert/strict';
// Import dependencies from ./sync.
import './sync';

// Import dependencies from @codemirror/state.
import { EditorState } from '@codemirror/state';

// Import dependencies from @codemirror/view.
import { EditorView } from '@codemirror/view';

// Import dependencies from obsidian.
import { editorInfoField, editorLivePreviewField } from 'obsidian';

// Import dependencies from ../src/views/blocks.
import { findBlocks, codeHash, normalizeCode } from '../src/views/blocks';

// Import dependencies from ../src/backend/api.
import { QuizClient, validateResponse } from '../src/backend/api';

// Import dependencies from ../src/views/inlineCodeQuiz.
import { mountPractice, livePreviewExtension } from '../src/views/inlineCodeQuiz';

// Import dependencies from ../src/quiz/session.
import { SessionController } from '../src/quiz/session';

// Import dependencies from ../src/views/CodeBlankEditor.
import { mountBlankEditor } from '../src/views/CodeBlankEditor';

// Import dependencies from ../src/quiz/filters.
import { renderFilters } from '../src/quiz/filters';

// Import dependencies from ../src/views/QuizView.
import { QuizView } from '../src/views/QuizView';

// Import dependencies from ../src/settings/settings.
import { defaults, dockerConnectionSettings, switchConnectionMode } from '../src/settings/settings';
// Import dependencies from ../src/main.
import QuizPlugin, { DevelopmentBuildReloader } from '../src/main';

const secretClient = Object.create(QuizPlugin.prototype);
secretClient.settings = {backendUrl: 'https://127.0.0.1:8765', vaultKey: 'vault-a', connectionMode: 'server', username: 'quiz'};
const secretIds: string[] = [];
secretClient.app = {secretStorage: {getSecret(id: string) {
  assert.match(id, /^[a-z0-9-]{1,64}$/);
  secretIds.push(id);
  return 'stored-token';
}}};
assert.equal(secretClient.serverPassword, 'stored-token');
assert.equal(secretClient.serverPassword, 'stored-token');
secretClient.settings.vaultKey = 'vault-b';
assert.equal(secretClient.serverPassword, 'stored-token');
assert.equal(secretIds[0], secretIds[1]);
assert.notEqual(secretIds[0], secretIds[2]);

// Initialize savedConnection from the configured fields.
const savedConnection = {...defaults, connectionMode: 'server' as const, backendUrl: 'https://old.example.test',
  // Supply python path for the enclosing object.
  pythonPath: 'C:/Python/python.exe', initialized: true, sessionIds: {sidebar: 'server-session'}};
// Initialize dockerSettings from dockerConnectionSettings(savedConnection).
const dockerSettings = dockerConnectionSettings(savedConnection);
// Call assert.equal with dockerSettings.connectionMode.
assert.equal(dockerSettings.connectionMode, 'server');
assert.equal(dockerSettings.backendUrl, savedConnection.backendUrl);
assert.deepEqual(dockerSettings.sessionIds, savedConnection.sessionIds);
const profileTest = {...dockerSettings, username: 'remote-user', vaultKey: 'remote-vault'};
switchConnectionMode(profileTest, 'local');
assert.equal(profileTest.backendUrl, defaults.backendUrl);
assert.equal(profileTest.username, 'quiz');
switchConnectionMode(profileTest, 'server');
assert.equal(profileTest.backendUrl, savedConnection.backendUrl);
assert.equal(profileTest.username, 'remote-user');
assert.equal(profileTest.vaultKey, 'remote-vault');
// Call assert.equal with dockerConnectionSettings(savedConnection).
assert.equal(dockerConnectionSettings(savedConnection).backendUrl, savedConnection.backendUrl);
assert.ok(!('pythonPath' in dockerSettings));
// Initialize localSettings from {...defaults, sessionIds: {sidebar: 'local-session'}}.
const localSettings = {...defaults, sessionIds: {sidebar: 'local-session'}};
// Call assert.deepEqual with dockerConnectionSettings(localSettings, {MQ_DOCKER_DESKTOP: '1'}….
assert.deepEqual(dockerConnectionSettings(localSettings).sessionIds, localSettings.sessionIds,
  'Docker reconnects preserve sessions from the same backend');

// Initialize buildSignature from 'initial'.
let buildSignature = 'initial';
// Initialize buildBusy from false.
let buildBusy = false;
// Initialize buildReloads from 0.
let buildReloads = 0;
// Initialize buildReloader from new DevelopmentBuildReloader(async () => buildSignature, () => b….
const buildReloader = new DevelopmentBuildReloader(async () => buildSignature, () => buildBusy,
  async () => { buildReloads++; });
// Wait for buildReloader.check.
await buildReloader.check();
// Update buildSignature.
buildSignature = 'partial'; await buildReloader.check();
// Update buildSignature.
buildSignature = 'finished'; await buildReloader.check();
// Call assert.equal with buildReloads.
assert.equal(buildReloads, 0, 'Changing build files must settle before reload');
// Update buildBusy.
buildBusy = true; await buildReloader.check();
// Call assert.equal with buildReloads.
assert.equal(buildReloads, 0, 'Generation in flight postpones development reload');
// Update buildBusy.
buildBusy = false; await buildReloader.check(); await buildReloader.check();
// Call assert.equal with buildReloads.
assert.equal(buildReloads, 1, 'A stable completed build reloads only once');
// Initialize stoppedReloader from new DevelopmentBuildReloader(async () => buildSignature, () => f….
const stoppedReloader = new DevelopmentBuildReloader(async () => buildSignature, () => false,
  async () => { buildReloads++; });
// Wait for stoppedReloader.check.
await stoppedReloader.check(); buildSignature = 'another'; await stoppedReloader.check();
// Call stoppedReloader.stop.
stoppedReloader.stop(); await stoppedReloader.check();
// Call assert.equal with buildReloads.
assert.equal(buildReloads, 1, 'Unloading cancels the development watcher');
// Call console.log with 'Docker-managed connection migration and stable, idle-only devel….
console.log('Docker-managed connection migration and stable, idle-only development reload checks passed.');



// Initialize text from '# Notes\n```python\nprint("café")\n```\n~~~py\nprint("café")\n~….
const text = '# Notes\n```python\nprint("café")\n```\n~~~py\nprint("café")\n~~~\n```js\nignored()\n```';

// Initialize blocks from findBlocks(text).
const blocks = findBlocks(text);

// Call assert.equal with blocks.length.
assert.equal(blocks.length, 2);

// Call assert.deepEqual with blocks.map(b => b.occurrence).
assert.deepEqual(blocks.map(b => b.occurrence), [1, 2]);

// Call assert.equal with text.slice(blocks[0].from, blocks[0].to).
assert.equal(text.slice(blocks[0].from, blocks[0].to), '```python\nprint("café")\n```');

// Call assert.equal with findBlocks('```python\nunclosed').length.
assert.equal(findBlocks('```python\nunclosed').length, 0);

// Call assert.equal with await codeHash('print(1) \n').
assert.equal(await codeHash('print(1)  \n'), await codeHash('\nprint(1)'));

// Initialize large from Array.from({length: 2000}, (_, i) => '```python\nprint(' + i + '…(…).
const large = Array.from({length: 2000}, (_, i) => '```python\nprint(' + i + ')\n```').join('\n');

// Initialize started from performance.now().
const started = performance.now();

// Call assert.equal with findBlocks(large).length.
assert.equal(findBlocks(large).length, 2000);

// Call assert.ok with performance.now() - started < 1500.
assert.ok(performance.now() - started < 1500, 'Large-note scan should remain inexpensive');

// Call assert.throws with () => validateResponse('/health', {status: 'ok', api_version: 2}).
assert.throws(() => validateResponse('/health', {status: 'ok', api_version: 2}));

// Call assert.throws with () => validateResponse('/quiz/start', {question_id: 1}).
assert.throws(() => validateResponse('/quiz/start', {question_id: 1}));
const mcReply = (texts: string[]) => ({session_id: 'biology', complete: false, progress: {},
  question: {type: 'multiple-choice', answers: texts.map((text, i) => ({id: String(i), text}))}});
validateResponse('/quiz/regenerate', mcReply(['Ribosome', 'Lysosome', 'Golgi apparatus', 'Vacuole']));
assert.throws(() => validateResponse('/quiz/regenerate', mcReply(['Ribosome', 'Lysosome', 'Vacuole'])));
assert.throws(() => validateResponse('/quiz/resume', mcReply(['Ribosome', 'ribosome ', 'Golgi apparatus', 'Vacuole'])));



// Initialize calls from 0.
let calls = 0;

// Reserve release for the result.
let release: ((value: unknown) => void) | undefined;

// Initialize coding from the configured fields.
const coding: any = {question_id: 'q1', source_id: 'underlying', source_file: 'note.md', source_line: 1,

  // Supply type for the enclosing object.
  type: 'coding', blank_code: 'print(<BLANK_1> + <BLANK_2>)', blanks: [{id: 'blank_1', marker: '<BLANK_1>'}, {id: 'blank_2', marker: '<BLANK_2>'}],

  // Supply expected output for the enclosing object.
  expected_output: '2\n', difficulty: 'medium', mastery: 0, completed: false, attempts: [], result: null, draft: {}};

// Initialize progress from the configured fields.
const progress = {answered: 0, correct: 0, incorrect: 0, first_correct: 0, retry_correct: 0, failed_runs: 0, missed: [], percent: 0};

// Initialize sessionState from the configured fields.
const sessionState: any = {session_id: 's1', quiz_type: 'coding', question: coding, index: 0, total: 1, complete: false, progress};

// Initialize controllers from new Map<string, SessionController>().
const controllers = new Map<string, SessionController>();

// Initialize fake from the configured fields.
const fake: any = {

  // Supply settings for the enclosing object.
  settings: {inline: true, livePreview: true, difficulty: 'medium', quizType: 'coding', tags: [], excludeTags: [],

    // Supply tag history for the enclosing object.
    tagHistory: {}, collapsed: {}, sessionIds: {}, dateFrom: '', dateTo: '', dueOnly: false, currentOnly: false, direction: 'random', length: 10},

  // Supply selected tags for the enclosing object.
  selectedTags: [], currentNote: 'note.md', active: true, widgetRevision: 0, inlineDisposers: new Set<() => void>(),

  // Supply app for the enclosing object.
  app: {workspace: {layoutReady: true}},

  // Supply save settings for the enclosing object.
  saveSettings: async () => {}, rememberTag: () => {}, ensureInitialized: async () => {},

  // Session.
  session(key: string) { if (!controllers.has(key)) controllers.set(key, new SessionController(fake, key)); return controllers.get(key)!; },

  // Supply api for the enclosing object.
  api: {

    // Supply health for the enclosing object.
    health: async () => ({status: 'ok', ollama: true, sandbox: true}),

    // Supply catalog for the enclosing object.
    catalog: async () => ({count: 2, tags: ['Python', 'Notes'], stats: {total: 2, due: 2, mastered: 0, learning: 0, new: 2}}),

    // Supply quiz for the enclosing object.
    quiz: async (action: string, payload: any) => {

      // Take this branch when action === 'draft'.
      if (action === 'draft') return sessionState;

      calls++;

      // Take this branch when action === 'answer'.
      if (action === 'answer') return new Promise(resolve => { release = resolve; });

      // Return structuredClone(sessionState).
      return structuredClone(sessionState);

    }

  }

};

// Initialize host from document.createElement('div').
const host = document.createElement('div'); document.body.append(host);

// Initialize dispose from mountPractice(fake, host, 'note.md', blocks[0]).
const dispose = mountPractice(fake, host, 'note.md', blocks[0]);

// Call assert.equal with calls.
assert.equal(calls, 0, 'Rendering does not generate a question');

// Define the button callback.
const button = (label: string) => [...host.querySelectorAll('button')].find(b => b.textContent === label)!;

// Call assert.equal with host.querySelector('[aria-label="Program input"]').
assert.equal(host.querySelector('[aria-label="Program input"]'), null);
// Call button('Start practice').click.
button('Start practice').click();

await new Promise(resolve => setTimeout(resolve, 30));

// Call assert.equal with calls.
assert.equal(calls, 1);
// Call assert.equal with (host.querySelector('[aria-label="Program input"]') as HTMLTextA….
assert.equal(host.querySelector('[aria-label="Program input"]'), null);
// Call assert.ok with host.querySelector('[aria-label="Coding difficulty"]').
assert.ok(host.querySelector('[aria-label="Coding difficulty"]'));

// Initialize inputs from the listed values.
const inputs = [...host.querySelectorAll<HTMLTextAreaElement>('.mq-code-editor textarea')];

// Call assert.equal with inputs.length.
assert.equal(inputs.length, 2);

// Call assert.ok with host.querySelector('.mq-code-editor')?.textContent?.includes(…).
assert.ok(host.querySelector('.mq-code-editor')?.textContent?.includes('print('));

// Update inputs[0].value.
inputs[0].value = '1'; inputs[0].dispatchEvent(new Event('input'));

assert.equal(button('Fill next blank').disabled, false);

// Update inputs[1].value.
inputs[1].value = '1'; inputs[1].dispatchEvent(new Event('input'));

assert.equal(button('Fill next blank').disabled, true);

// Call inputs[0].focus.
inputs[0].focus(); inputs[0].dispatchEvent(new KeyboardEvent('keydown', {key: 'Tab', bubbles: true, cancelable: true}));

// Call assert.equal with document.activeElement.
assert.equal(document.activeElement, inputs[1], 'Tab moves between blanks');

// Call button('Run answer').click.
button('Run answer').click(); button('Run answer').click();

// Call assert.equal with calls.
assert.equal(calls, 2, 'Concurrent submissions are suppressed');

// Initialize solved from structuredClone(sessionState).
const solved = structuredClone(sessionState);

// Update solved.question.completed.
solved.question.completed = true;

// Update solved.question.result.
solved.question.result = {correct: true, completed: true, status: 'correct', stdout: '2\n', stderr: '', attempts: 1, mastery: 2};

// Update solved.question.mastery.
solved.question.mastery = 2; solved.result = solved.question.result;

// Call release! with solved.
release!(solved);

await new Promise(resolve => setTimeout(resolve, 0));

// Call assert.ok with host.textContent?.includes('Received output').
assert.ok(host.textContent?.includes('Received output'));

// Call assert.ok with host.textContent?.includes('Correct output').
assert.ok(host.textContent?.includes('Correct output'));

// Initialize controller from [...controllers.values()][0].
const controller = [...controllers.values()][0];

// Call assert.equal with controller.state?.question?.source_id.
assert.equal(controller.state?.question?.source_id, 'underlying');

// Call dispose.
dispose();

// Call assert.equal with host.isConnected.
assert.equal(host.isConnected, false);

// Initialize secondHost from document.createElement('div').
const secondHost = document.createElement('div'); document.body.append(secondHost);

// Initialize secondDispose from mountPractice(fake, secondHost, 'note.md', blocks[0]).
const secondDispose = mountPractice(fake, secondHost, 'note.md', blocks[0]);

await new Promise(resolve => setTimeout(resolve, 10));

// Call assert.ok with secondHost.textContent?.includes('Correct output').
assert.ok(secondHost.textContent?.includes('Correct output'), 'Closing/remounting preserves inline practice');

// Call secondDispose.
secondDispose();



// Initialize protectedHost from document.createElement('div').
const protectedHost = document.createElement('div'); document.body.append(protectedHost);

// Initialize editor from mountBlankEditor(protectedHost, coding, () => {}, () => {}).
const editor = mountBlankEditor(protectedHost, coding, () => {}, () => {});

// Initialize originalTemplate from editor.model.template.
const originalTemplate = editor.model.template;

// Call assert.throws with () => editor.model.set('protected', 'overwrite').
assert.throws(() => editor.model.set('protected', 'overwrite'));

// Call assert.throws with () => { (editor.model as any).template = 'overwrite'; }.
assert.throws(() => { (editor.model as any).template = 'overwrite'; });

// Update editor.inputs[0].value.
editor.inputs[0].value = 'paste\n    multiline'; editor.inputs[0].dispatchEvent(new Event('input'));

// Call assert.equal with editor.model.template.
assert.equal(editor.model.template, originalTemplate);

// Call assert.deepEqual with Object.keys(editor.model.answers()).
assert.deepEqual(Object.keys(editor.model.answers()), ['blank_1', 'blank_2']);

// Call assert.equal with protectedHost.querySelector('[contenteditable="true"]').
assert.equal(protectedHost.querySelector('[contenteditable="true"]'), null);

await new Promise(resolve => setTimeout(resolve, 5));

// Call assert.ok with protectedHost.querySelector('.token.keyword').
assert.ok(protectedHost.querySelector('.token.keyword'), 'Syntax tokens remain visible');

// Call editor.dispose.
editor.dispose();



// Initialize state from EditorState.create(…).
const state = EditorState.create({doc: text, extensions: [editorInfoField, editorLivePreviewField, livePreviewExtension(fake)]});

// Call assert.ok with state.facet(EditorView.decorations).some(…).
assert.ok(state.facet(EditorView.decorations).some(value => typeof value !== 'function' && value.size === 2));

// Call assert.equal with state.doc.toString().
assert.equal(state.doc.toString(), text);

// Initialize transaction from state.update(…).
const transaction = state.update({changes: {from: 0, to: text.length, insert: 'No code'}});

// Call assert.ok with transaction.state.facet(EditorView.decorations).every(…).
assert.ok(transaction.state.facet(EditorView.decorations).every(value => typeof value === 'function' || value.size === 0));



// Initialize filtersHost from document.createElement('div').
const filtersHost = document.createElement('div'); document.body.append(filtersHost);

// Initialize filterChanges from 0.
let filterChanges = 0;

// Call renderFilters with filtersHost.
renderFilters(filtersHost, fake, ['Python', 'Notes'], () => { filterChanges++; });

// Initialize sections from [...filtersHost.querySelectorAll('details')].
const sections = [...filtersHost.querySelectorAll('details')];

// Initialize searches from the listed values.
const searches = [...filtersHost.querySelectorAll<HTMLInputElement>('input[type=search]')];

// Update searches[0].value.
searches[0].value = 'Pyth'; searches[0].dispatchEvent(new Event('input'));

// Call searches[0].dispatchEvent with new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cance….
searches[0].dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true}));

// Call assert.deepEqual with fake.selectedTags.
assert.deepEqual(fake.selectedTags, ['Python']);

// Initialize excludePython from [...sections[1].querySelectorAll('button')].find(b => b.textCont….
const excludePython = [...sections[1].querySelectorAll('button')].find(b => b.textContent === 'Python')!;

// Call excludePython.click.
excludePython.click();

// Call assert.deepEqual with fake.selectedTags.
assert.deepEqual(fake.selectedTags, []);

// Call assert.deepEqual with fake.settings.excludeTags.
assert.deepEqual(fake.settings.excludeTags, ['Python']);

// Call assert.ok with sections[1].querySelector('.mq-chips')?.textContent?.includes(…).
assert.ok(sections[1].querySelector('button[aria-label="Remove Python"]'));

// Update sections[1].open.
sections[1].open = false; sections[1].dispatchEvent(new Event('toggle'));

// Call assert.equal with fake.settings.collapsed.exclude.
assert.equal(fake.settings.collapsed.exclude, true);

// Call assert.ok with sections[1].querySelector('summary')?.textContent?.includes(…).
assert.ok(sections[1].querySelector('summary')?.textContent?.includes('1 selected'));

const addIncludedTag = sections[0].querySelector<HTMLButtonElement>('button[aria-label="Add include tag"]')!;
assert.ok(addIncludedTag.disabled);
searches[0].value = ' #pYTHON ';
searches[0].dispatchEvent(new Event('input'));
assert.ok(!addIncludedTag.disabled);
addIncludedTag.click();
assert.deepEqual(fake.selectedTags, ['Python']);
assert.deepEqual(fake.settings.excludeTags, []);
assert.equal(searches[0].value, '');
assert.equal(document.activeElement, searches[0]);

searches[0].value = 'Python';
searches[0].dispatchEvent(new Event('input'));
assert.ok(addIncludedTag.disabled);
assert.match(sections[0].textContent ?? '', /Tag already selected/);
const removeIncludedTag = sections[0].querySelector<HTMLButtonElement>('button[aria-label="Remove Python"]')!;
assert.equal(removeIncludedTag.textContent, 'X');
removeIncludedTag.click();
assert.deepEqual(fake.selectedTags, []);
assert.ok(!addIncludedTag.disabled);

searches[0].value = 'missing-tag';
searches[0].dispatchEvent(new Event('input'));
assert.ok(!addIncludedTag.disabled);
addIncludedTag.click();
assert.deepEqual(fake.selectedTags, ['missing-tag']);
sections[0].querySelector<HTMLButtonElement>('button[aria-label="Remove missing-tag"]')!.click();
searches[1].focus();
searches[1].value = '#custom';
searches[1].dispatchEvent(new Event('input'));
searches[0].focus();
assert.deepEqual(fake.settings.excludeTags, ['custom']);
assert.equal(document.activeElement, searches[0]);
assert.ok(![...filtersHost.querySelectorAll('label')].some(label => label.textContent?.startsWith('Direction')));

// Call assert.equal with filtersHost.querySelectorAll('input[type=date]').length.
assert.equal(filtersHost.querySelectorAll('input[type=date]').length, 2);

// Initialize dates from the listed values.
const dates = [...filtersHost.querySelectorAll<HTMLInputElement>('input[type=date]')];

// Update dates[0].value.
dates[0].value = '2026-10-14'; dates[0].dispatchEvent(new Event('change'));

// Call assert.equal with fake.settings.dateFrom.
assert.equal(fake.settings.dateFrom, '2026-10-14');

// Call assert.ok with filterChanges >= 3.
assert.ok(filterChanges >= 3);



// Sidebar uses one selector and preserves controller state when changing notes.

// Update fake.settings.dateFrom.
fake.settings.dateFrom = ''; fake.settings.excludeTags = [];

// Initialize sidebar from fake.session('sidebar').
const sidebar = fake.session('sidebar');

// Initialize view from new QuizView({app: fake.app} as never, fake).
const view = new QuizView({app: fake.app} as never, fake);

// Call document.body.append with view.contentEl.
document.body.append(view.contentEl);

// Wait for view.onOpen.
await view.onOpen();

// A connection arriving during a failed pane refresh must queue another read.
const paneHealth = fake.api.health;
let releaseFailedRefresh!: () => void;
const failedRefreshGate = new Promise<void>(resolve => { releaseFailedRefresh = resolve; });
let paneHealthReads = 0;
fake.api.health = async () => {
  if (++paneHealthReads === 1) {
    await failedRefreshGate;
    throw new Error('Disconnected');
  }
  return paneHealth();
};
const failedRefresh = view.refresh();
await view.refresh();
releaseFailedRefresh();
await failedRefresh;
await new Promise<void>(resolve => window.setTimeout(resolve, 0));
assert.equal(paneHealthReads, 2, 'A connection refresh is retried after the first refresh finishes');
assert.ok(view.contentEl.textContent?.includes('2 questions available'));
fake.api.health = paneHealth;

// Initialize radios from the listed values.
const radios = [...view.contentEl.querySelectorAll<HTMLInputElement>('input[type=radio]')];

// Call assert.equal with radios.length.
assert.equal(radios.length, 2); assert.equal(radios.filter(r => r.checked).length, 1);

// Call assert.ok with view.contentEl.textContent?.includes('2 questions available').
assert.ok(view.contentEl.textContent?.includes('2 questions available'));
// Call assert.ok with view.contentEl.querySelector(…).
assert.ok(!view.contentEl.querySelector('.mq-generation-settings [aria-label="Coding model"]'), 'Quiz menu omits model selection');
// Update fake.settings.dateFrom.
fake.settings.dateFrom = '2026-10-16'; fake.settings.dateTo = '2026-10-14';
// Wait for (view as any).updateCount.
await (view as any).updateCount();
// Call assert.ok with view.contentEl.textContent?.includes(…).
assert.ok(view.contentEl.textContent?.includes('From must be on or before Through'));
// Call assert.ok with [...view.contentEl.querySelectorAll('button')].find(b => b.textC….
assert.ok([...view.contentEl.querySelectorAll('button')].find(b => b.textContent === 'Start quiz')?.disabled);
// Update fake.settings.dateFrom.
fake.settings.dateFrom = fake.settings.dateTo = '';
// Initialize oldCatalog from fake.api.catalog.
const oldCatalog = fake.api.catalog;
// Update fake.api.catalog.
fake.api.catalog = async () => ({count: 0, tags: [], stats: {total: 0}});
// Wait for (view as any).updateCount.
await (view as any).updateCount();
// Call assert.ok with view.contentEl.textContent?.includes('No questions match').
assert.ok(view.contentEl.textContent?.includes('No questions match'));
// Call assert.ok with [...view.contentEl.querySelectorAll('button')].find(b => b.textC….
assert.ok([...view.contentEl.querySelectorAll('button')].find(b => b.textContent === 'Start quiz')?.disabled);
// Update fake.api.catalog.
fake.api.catalog = oldCatalog;
// Wait for (view as any).updateCount.
await (view as any).updateCount();

// Update fake.selectedTags.
fake.selectedTags = ['STRASSE', 'Removed'];
// Update fake.settings.excludeTags.
fake.settings.excludeTags = ['Vanished'];
// Initialize tagSearch from view.contentEl.querySelector<HTMLInputElement>('input[type=search]')!.
const tagSearch = view.contentEl.querySelector<HTMLInputElement>('input[type=search]')!;
// Call tagSearch.focus.
tagSearch.focus();
// Update tagSearch.value.
tagSearch.value = 'N';
// Call tagSearch.dispatchEvent with new Event('input').
tagSearch.dispatchEvent(new Event('input'));
// Initialize tagRefreshRequests from [].
const tagRefreshRequests: any[] = [];
// Update fake.api.catalog.
fake.api.catalog = async (selection: any) => {
  // Append selection to tagRefreshRequests.
  tagRefreshRequests.push(selection);
  // Return the configured fields.
  return {count: 3, tags: ['Straße', 'New'], stats: {due: 3}, selection: {tags: ['Straße'], exclude_tags: []}};
};
// Wait for view.refreshTags.
await view.refreshTags();
// Call assert.equal with document.activeElement.
assert.equal(document.activeElement, tagSearch, 'Background tag refresh leaves the search field focused');
// Call assert.equal with tagSearch.value.
assert.equal(tagSearch.value, 'N');
// Call assert.deepEqual with fake.selectedTags.
assert.deepEqual(fake.selectedTags, ['Straße'], 'Catalog reconciliation uses backend case folding');
// Call assert.deepEqual with fake.settings.excludeTags.
assert.deepEqual(fake.settings.excludeTags, [], 'Vanished exclusions are removed too');
// Call assert.deepEqual with tagRefreshRequests.map(request => request.tags).
assert.deepEqual(tagRefreshRequests.map(request => request.tags), [['STRASSE', 'Removed'], ['Straße']]);
// Call assert.ok with view.contentEl.querySelector('.mq-chips')?.textContent?.includes(…).
assert.ok(view.contentEl.querySelector('button[aria-label="Remove Straße"]'));
// Call assert.equal with view.contentEl.querySelector('[aria-label="include tag options"]….
assert.equal(view.contentEl.querySelector('[aria-label="include tag options"]')?.textContent, 'New');
// Call assert.ok with view.contentEl.textContent?.includes('3 questions available').
assert.ok(view.contentEl.textContent?.includes('3 questions available'));
// Call tagSearch.blur.
tagSearch.blur();
// Update fake.selectedTags.
fake.selectedTags = [];
// Update fake.api.catalog.
fake.api.catalog = oldCatalog;
// Wait for view.refreshTags.
await view.refreshTags();

// Initialize oldHealth from fake.api.health.
const oldHealth = fake.api.health;
// Initialize oldCall from fake.api.call.
const oldCall = fake.api.call;
// Initialize generationChecks from 0.
let generationChecks = 0;
// Initialize retriedGeneration from false.
let retriedGeneration = false;
// Reserve foundPoll for the result.
let foundPoll!: () => void;
// Initialize generationPolled from new Promise<void>(resolve => { foundPoll = resolve; }).
const generationPolled = new Promise<void>(resolve => { foundPoll = resolve; });
// Update fake.api.health.
fake.api.health = async () => ({...await oldHealth(), capabilities: ['note-regeneration-v1']});
// Update fake.api.call.
fake.api.call = async (path: string) => {
  // Take this branch when path === '/sync/retry'.
  if (path === '/sync/retry') { retriedGeneration = true; return {queued: 1}; }
  // Call assert.equal with path.
  assert.equal(path, '/sync/status');
  generationChecks++;
  // Take this branch when generationChecks === 1.
  if (generationChecks === 1) return {pending: 2, failed: 0, ready: 1};
  // Take this branch when generationChecks === 2.
  if (generationChecks === 2) foundPoll();
  // Return the configured fields.
  return {pending: 0, failed: retriedGeneration ? 0 : 1, ready: retriedGeneration ? 3 : 2};
};
// Wait for view.refresh.
await view.refresh();
// Initialize generationPanel from view.contentEl.querySelector('[aria-label="Question generation"]')!.
const generationPanel = view.contentEl.querySelector('[aria-label="Question generation"]')!;
assert.equal(view.contentEl.querySelector('.mq-status')?.nextElementSibling?.querySelector('summary')?.textContent, 'Server, sandbox & Ollama');
const vaultControls = view.contentEl.lastElementChild!;
assert.ok(vaultControls.contains(generationPanel));
assert.equal(vaultControls.querySelector('button')?.textContent, 'Rescan vault');
// Call assert.ok with generationPanel.textContent?.includes('Questions preparing: 2').
assert.ok(generationPanel.textContent?.includes('Questions preparing: 2'));
// Wait for Promise.race with the listed values.
await Promise.race([generationPolled, new Promise<never>((_, reject) => {
  // Call window.setTimeout with () => reject(new Error('Generation status was not polled')).
  window.setTimeout(() => reject(new Error('Generation status was not polled')), 2500);
})]);
await new Promise<void>(resolve => window.setTimeout(resolve, 0));
// Initialize retryGeneration from generationPanel.querySelector('button')!.
const retryGeneration = generationPanel.querySelector('button')!;
// Call assert.equal with retryGeneration.textContent.
assert.equal(retryGeneration.textContent, 'Retry question generation');
// Call retryGeneration.click.
retryGeneration.click();
await new Promise<void>(resolve => window.setTimeout(resolve, 0));
// Call assert.equal with retriedGeneration.
assert.equal(retriedGeneration, true);
// Call assert.ok with generationPanel.textContent?.includes('Ready: 3 · Failed: 0').
assert.ok(generationPanel.textContent?.includes('Ready: 3 · Failed: 0'));
// Call assert.equal with generationChecks.
assert.equal(generationChecks, 3);
// Update fake.api.health.
fake.api.health = oldHealth;
// Update fake.api.call.
fake.api.call = oldCall;
// Wait for view.refresh.
await view.refresh();

// Initialize mc from the configured fields.
const mc: any = {...coding, type: 'multiple-choice', question_id: 'mc1', prompt: 'Which?', direction: 'forward',

  // Supply answers for the enclosing object.
  answers: [{id: 'a', text: 'Alpha'}, {id: 'b', text: 'Beta'}, {id: 'c', text: 'Gamma'}, {id: 'd', text: 'Delta'}],

  // Supply attempts for the enclosing object.
  attempts: [{correct: false, selected_answer_id: 'a'}], completed: false,

  // Supply result for the enclosing object.
  result: {correct: false, completed: false, selected_answer_id: 'a'}};

// Update sidebar.state.
sidebar.state = {...sessionState, quiz_type: 'multiple-choice', question: mc};

// Call (view as any).render.
(view as any).render();
assert.equal(view.contentEl.querySelector('.mq-status')?.nextElementSibling?.querySelector('summary')?.textContent, 'Server, sandbox & Ollama');
assert.equal(view.contentEl.lastElementChild?.querySelector('button')?.textContent, 'Rescan vault');

sidebar.error = 'Connection settings changed. Retry on the current backend.';
fake.api.quiz = async (action: string, body: any) => {
  assert.equal(action, 'resume');
  assert.equal(body.session_id, sidebar.state.session_id);
  return sidebar.state;
};
await view.refresh();
assert.equal(sidebar.error, '');
assert.equal(sidebar.state.question.question_id, 'mc1');

// Call assert.ok with view.contentEl.querySelector(…).
assert.ok(!view.contentEl.querySelector('.mq-generation-settings [aria-label="Multiple Choice model"]'), 'Attempted questions omit model settings');
// Call assert.ok with ![...view.contentEl.querySelectorAll('button')].some(b => b.text….
assert.ok(![...view.contentEl.querySelectorAll('button')].some(b => b.textContent === 'Regenerate question'), 'Attempted questions cannot be regenerated');

// Initialize choices from the listed values.
const choices = [...view.contentEl.querySelectorAll<HTMLButtonElement>('.mq-choices button')];

// Call assert.equal with choices[0].disabled.
assert.equal(choices[0].disabled, true); assert.equal(choices[1].disabled, false);

// Call assert.ok with choices[0].classList.contains('mq-wrong').
assert.ok(choices[0].classList.contains('mq-wrong'));

// Call view.noteChanged.
view.noteChanged(); assert.equal(sidebar.state.question.question_id, 'mc1');

// Update mc.completed.
mc.completed = true; mc.result = {correct: true, completed: true, correct_answer_id: 'b', explanation: 'Beta is correct.'};

// Call (view as any).render.
(view as any).render();

// Call assert.ok with view.contentEl.textContent?.includes('Next question in 5').
assert.ok(view.contentEl.textContent?.includes('Next question in 5'));
// Call assert.ok with view.contentEl.querySelector(…).
assert.ok(!view.contentEl.querySelector('.mq-generation-settings [aria-label="Multiple Choice model"]'), 'Completed questions omit model settings');
// Call assert.ok with view.contentEl.querySelector('.mq-correct')?.textContent?.includes(…).
assert.ok(view.contentEl.querySelector('.mq-correct')?.textContent?.includes('Beta'));

// Call assert.ok with [...view.contentEl.querySelectorAll('button')].some(…).
assert.ok([...view.contentEl.querySelectorAll('button')].some(b => b.textContent === 'Next now'));

// Update fake.api.quiz.
fake.api.quiz = async (action: string) => { calls++; assert.equal(action, 'next'); return {...sessionState, question: null, complete: true}; };

await new Promise(resolve => setTimeout(resolve, 5300));

// Call assert.equal with sidebar.state.complete.
assert.equal(sidebar.state.complete, true, 'Countdown advances automatically');

// Wait for view.onClose.
await view.onClose();

// Call assert.equal with sidebar.state.complete.
assert.equal(sidebar.state.complete, true);

// Process each entry from controllers.values().
for (const c of controllers.values()) c.dispose();

// Call console.log with 'Frontend checks passed: shared sessions, protected multiblank e….
console.log('Frontend checks passed: shared sessions, protected multiblank editor, retries, countdown, filters, radio selection, state retention, syntax tokens, and unchanged Markdown.');



// Every request binds to the current Obsidian vault, never the server default.

// Initialize requests from [].
const requests: any[] = [];

// Update (globalThis as any).__quizRequest.
(globalThis as any).__quizRequest = async (options: any) => {

  // Append options to requests.
  requests.push(options);

  // Initialize value from options.url.endsWith('/vault/connect') ? {vault_id: 'active-vaul….
  const value = options.url.endsWith('/vault/connect') ? {vault_id: 'active-vault', vault_path: 'C:/My Obsidian Vault'}

    : {tags: ['Python']};

  // Return {status: 200, text: JSON.stringify(value)}.
  return {status: 200, text: JSON.stringify(value)};

};

// Initialize client from new QuizClient(() => ({username: 'quiz', backendUrl: 'https://127.0.0.1:8765', time….
const client = new QuizClient(() => ({username: 'quiz', backendUrl: 'https://127.0.0.1:8765', vaultKey: 'local-key', timeoutSeconds: 10}) as never,

  () => 'client-credential', () => 'C:/My Obsidian Vault');

// Wait for Promise.all with [client.tags(), client.tags()].
const pendingTags = client.tags();
client.setEnabled(true);
await Promise.all([pendingTags, client.tags()]);

// Call assert.equal with requests.filter(r => r.url.endsWith('/vault/connect')).length.
assert.equal(requests.filter(r => r.url.endsWith('/vault/connect')).length, 1);

// Call assert.equal with JSON.parse(requests[0].body).vault_path.
assert.equal(JSON.parse(requests[0].body).vault_key, 'local-key');

// Call assert.equal with requests[1].headers['X-Quiz-Vault'].
assert.equal(requests[1].headers['X-Quiz-Vault'], 'active-vault');

// Call client.resetConnection.
client.resetConnection();

// Wait for client.tags.
await client.tags();

// Call assert.equal with requests.filter(r => r.url.endsWith('/vault/connect')).length.
assert.equal(requests.filter(r => r.url.endsWith('/vault/connect')).length, 2);

// Initialize remote from new QuizClient(() => ({username: 'quiz', timeoutSeconds: 10, connectionMode: 'serv….
const remote = new QuizClient(() => ({username: 'quiz', timeoutSeconds: 10, connectionMode: 'server', vaultKey: 'private-id', backendUrl: 'https://quiz.example.test'}) as never, () => 'secret', () => '1957928a-38c7-4ed5-9217-cad9ff8be2d9');
// Update requests.length.
requests.length = 0;
// Wait for remote.tags.
await remote.tags();
// Call assert.deepEqual with JSON.parse(requests[0].body).
assert.deepEqual(JSON.parse(requests[0].body), {vault_key: 'private-id', client_key: '1957928a-38c7-4ed5-9217-cad9ff8be2d9'});
// Call assert.equal with requests[1].headers.Authorization.
assert.equal(requests[1].headers.Authorization, 'Basic ' + Buffer.from('quiz:secret').toString('base64'));
assert.ok(requests.every(request => new URL(request.url).origin === 'https://quiz.example.test'));

// Disconnect prevents every normal API route from reaching the transport.
remote.setEnabled(false);
const beforeDisconnect = requests.length;
await assert.rejects(remote.tags(), /Disconnected/);
await assert.rejects(remote.quiz('start', {}), /Disconnected/);
assert.equal(requests.length, beforeDisconnect);
remote.setEnabled(true);
{
  const plugin: any = new QuizPlugin();
  const saved = new Map<string, string>();
  const routes: string[] = [];
  let paneRefreshes = 0;
  plugin.active = true;
  plugin.settings = {...defaults, connectionMode: 'server', backendUrl: 'https://nas.test:8765', vaultKey: 'study'};
  plugin.vaultPath = () => '/vault';
  plugin.app = {secretStorage: {getSecret: (k: string) => saved.get(k),
    setSecret: (k: string, value: string) => saved.set(k, value)}, workspace: {
      detachLeavesOfType() {},
      getLeavesOfType: () => [{view: {refresh: () => { paneRefreshes++; }}}],
    }};
  (globalThis as any).__quizRequest = async (req: any) => {
    assert.equal(new URL(req.url).origin, 'https://nas.test:8765');
    const route = new URL(req.url).pathname.slice('/api/v1'.length);
    routes.push(route);
    const body = route === '/vault/connect' ? {vault_id: 'lease', vault_path: '/study'}
      : {api_version: 1, ollama: true, sandbox: true, capabilities: ['shared-sessions-v2', 'session-models']};
    return {status: 200, text: JSON.stringify(body)};
  };
  plugin.serverPassword = 'server-login';
  await plugin.connectBackend();
  assert.equal(plugin.connected, true);
  assert.equal(paneRefreshes, 1, 'Connecting refreshes an already open Quiz pane');
  plugin.disconnectBackend();
  await assert.rejects(plugin.api.tags(), /Disconnected/);
  await plugin.testConnection();
  assert.equal(plugin.connected, false);
  await plugin.connectBackend();
  assert.equal(paneRefreshes, 2, 'Reconnecting refreshes tags and questions again');
  plugin.onunload();
  await assert.rejects(plugin.api.tags(), /Disconnected/);
  assert.deepEqual(routes, ['/vault/connect', '/health', '/health', '/vault/connect', '/health']);
  assert.equal(saved.size, 1);
}
{
  const plugin: any = new QuizPlugin();
  plugin.active = true;
  let installs = 0, connections = 0;
  let finish!: () => void;
  (globalThis as any).__installLocal = (progress: (message: string) => void) => {
    installs++;
    progress('Preparing models');
    return new Promise<void>(resolve => { finish = resolve; });
  };
  plugin.attachLocal = () => {};
  plugin.prepareLocalClient = async () => {};
  plugin.api.health = async () => { connections++; return {api_version: 1, ollama: true, sandbox: true}; };
  const first = plugin.initializeLocalBackend();
  assert.equal(plugin.initializeLocalBackend(), first);
  assert.equal(plugin.connectionStatus, 'Preparing models');
  assert.equal(connections, 0);
  finish();
  await first;
  assert.equal(installs, 1);
  assert.equal(plugin.connected, true);
  assert.equal(connections, 1);

  const pending = plugin.initializeLocalBackend();
  plugin.disconnectBackend();
  plugin.settings.connectionMode = 'server';
  finish();
  await pending;
  assert.equal(plugin.connected, false);
  assert.equal(connections, 1);
  await assert.rejects(plugin.initializeLocalBackend(), /Local Docker/);
  plugin.settings.connectionMode = 'local';
  (globalThis as any).__installLocal = async () => { throw new Error('Restart required'); };
  await assert.rejects(plugin.initializeLocalBackend(), /Restart required/);
  assert.equal(plugin.connectionStatus, 'Restart required');
  assert.equal(plugin.initializingLocalBackend, false);
  assert.equal(connections, 1);
  (globalThis as any).__installLocal = async () => {};
  await plugin.initializeLocalBackend();
  assert.equal(plugin.connected, true);
  assert.equal(connections, 2);
}
// A delayed handshake must never use the token or response from a newer server.
const scopedRequests: any[] = [];
// Reserve releaseOldHandshake for the result.
let releaseOldHandshake!: () => void;
// Initialize waitForOldHandshake from new Promise<void>(resolve => { releaseOldHandshake = resolve; }).
const waitForOldHandshake = new Promise<void>(resolve => { releaseOldHandshake = resolve; });
// Initialize address from 'https://old.example.test'.
let address = 'https://old.example.test', scopedToken = 'old-test-token';
// Update (globalThis as any).__quizRequest.
(globalThis as any).__quizRequest = async (request: any) => {
  // Append request to scopedRequests.
  scopedRequests.push(request);
  // Initialize old from request.url.startsWith('https://old.example.test/').
  const old = request.url.startsWith('https://old.example.test/');
  // Take this branch when old && request.url.endsWith('/vault/connect').
  if (old && request.url.endsWith('/vault/connect')) await waitForOldHandshake;
  // Initialize response from request.url.endsWith('/vault/connect') ? {vault_id: old ? 'old-v….
  const response = request.url.endsWith('/vault/connect') ? {vault_id: old ? 'old-vault' : 'new-vault', vault_path: '/study'} : {tags: ['Current']};
  // Return {status: 200, text: JSON.stringify(response)}.
  return {status: 200, text: JSON.stringify(response)};
};
// Initialize scopedClient from new QuizClient(() => ({username: 'quiz', backendUrl: address, connectionMode: 'ser….
const scopedClient = new QuizClient(() => ({username: 'quiz', backendUrl: address, connectionMode: 'server', vaultKey: 'test-vault', timeoutSeconds: 10}) as never,
  () => scopedToken, () => 'C:/Synthetic Vault');
// Initialize obsoleteRequest from assert.rejects(scopedClient.tags(), /Connection settings changed/).
const obsoleteRequest = assert.rejects(scopedClient.tags(), /Connection settings changed/);
// Update address.
address = 'https://new.example.test'; scopedToken = 'new-test-token';
// Call scopedClient.resetConnection.
scopedClient.resetConnection();
// Initialize currentTags from scopedClient.tags().
const currentTags = scopedClient.tags();
// Call releaseOldHandshake.
releaseOldHandshake();
await obsoleteRequest;
// Call assert.deepEqual with await currentTags.
assert.deepEqual(await currentTags, {tags: ['Current']});
// Call assert.equal with scopedRequests.filter(request => request.url.startsWith('https:/….
assert.equal(scopedRequests.filter(request => request.url.startsWith('https://old.example.test/')).length, 1);
// Call assert.equal with scopedRequests.find(request => request.url === 'https://new.exam….
assert.equal(scopedRequests.find(request => request.url === 'https://new.example.test/api/v1/tags').headers['X-Quiz-Vault'], 'new-vault');
// Call assert.ok with scopedRequests.every(…).
assert.ok(scopedRequests.every(request => request.headers.Authorization === ('Basic ' + Buffer.from('quiz:' + (request.url.includes('//old.') ? 'old-test-token' : 'new-test-token')).toString('base64'))));

// Python development reloads discard only the in-memory vault registry. The
// exact pre-dispatch expiration response can reconnect and replay once safely.
const recoveryRequests: any[] = [];
// Initialize expireVault from false.
let expireVault = false;
// Initialize repeatedExpiration from false.
let repeatedExpiration = false;
// Initialize conflict from ''.
let conflict = '';
// Update (globalThis as any).__quizRequest.
(globalThis as any).__quizRequest = async (options: any) => {
  // Append options to recoveryRequests.
  recoveryRequests.push(options);
  // Take this branch when options.url.endsWith('/vault/connect').
  if (options.url.endsWith('/vault/connect')) return {status: 200,
    // Supply text for the enclosing object.
    text: JSON.stringify({vault_id: 'stable-vault', vault_path: 'C:/Vault'})};
  // Take this branch when conflict.
  if (conflict) return {status: 409, text: JSON.stringify({error: conflict})};
  // Take this branch when expireVault || repeatedExpiration.
  if (expireVault || repeatedExpiration) {
    // Update expireVault.
    expireVault = false;
    // Return the configured fields.
    return {status: 409, text: JSON.stringify({error: 'Vault connection expired. Reconnect the plugin.'})};
  }
  // Return the configured fields.
  return {status: 200, text: JSON.stringify(options.url.endsWith('/tags') ? {tags: ['Python']} : sessionState)};
};
// Initialize reconnecting from new QuizClient(() => ({username: 'quiz', connectionMode: 'local', backendUrl: 'htt….
const reconnecting = new QuizClient(() => ({username: 'quiz', connectionMode: 'local', backendUrl: 'https://127.0.0.1:8765', vaultKey: 'local-key', timeoutSeconds: 10}) as never,
  () => 'client-credential', () => '1957928a-38c7-4ed5-9217-cad9ff8be2d9');
// Wait for reconnecting.tags.
await reconnecting.tags();
// Update recoveryRequests.length.
recoveryRequests.length = 0;
// Update expireVault.
expireVault = true;
// Initialize generationBody from the configured fields.
const generationBody = {quiz_type: 'multiple-choice', model: 'test-model', request_id: 'unchanged-request'};
// Initialize recovered from await Promise.all([reconnecting.quiz('start', generationBody), r….
const recovered = await Promise.all([reconnecting.quiz('start', generationBody), reconnecting.quiz('start', generationBody)]);
// Call assert.equal with recovered[0].session_id.
assert.equal(recovered[0].session_id, sessionState.session_id);
// Call assert.equal with recovered[1].session_id.
assert.equal(recovered[1].session_id, sessionState.session_id);
// Initialize generationRequests from recoveryRequests.filter(r => r.url.endsWith('/quiz/start')).
const generationRequests = recoveryRequests.filter(r => r.url.endsWith('/quiz/start'));
// Call assert.equal with generationRequests.length.
assert.equal(generationRequests.length, 2, 'Concurrent callers share the rejected request and single retry');
// Call assert.equal with generationRequests[0].body.
assert.equal(generationRequests[0].body, generationRequests[1].body, 'Reconnect preserves the exact generation payload');
// Call assert.equal with recoveryRequests.filter(r => r.url.endsWith('/vault/connect')).length.
assert.equal(recoveryRequests.filter(r => r.url.endsWith('/vault/connect')).length, 1);
// Call assert.equal with generationRequests[1].headers['X-Quiz-Vault'].
assert.equal(generationRequests[1].headers['X-Quiz-Vault'], 'stable-vault', 'A deterministic vault ID must not cause a pending-request deadlock');

// Update recoveryRequests.length.
recoveryRequests.length = 0;
// Update conflict.
conflict = 'Question already advanced.';
// Wait for assert.rejects with () => reconnecting.quiz('next', {session_id: 's1'}).
await assert.rejects(() => reconnecting.quiz('next', {session_id: 's1'}), /Question already advanced/);
// Call assert.equal with recoveryRequests.filter(r => r.url.endsWith('/quiz/next')).length.
assert.equal(recoveryRequests.filter(r => r.url.endsWith('/quiz/next')).length, 1, 'Other conflicts must never replay a quiz action');
// Update conflict.
conflict = '';
// Wait for reconnecting.tags.
await reconnecting.tags();
// Update recoveryRequests.length.
recoveryRequests.length = 0;
// Update repeatedExpiration.
repeatedExpiration = true;
// Wait for assert.rejects with () => reconnecting.tags().
await assert.rejects(() => reconnecting.tags(), /Vault connection expired/);
// Call assert.equal with recoveryRequests.filter(r => r.url.endsWith('/tags')).length.
assert.equal(recoveryRequests.filter(r => r.url.endsWith('/tags')).length, 2, 'An expired connection retries at most once');
// Call assert.equal with recoveryRequests.filter(r => r.url.endsWith('/vault/connect')).length.
assert.equal(recoveryRequests.filter(r => r.url.endsWith('/vault/connect')).length, 1);
// Call console.log with 'Expired-vault reconnect, concurrent request isolation, unchange….
console.log('Expired-vault reconnect, concurrent request isolation, unchanged payload, and bounded retry checks passed.');

// Initialize insecure from new QuizClient(() => ({username: 'quiz', timeoutSeconds: 10, connectionMode: 'serv….
const insecure = new QuizClient(() => ({username: 'quiz', timeoutSeconds: 10, connectionMode: 'server', backendUrl: 'http://remote.example.test'}) as never, () => 'secret');
// Wait for assert.rejects with () => insecure.tags().
await assert.rejects(() => insecure.tags(), /HTTPS/);
// Initialize unauthenticated from new QuizClient(() => ({username: 'quiz', timeoutSeconds: 10, connectionMode: 'serv….
const unauthenticated = new QuizClient(() => ({username: 'quiz', timeoutSeconds: 10, connectionMode: 'server', backendUrl: 'https://quiz.example.test'}) as never);
// Wait for assert.rejects with () => unauthenticated.tags().
await assert.rejects(() => unauthenticated.tags(), /username and password/);
// Initialize {backendIsOlder} from await import('../src/backend/version').

console.log('Vault connection and request isolation checks passed.');


// Initialize {renderCoding} from await import('../src/views/questionRenderers').
const {renderCoding} = await import('../src/views/questionRenderers');
// Call assert.equal with normalizeCode('text = """a \u2028 b\u2029c"""\r\n').
assert.equal(normalizeCode('text = """a  \u2028 b\u2029c"""\r\n'), 'text = """a\n b\nc"""');
// Initialize inputHost from document.createElement('div').
const inputHost = document.createElement('div'); document.body.append(inputHost);
// Initialize inputCalls from [].
const inputCalls: any[] = [];
// Initialize inputController from the configured fields.
const inputController: any = {busy: false, state: {question: {...coding, needs_input: true, stdin_text: ''}},
  // Supply draft for the enclosing object.
  draft: () => {}, answer: () => {}, perform: async (action: string, payload: unknown) => { inputCalls.push({action, payload}); }};
// Initialize inputDispose from renderCoding(inputHost, inputController).
const inputDispose = renderCoding(inputHost, inputController);
const runInput = [...inputHost.querySelectorAll('button')].find(b => b.textContent === 'Run answer')!;
assert.equal(runInput.disabled, false);
runInput.click();
assert.equal(inputCalls[0].action, 'terminal');
// Initialize difficultySelect from inputHost.querySelector<HTMLSelectElement>('[aria-label="Coding ….
const difficultySelect = inputHost.querySelector<HTMLSelectElement>('[aria-label="Coding difficulty"]')!;
// Update difficultySelect.value.
difficultySelect.value = 'hard'; difficultySelect.dispatchEvent(new Event('change'));
// Call assert.deepEqual with inputCalls.
assert.deepEqual(inputCalls[1], {action: 'difficulty', payload: {difficulty: 'hard'}});
inputController.state.question.terminal = {waiting: true, sequence: 2, text: 'Enter number'};
const promptHost = document.createElement('div');
const disposePrompt = renderCoding(promptHost, inputController);
promptHost.querySelector('input')!.value = '7';
promptHost.querySelector('form')!.dispatchEvent(new Event('submit'));
assert.deepEqual(inputCalls[2], {action: 'terminal', payload: {line: '7', sequence: 2}});
disposePrompt();
// Call inputDispose.
inputDispose(); inputHost.remove();
// Call console.log with 'In-question program input and difficulty controls passed.'.
console.log('In-question program input and difficulty controls passed.');

// Initialize {renderModelPicker} from await import('../src/settings/modelPicker').
const {renderModelPicker, renderRegeneration} = await import('../src/settings/modelPicker');
// Initialize modelHost from document.createElement('div').
const modelHost = document.createElement('div');
// Initialize modelCalls from [].
const modelCalls: any[] = [];
// Initialize modelPlugin from the configured fields.
const modelPlugin: any = {settings: {ollamaModel: 'alpha'}, saveSettings: async () => {},
  // Supply api for the enclosing object.
  api: {call: async () => ({models: ['alpha', 'beta', 'beta']})}};
// Initialize modelController from the configured fields.
const modelController: any = {busy: false, state: {question: {type: 'multiple-choice'}},
  // Supply perform for the enclosing object.
  perform: async (action: string, payload: unknown) => { modelCalls.push({action, payload}); }};
// Call renderModelPicker with modelHost.
renderModelPicker(modelHost, modelPlugin);
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize modelSelect from modelHost.querySelector<HTMLSelectElement>('[aria-label="Multipl….
const modelSelect = modelHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!;
// Call assert.deepEqual with [...modelSelect.options].map(option => option.value).
assert.deepEqual([...modelSelect.options].map(option => option.value),
  ['alpha', 'beta', 'qwen2.5:1.5b', 'qwen2.5:3b', 'qwen2.5:7b']);
assert.equal(modelSelect.options[0].textContent, 'alpha · Installed');
assert.equal(modelSelect.options[2].textContent, 'qwen2.5:1.5b · Not installed');
const selectedDownload = modelHost.querySelector<HTMLButtonElement>('[aria-label="Download selected model"]')!;
for (const mode of ['local', 'server'] as const) {
  const dockerHost = document.createElement('div'); document.body.append(dockerHost);
  let ready = false;
  const calls: string[] = [];
  renderModelPicker(dockerHost, {settings: {connectionMode: mode, ollamaModel: 'qwen2.5:3b'},
    saveSettings: async () => {}, api: {call: async (path: string, body?: {model: string}) => {
      calls.push(path);
      if (!ready) throw new Error('Connecting');
      if (path === '/models') return {models: ['qwen2.5:3b']};
      if (path === '/models/pull') return {download_id: 'job', model: body!.model, status: 'downloading',
        message: 'Downloading', completed: 0, total: 100};
      throw new Error('Unexpected request');
    }}} as any);
  await new Promise(resolve => setTimeout(resolve, 0));
  ready = true;
  dockerHost.dispatchEvent(new Event('mq-backend-connected'));
  await new Promise(resolve => setTimeout(resolve, 0));
  const dockerSelect = dockerHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!;
  assert.equal(dockerSelect.selectedOptions[0].textContent, 'qwen2.5:3b · Installed', `${mode} lists installed models`);
  dockerSelect.value = 'qwen2.5:7b'; dockerSelect.dispatchEvent(new Event('change'));
  dockerHost.querySelector<HTMLButtonElement>('[aria-label="Download selected model"]')!.click();
  await new Promise(resolve => setTimeout(resolve, 0));
  assert.ok(calls.includes('/models/pull'), `${mode} starts a model download`);
  dockerHost.remove();
}
modelSelect.value = 'qwen2.5:1.5b'; modelSelect.dispatchEvent(new Event('change'));
assert.equal(selectedDownload.hidden, false);
assert.equal(modelPlugin.settings.quizModels, undefined, 'Unavailable models are not saved as a selection');
assert.equal(selectedDownload.disabled, false);
// Initialize generationSection from modelHost.querySelector<HTMLDetailsElement>('.mq-generation-sett….
const generationSection = modelHost.querySelector<HTMLDetailsElement>('.mq-generation-settings')!;
// Call assert.equal with generationSection.open.
assert.equal(generationSection.open, false, 'Generation settings start collapsed');
// Call assert.ok with generationSection.querySelector('[aria-label="Generation source"]').
assert.equal(generationSection.querySelector('[aria-label="Generation source"]'), null);
// Call assert.ok with generationSection.querySelector(…).
assert.ok(generationSection.querySelector('[aria-label="Multiple Choice model"]'));
// Update generationSection.open.
generationSection.open = true; generationSection.dispatchEvent(new Event('toggle'));
// Call assert.equal with modelPlugin.settings.collapsed['generation-multiple-choice'].
assert.equal(modelPlugin.settings.collapsed['generation-multiple-choice'], false);
// Update modelSelect.value.
modelSelect.value = 'beta'; modelSelect.dispatchEvent(new Event('change'));
// Call assert.equal with modelPlugin.settings.quizModels['multiple-choice'].
assert.equal(modelPlugin.settings.quizModels['multiple-choice'], 'beta');
assert.equal(selectedDownload.hidden, true);
// Call assert.equal with modelPlugin.settings.ollamaModel.
assert.equal(modelPlugin.settings.ollamaModel, 'alpha');
const directDownloadHost = document.createElement('div'); document.body.append(directDownloadHost);
const directDownloadCalls: Array<{path: string; body?: unknown}> = [];
renderModelPicker(directDownloadHost, {...modelPlugin, settings: {ollamaModel: 'alpha'}, api: {
  call: async (path: string, body?: unknown) => {
    directDownloadCalls.push({path, body});
    if (path === '/models') return {models: ['alpha']};
    return new Promise(() => {});
  }
}} as any);
await new Promise(resolve => setTimeout(resolve, 0));
const directSelect = directDownloadHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!;
directSelect.value = 'qwen2.5:7b'; directSelect.dispatchEvent(new Event('change'));
directDownloadHost.querySelector<HTMLButtonElement>('[aria-label="Download selected model"]')!.click();
await new Promise(resolve => setTimeout(resolve, 0));
assert.ok(directDownloadHost.querySelector<HTMLDetailsElement>('.mq-model-download')!.open);
assert.deepEqual(directDownloadCalls.at(-1), {path: '/models/pull', body: {model: 'qwen2.5:7b'}});
directDownloadHost.remove();
// Call [...modelHost.querySelectorAll('button')].find(b => b.textConten….
const questionHost = document.createElement('div');
renderRegeneration(questionHost, modelController);
assert.equal(questionHost.querySelector('select'), null);
questionHost.querySelector('button')!.click();
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.deepEqual with modelCalls.
assert.deepEqual(modelCalls, [{action: 'regenerate', payload: undefined}]);
// Initialize rememberedHost from document.createElement('div').
const rememberedHost = document.createElement('div');
// Call renderModelPicker with rememberedHost.
renderModelPicker(rememberedHost, modelPlugin);
// Call assert.equal with rememberedHost.querySelector<HTMLDetailsElement>('details')!.open.
assert.equal(rememberedHost.querySelector<HTMLDetailsElement>('details')!.open, true, 'Expansion survives rerender');
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize offlineMultipleChoiceHost from document.createElement('div').
const offlineMultipleChoiceHost = document.createElement('div');
// Update modelPlugin.api.call.
modelPlugin.api.call = async () => { throw new Error('Ollama offline'); };
// Call renderModelPicker with offlineMultipleChoiceHost.
renderModelPicker(offlineMultipleChoiceHost, modelPlugin);
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize offlineSelect from offlineMultipleChoiceHost.querySelector<HTMLSelectElement>('[ari….
const offlineSelect = offlineMultipleChoiceHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!;
// Call assert.equal with offlineSelect.value.
assert.equal(offlineSelect.disabled, true);
assert.equal(offlineSelect.value, '');
assert.ok(offlineMultipleChoiceHost.textContent!.includes('Could not load Ollama models'));
assert.equal(offlineMultipleChoiceHost.querySelector('[aria-label="Ollama model name"]'), null);
modelPlugin.api.call = async () => ({models: ['alpha']});
[...offlineMultipleChoiceHost.querySelectorAll('button')].find(b => b.textContent === 'Refresh models')!.click();
await new Promise(resolve => setTimeout(resolve, 0));
assert.deepEqual([...offlineSelect.options].filter(option => !option.disabled).map(option => option.value),
  ['alpha', 'beta', 'qwen2.5:1.5b', 'qwen2.5:3b', 'qwen2.5:7b']);
assert.equal(offlineSelect.value, 'beta');
assert.equal(offlineMultipleChoiceHost.querySelector<HTMLButtonElement>('[aria-label="Download selected model"]')!.hidden, false);
assert.equal(modelPlugin.settings.quizModels['multiple-choice'], 'beta', 'Opening Settings preserves an unavailable saved preference');

const menuRequests: any[] = [];
// Initialize menuPlugin from the configured fields.
const menuPlugin: any = {...modelPlugin, ensureInitialized: async () => {}, settings: {...modelPlugin.settings, sessionIds: {}},
  // Supply api for the enclosing object.
  api: {quiz: async (action: string, payload: any) => { menuRequests.push({action, payload}); return structuredClone(sessionState); }}};
// Initialize menuSession from new SessionController(menuPlugin, 'model-menu').
const menuSession = new SessionController(menuPlugin, 'model-menu');
// Wait for menuSession.start with {quiz_type: 'multiple-choice'} as never.
await menuSession.start({quiz_type: 'multiple-choice'} as never);
// Call assert.equal with menuRequests[0].payload.model.
assert.equal(menuRequests[0].payload.model, 'beta', 'Starting a quiz uses the model selected in the menu');
menuPlugin.settings.codingOptions = {rank_blanks: true, identifiers: false, intensity: 'light',
  min_blanks: 1, max_blanks: 2, pool_size: 4, retry_limit: 1};
menuPlugin.settings.codingModelVariations = false;
menuPlugin.settings.pythonImports = 'from math import floor';
for (const selection of [{quiz_type: 'coding'}, {quiz_type: 'coding', code_hash: 'sample', source_file: 'lesson.md'}]) {
  await menuSession.start(selection as never);
  const sent = menuRequests[menuRequests.length - 1].payload;
  assert.equal(sent.coding_model, false);
  assert.equal(sent.coding_options.rank_blanks, true);
  assert.deepEqual(sent.coding_options, menuPlugin.settings.codingOptions);
  assert.equal(sent.python_imports, 'from math import floor');
}
// Call menuSession.dispose.
menuSession.dispose();

// Initialize emptyHost from document.createElement('div').
const emptyHost = document.createElement('div');
// Initialize emptyPlugin from the configured fields.
const emptyPlugin: any = {...modelPlugin, settings: {}, api: {call: async () => ({models: []})}};
// Call renderModelPicker with emptyHost.
renderModelPicker(emptyHost, emptyPlugin);
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize emptySelect from emptyHost.querySelector<HTMLSelectElement>('[aria-label="Multipl….
const emptySelect = emptyHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!;
// Call assert.equal with emptySelect.disabled.
assert.equal(emptySelect.disabled, false);
assert.equal([...emptySelect.options].filter(option => !option.disabled).length, 3);
assert.ok(emptyHost.textContent!.includes('No installed models'));

let finishModels: (value: unknown) => void = () => {};
// Initialize switchingHost from document.createElement('div').
const switchingHost = document.createElement('div');
// Initialize switchingPlugin from the configured fields.
const switchingPlugin: any = {...modelPlugin, settings: {ollamaModel: 'alpha', apiModels: ['test-model']},
  // Supply api for the enclosing object.
  api: {call: async () => new Promise(resolve => { finishModels = resolve; })}};
// Call renderModelPicker with switchingHost.
renderModelPicker(switchingHost, switchingPlugin);
// Initialize sourceSelect from switchingHost.querySelector<HTMLSelectElement>('[aria-label="Gen….
const sourceSelect = switchingHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!;
// Update sourceSelect.value.
sourceSelect.value = 'api::test-model'; sourceSelect.dispatchEvent(new Event('change'));
// Call finishModels with {models: ['stale-model']}.
finishModels({models: ['stale-model']});
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.equal with switchingHost.querySelector('[aria-label="Multiple Choice model"….
assert.equal(switchingHost.querySelector('[aria-label="Multiple Choice model"]')!.parentElement!.hidden, false);
// Call assert.ok with switchingHost.textContent!.includes('API selected.').
assert.equal(sourceSelect.value, 'api::test-model');
// Call assert.equal with [...switchingHost.querySelectorAll('button')].find(b => b.textCo….
assert.equal(switchingHost.querySelector('.mq-model-download')?.hasAttribute('hidden'), true);
// Update switchingPlugin.api.call.
switchingPlugin.api.call = async () => ({models: ['alpha', 'gamma']});
// Update sourceSelect.value.
sourceSelect.value = 'stale-model'; sourceSelect.dispatchEvent(new Event('change'));
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.equal with switchingHost.querySelector('[aria-label="Multiple Choice model"….
assert.equal(switchingHost.querySelector('[aria-label="Multiple Choice model"]')!.parentElement!.hidden, false);
// Call assert.equal with switchingHost.querySelector<HTMLSelectElement>('[aria-label="Mul….
assert.equal(switchingHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!.value, 'stale-model');

// Initialize offlineHost from document.createElement('div').
const offlineHost = document.createElement('div');
// Update modelPlugin.api.call.
modelPlugin.api.call = async () => { throw new Error('Ollama offline'); };
// Update modelController.state.question.type.
modelController.state.question.type = 'coding';
// Call renderModelPicker with offlineHost.
renderRegeneration(offlineHost, modelController);
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.equal with [...offlineHost.querySelectorAll('button')].find(b => b.textCont….
assert.equal([...offlineHost.querySelectorAll('button')].find(b => b.textContent === 'Regenerate question')!.disabled, false);
// Call console.log with 'Collapsible generation settings, menu model selection, manual/o….
console.log('Settings-only model selection, installed-model filtering, offline recovery, provider switching, and question regeneration checks passed.');

// Initialize {modelFor, setModelFor} from await import('../src/settings/modelPicker').
const {modelFor, setModelFor} = await import('../src/settings/modelPicker');
// Call assert.equal with modelFor(modelPlugin.settings, 'coding').
assert.equal(modelFor(modelPlugin.settings, 'coding'), 'alpha', 'Old shared preference seeds untouched types');
// Call setModelFor with modelPlugin.settings.
setModelFor(modelPlugin.settings, 'coding', 'code-model');
// Call assert.equal with modelFor(modelPlugin.settings, 'multiple-choice').
assert.equal(modelFor(modelPlugin.settings, 'multiple-choice'), 'beta');
// Call assert.equal with modelFor(modelPlugin.settings, 'coding').
assert.equal(modelFor(modelPlugin.settings, 'coding'), 'code-model');
// Initialize persistedModels from JSON.parse(JSON.stringify(modelPlugin.settings)).
const persistedModels = JSON.parse(JSON.stringify(modelPlugin.settings));
// Call assert.equal with modelFor(persistedModels, 'coding').
assert.equal(modelFor(persistedModels, 'coding'), 'code-model');
// Inline coding must use its actual question type even when sidebar is MC.
modelPlugin.settings.quizType = 'multiple-choice';
// Update modelPlugin.api.call.
modelPlugin.api.call = async () => ({models: ['beta', 'code-model']});
// Initialize separateHost from document.createElement('div').
const separateHost = document.createElement('div');
// Call renderModelPicker with separateHost.
renderModelPicker(separateHost, modelPlugin, 'coding');
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.equal with separateHost.querySelector('select')!.value.
assert.deepEqual(Array.from(separateHost.querySelector<HTMLSelectElement>('[aria-label="Coding model version"]')!.options, option => option.value),
  ['', 'qwen2.5-coder:1.5b', 'qwen2.5-coder:3b', 'qwen2.5-coder:7b']);
assert.equal(separateHost.querySelector('select')!.value, 'code-model');
// Call assert.equal with separateHost.querySelector('select')!.getAttribute('aria-label').
assert.equal(separateHost.querySelector('select')!.getAttribute('aria-label'), 'Coding model');
// Call console.log with 'Separate model preferences, legacy migration, persistence, and ….
console.log('Separate model preferences, legacy migration, persistence, and inline type isolation passed.');

// Initialize {renderLibrarySettings} from await import('../src/settings/librarySettings').
const {renderLibrarySettings} = await import('../src/settings/librarySettings');
// Initialize libraryHost from document.createElement('div').
const libraryHost = document.createElement('div');
// Initialize libraryCalls from [].
const libraryCalls: any[] = [];
// Initialize libraryPlugin from the configured fields.
const libraryPlugin: any = {settings: {pythonImports: ''}, saveSettings: async () => {}, api: {
  // Supply call for the enclosing object.
  call: async (path: string, body?: any) => { libraryCalls.push({path, body}); return {packages: body?.packages ?? 'numpy'}; }
}};
// Call renderLibrarySettings with libraryHost.
renderLibrarySettings(libraryHost, libraryPlugin);
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize searchLibraries from libraryHost.querySelector<HTMLInputElement>('[aria-label="Search….
const searchLibraries = libraryHost.querySelector<HTMLInputElement>('[aria-label="Search Python libraries"]')!;
// Call assert.equal with libraryHost.querySelector<HTMLInputElement>('[aria-label="Enable….
assert.equal(libraryHost.querySelector<HTMLInputElement>('[aria-label="Enable numpy"]')!.checked, true);
// Update searchLibraries.value.
searchLibraries.value = 'pandas'; searchLibraries.dispatchEvent(new Event('input'));
// Call assert.equal with libraryHost.querySelectorAll('.mq-library-row').length.
assert.equal(libraryHost.querySelectorAll('.mq-library-row').length, 1);
// Call libraryHost.querySelector<HTMLButtonElement>('[aria-label="Add p….
libraryHost.querySelector<HTMLButtonElement>('[aria-label="Add pandas"]')!.click();
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.deepEqual with libraryCalls.at(-1).
assert.deepEqual(libraryCalls.at(-1), {path: '/libraries', body: {packages: 'numpy pandas'}});
// Call libraryHost.querySelector<HTMLInputElement>('[aria-label="Enable… with new Event('change').
libraryHost.querySelector<HTMLInputElement>('[aria-label="Enable pandas"]')!.dispatchEvent(new Event('change'));
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.deepEqual with libraryPlugin.settings.disabledLibraries.
assert.deepEqual(libraryPlugin.settings.disabledLibraries, ['pandas']);
// Call assert.equal with libraryCalls.at(-1).body.packages.
assert.equal(libraryCalls.at(-1).body.packages, 'numpy');
// Call libraryHost.querySelector<HTMLButtonElement>('[aria-label="Remov….
libraryHost.querySelector<HTMLButtonElement>('[aria-label="Remove pandas"]')!.click();
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.deepEqual with libraryPlugin.settings.disabledLibraries.
assert.deepEqual(libraryPlugin.settings.disabledLibraries, []);
// Update searchLibraries.value.
searchLibraries.value = 'custom-package==1.0'; searchLibraries.dispatchEvent(new Event('input'));
// Call [...libraryHost.querySelectorAll('button')].find(b => b.textCont….
[...libraryHost.querySelectorAll('button')].find(b => b.textContent === 'Add library')!.click();
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.equal with libraryCalls.at(-1).body.packages.
assert.equal(libraryCalls.at(-1).body.packages, 'numpy custom-package==1.0');
// Update libraryPlugin.api.call.
libraryPlugin.api.call = async () => { throw new Error('Installation failed'); };
// Update searchLibraries.value.
searchLibraries.value = 'numpy'; searchLibraries.dispatchEvent(new Event('input'));
// Call libraryHost.querySelector<HTMLInputElement>('[aria-label="Enable… with new Event('change').
libraryHost.querySelector<HTMLInputElement>('[aria-label="Enable numpy"]')!.dispatchEvent(new Event('change'));
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.equal with libraryHost.querySelector<HTMLInputElement>('[aria-label="Enable….
assert.equal(libraryHost.querySelector<HTMLInputElement>('[aria-label="Enable numpy"]')!.checked, true);
// Call assert.ok with libraryHost.textContent!.includes('Installation failed').
assert.ok(libraryHost.textContent!.includes('Installation failed'));
// Initialize importsField from libraryHost.querySelector<HTMLTextAreaElement>('[aria-label="Add….
const importsField = libraryHost.querySelector<HTMLTextAreaElement>('[aria-label="Additional Python imports"]')!;
// Update importsField.value.
importsField.value = 'import numpy as np'; importsField.dispatchEvent(new Event('input'));
// Call assert.equal with libraryPlugin.settings.pythonImports.
assert.equal(libraryPlugin.settings.pythonImports, 'import numpy as np');
// Call console.log with 'Python package installation and optional import controls passed.'.
console.log('Python package installation and optional import controls passed.');

// Initialize errorHost from document.createElement('div').
const errorHost = document.createElement('div'); document.body.append(errorHost);
// Initialize errorController from new SessionController(fake, 'error-practice').
const errorController = new SessionController(fake, 'error-practice');
// Update errorController.state.
errorController.state = {...structuredClone(sessionState), question: null, preparation_error: 'Generation failed'};
// Initialize skipAction from ''.
let skipAction = '';
// Update errorController.perform.
errorController.perform = async (action: string) => { skipAction = action; };
// Initialize errorPlugin from {...fake, session: () => errorController}.
const errorPlugin: any = {...fake, session: () => errorController};
// Initialize errorDispose from mountPractice(errorPlugin, errorHost, 'note.md', blocks[0]).
const errorDispose = mountPractice(errorPlugin, errorHost, 'note.md', blocks[0]);
await new Promise(resolve => setTimeout(resolve, 30));
// Initialize errorSkip from [...errorHost.querySelectorAll('button')].find(b => b.textConten….
const errorSkip = [...errorHost.querySelectorAll('button')].find(b => b.textContent === 'Skip question')!;
// Call assert.ok with errorSkip.
assert.ok(errorSkip); assert.equal(errorSkip.disabled, false);
// Call errorSkip.click.
errorSkip.click(); assert.equal(skipAction, 'skip');
// Call assert.ok with [...errorHost.querySelectorAll('button')].some(…).
assert.ok([...errorHost.querySelectorAll('button')].some(b => b.textContent === 'Retry question'));
let regenerationFilters: any;
errorController.start = async filters => { regenerationFilters = filters; };
const startPractice = [...errorHost.querySelectorAll('button')].find(b => b.textContent === 'Start practice')!;
const regenerateCode = startPractice.nextElementSibling as HTMLButtonElement;
assert.equal(regenerateCode.textContent, 'Regenerate code');
regenerateCode.click();
await new Promise(resolve => setTimeout(resolve, 0));
assert.equal(regenerationFilters.regenerate_code, true);
assert.deepEqual(regenerationFilters.tags, []);
assert.deepEqual(regenerationFilters.exclude_tags, []);
const missingModelHost = document.createElement('div'); document.body.append(missingModelHost);
let missingModelStarts = 0;
const missingModelPlugin: any = {...fake, settings: {...fake.settings, ollamaModel: 'qwen2.5-coder:3b',
  codingModelVariations: true}, api: {call: async () => ({models: []})},
  session: () => ({start: async () => { missingModelStarts++; }, subscribe: () => () => {}, state: null})};
const disposeMissingModel = mountPractice(missingModelPlugin, missingModelHost, 'note.md', blocks[0]);
await new Promise(resolve => setTimeout(resolve, 0));
[...missingModelHost.querySelectorAll('button')].find(b => b.textContent === 'Start practice')!.click();
await new Promise(resolve => setTimeout(resolve, 0));
assert.equal(missingModelStarts, 0, 'Missing coding models block model dependent practice');
assert.ok(missingModelHost.textContent!.includes('is not installed'));
disposeMissingModel();
// Call errorDispose.
errorDispose();
// Call console.log with 'Failed question exposes Skip and Retry without a rendered question.'.
console.log('Failed question exposes Skip and Retry without a rendered question.');

// Initialize recoveryCalls from [].
const recoveryCalls: any[] = [];
// Initialize recoveryPlugin from the configured fields.
const recoveryPlugin: any = {...fake, api: {quiz: async (action: string, payload: any) => {
  // Append {action, payload} to recoveryCalls.
  recoveryCalls.push({action, payload});
  // Take this branch when action === 'next'.
  if (action === 'next') throw new Error('Source Python syntax error: invalid character');
  // Take this branch when action === 'resume'.
  if (action === 'resume') return {...structuredClone(sessionState), question: null, index: 1, total: 3, complete: true};
  // Return the configured fields.
  return {...structuredClone(sessionState), question: {...coding, question_id: 'third'}, index: 2, total: 3};
}}};
// Initialize recovery from new SessionController(recoveryPlugin, 'recovery').
const recovery = new SessionController(recoveryPlugin, 'recovery');
// Update recovery.state.
recovery.state = {...structuredClone(sessionState), total: 3};
// Wait for recovery.perform with 'next'.
await recovery.perform('next');
// Call assert.equal with recovery.state!.index.
assert.equal(recovery.state!.index, 1);
// Call assert.equal with recovery.state!.complete.
assert.equal(recovery.state!.complete, false);
// Wait for recovery.perform with 'skip'.
await recovery.perform('skip');
// Call assert.equal with recoveryCalls.at(-1).payload.index.
assert.equal(recoveryCalls.at(-1).payload.index, 1);
// Call assert.equal with recoveryCalls.at(-1).payload.question_id.
assert.equal(recoveryCalls.at(-1).payload.question_id, undefined);
// Call assert.equal with recovery.state!.question!.question_id.
assert.equal(recovery.state!.question!.question_id, 'third');
// Call console.log with 'Skipping after failed advance uses the failed second position a….
console.log('Skipping after failed advance uses the failed second position and reaches question three.');

// Initialize {renderApiSettings, renderResetControls} from await import('../src/settings/serviceSettings').
const {renderApiSettings, renderResetControls} = await import('../src/settings/serviceSettings');
// Initialize apiHost from document.createElement('div').
const apiHost = document.createElement('div');
// Initialize apiPlugin from the configured fields.
const apiPlugin: any = {ensureInitialized: async () => {}, settings: {generationProvider: 'api', apiUrl: 'https://provider.test/v1', apiModel: 'test-model', apiModels: ['test-model'], quizType: 'multiple-choice', sessionIds: {}, ollamaModel: 'alpha'}, generationApiKey: '', saveSettings: async () => {}};
// Call renderApiSettings with apiHost.
renderApiSettings(apiHost, apiPlugin);
renderModelPicker(apiHost, apiPlugin, 'coding');
const nameInput = apiHost.querySelector<HTMLInputElement>('.mq-api-settings input[maxlength="200"]')!;
nameInput.value = 'custom-model';
nameInput.dispatchEvent(new Event('input'));
[...apiHost.querySelectorAll('button')].find(button => button.textContent === 'Add API model')!.click();
const codingPicker = apiHost.querySelector<HTMLSelectElement>('[aria-label="Coding model"]')!;
codingPicker.value = 'api::custom-model';
codingPicker.dispatchEvent(new Event('change'));
assert.equal(apiPlugin.settings.codingApiModel, 'custom-model');
assert.equal(apiPlugin.settings.apiModel, 'test-model');
apiHost.querySelector<HTMLButtonElement>('[aria-label="Remove custom-model"]')!.click();
assert.deepEqual(apiPlugin.settings.apiModels, ['test-model']);
assert.equal(apiPlugin.settings.codingApiModel, undefined);
assert.ok(![...codingPicker.options].some(option => option.value === 'api::custom-model'));
// Initialize apiKeyInput from apiHost.querySelector<HTMLInputElement>('[aria-label="API key"]')!.
const apiKeyInput = apiHost.querySelector<HTMLInputElement>('[aria-label="API key"]')!;
// Call assert.equal with apiKeyInput.type.
assert.equal(apiKeyInput.type, 'password');
// Update apiKeyInput.value.
apiKeyInput.value = 'test-secret'; apiKeyInput.dispatchEvent(new Event('input'));
// Call assert.equal with apiPlugin.generationApiKey.
assert.equal(apiPlugin.generationApiKey, 'test-secret');
// Call assert.ok with !JSON.stringify(apiPlugin.settings).includes('test-secret').
assert.ok(!JSON.stringify(apiPlugin.settings).includes('test-secret'));
// Initialize apiRequests from [].
const apiRequests: any[] = [];
// Update apiPlugin.api.
apiPlugin.api = {quiz: async (action: string, body: any) => { apiRequests.push(body); return structuredClone(sessionState); }, call: async () => { throw new Error('Ollama offline'); }};
// Initialize apiSession from new SessionController(apiPlugin, 'api-test').
const apiSession = new SessionController(apiPlugin, 'api-test');
// Wait for apiSession.perform with 'start'.
await apiSession.perform('start', {quiz_type: 'multiple-choice'});
// Call assert.equal with apiRequests[0].provider.
assert.equal(apiRequests[0].provider, 'api');
// Call assert.equal with apiRequests[0].api_key.
assert.equal(apiRequests[0].api_key, 'test-secret');
// Wait for apiSession.perform with 'next'.
await apiSession.perform('next');
// Call assert.equal with apiRequests[1].api_key.
assert.equal(apiRequests[1].api_key, 'test-secret');
// Call assert.equal with apiRequests[1].provider.
assert.equal(apiRequests[1].provider, undefined);
// Initialize apiPicker from document.createElement('div').
const apiPicker = document.createElement('div');
// Call renderModelPicker with apiPicker.
renderRegeneration(apiPicker, apiSession);
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.equal with [...apiPicker.querySelectorAll('button')].find(b => b.textConten….
assert.equal([...apiPicker.querySelectorAll('button')].find(b => b.textContent === 'Regenerate question')!.disabled, false);
// Call [...apiHost.querySelectorAll('button')].find(b => b.textContent ….
[...apiHost.querySelectorAll('button')].find(b => b.textContent === 'Clear API key')!.click();
// Call assert.equal with apiPlugin.generationApiKey.
assert.equal(apiPlugin.generationApiKey, '');
// Initialize resetHost from document.createElement('div').
const resetHost = document.createElement('div');
// Initialize resets from [].
const resets: string[] = [];
// Update apiPlugin.resetServer.
apiPlugin.resetServer = async () => { resets.push('server'); };
// Update apiPlugin.api.call.
apiPlugin.api.call = async (_: string, body: any) => { resets.push(body.target); return {message: 'Reset complete'}; };
// Call renderResetControls with resetHost.
renderResetControls(resetHost, apiPlugin);
// Process each entry from resetHost.querySelectorAll('button').
for (const button of resetHost.querySelectorAll('button')) { button.click(); await new Promise(resolve => setTimeout(resolve, 0)); }
// Call assert.deepEqual with resets.
assert.deepEqual(resets, ['server', 'sandbox', 'ollama']);
// Call console.log with 'API controls, in-memory key, offline API regeneration, session ….
console.log('API controls, in-memory key, offline API regeneration, session credentials, and reset buttons passed.');

// Both quiz surfaces use the same recovery controls, including busy-state rules.
const {renderSessionError} = await import('../src/views/questionRenderers');
// Initialize sharedErrorHost from document.createElement('div').
const sharedErrorHost = document.createElement('div');
// Initialize sharedActions from [].
const sharedActions: string[] = [];
// Initialize sharedController from new SessionController(fake, 'shared-errors').
const sharedController = new SessionController(fake, 'shared-errors');
// Update sharedController.state.
sharedController.state = {...structuredClone(sessionState), question: null, preparation_error: 'Cannot prepare question'};
// Update sharedController.perform.
sharedController.perform = async action => { sharedActions.push(action); };
// Call assert.equal with renderSessionError(sharedErrorHost, sharedController).
assert.equal(renderSessionError(sharedErrorHost, sharedController), 'Cannot prepare question');
// Call assert.equal with sharedErrorHost.querySelectorAll('[role=alert]').length.
assert.equal(sharedErrorHost.querySelectorAll('[role=alert]').length, 1);
// Process each entry from sharedErrorHost.querySelectorAll('button').
for (const button of sharedErrorHost.querySelectorAll('button')) button.click();
// Call assert.deepEqual with sharedActions.
assert.deepEqual(sharedActions, ['skip', 'retry']);
// Clear the contents of sharedErrorHost.
sharedErrorHost.empty(); sharedController.busy = true;
// Call renderSessionError with sharedErrorHost.
renderSessionError(sharedErrorHost, sharedController);
// Call assert.ok with [...sharedErrorHost.querySelectorAll('button')].every(…).
assert.ok([...sharedErrorHost.querySelectorAll('button')].every(button => button.disabled));
// Clear the contents of sharedErrorHost.
sharedErrorHost.empty(); sharedController.busy = false;
// Call renderSessionError with sharedErrorHost.
renderSessionError(sharedErrorHost, sharedController, '', true);
// Call assert.ok with [...sharedErrorHost.querySelectorAll('button')].every(…).
assert.ok([...sharedErrorHost.querySelectorAll('button')].every(button => button.disabled), 'A connecting sidebar also disables recovery');
// Clear the contents of sharedErrorHost.
sharedErrorHost.empty(); sharedController.busy = false; sharedController.state = null;
// Call renderSessionError with sharedErrorHost.
renderSessionError(sharedErrorHost, sharedController, 'Connection failed');
// Call assert.equal with sharedErrorHost.textContent.
assert.equal(sharedErrorHost.textContent, 'Connection failed');
// Call assert.equal with sharedErrorHost.querySelectorAll('button').length.
assert.equal(sharedErrorHost.querySelectorAll('button').length, 0);
// Call sharedController.dispose.
sharedController.dispose();

// A failed answer retransmits the same request ID; a different answer gets a new ID.
const attemptRequests: Record<string, unknown>[] = [];
// Initialize failAttempt from true.
let failAttempt = true;
// Initialize attemptPlugin from the configured fields.
const attemptPlugin: any = {...fake, api: {quiz: async (_action: string, payload: Record<string, unknown>) => {
  // Append payload to attemptRequests.
  attemptRequests.push(payload);
  // Take this branch when failAttempt.
  if (failAttempt) { failAttempt = false; throw new Error('Connection lost'); }
  // Return structuredClone(sessionState).
  return structuredClone(sessionState);
}}};
// Initialize attemptController from new SessionController(attemptPlugin, 'attempt-retry').
const attemptController = new SessionController(attemptPlugin, 'attempt-retry');
// Update attemptController.state.
attemptController.state = structuredClone(sessionState);
// Wait for attemptController.answer with {answers: {blank_1: '1', blank_2: '1'}}.
await attemptController.answer({answers: {blank_1: '1', blank_2: '1'}});
// Wait for attemptController.answer with {answers: {blank_1: '1', blank_2: '1'}}.
await attemptController.answer({answers: {blank_1: '1', blank_2: '1'}});
// Wait for attemptController.answer with {answers: {blank_1: '2', blank_2: '1'}}.
await attemptController.answer({answers: {blank_1: '2', blank_2: '1'}});
// Call assert.equal with attemptRequests[0].request_id.
assert.equal(attemptRequests[0].request_id, attemptRequests[1].request_id);
// Call assert.notEqual with attemptRequests[1].request_id.
assert.notEqual(attemptRequests[1].request_id, attemptRequests[2].request_id);
// Call attemptController.dispose.
attemptController.dispose();
// Call console.log with 'Shared recovery controls and idempotent answer retry checks passed.'.
console.log('Shared recovery controls and idempotent answer retry checks passed.');

// Model downloads run in the background and select only their own quiz type.
async function waitForModelDownload(condition: () => boolean, message: string) {
  // Initialize deadline from Date.now() + 3000.
  const deadline = Date.now() + 3000;
  // Repeat while !condition() && Date.now() < deadline.
  while (!condition() && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 20));
  // Call assert.ok with condition().
  assert.ok(condition(), message);
}
// Initialize downloadHost from document.createElement('div').
const downloadHost = document.createElement('div'); document.body.append(downloadHost);
// Initialize downloadCalls from [].
const downloadCalls: {path: string; body?: any}[] = [];
// Initialize downloadedModels from ['alpha'].
let downloadedModels = ['alpha'];
// Initialize downloadingModel from the configured fields.
const downloadingModel = {download_id: 'biology-download', model: 'bio-model:latest', status: 'downloading',
  // Supply message for the enclosing object.
  message: 'Downloading model layer', completed: 35, total: 100};
// Initialize downloadPlugin from the configured fields.
const downloadPlugin: any = {settings: {ollamaModel: 'alpha', quizType: 'multiple-choice',
  // Supply quiz models for the enclosing object.
  quizModels: {'multiple-choice': 'alpha', coding: 'code-model'}}, saveSettings: async () => {}, api: {
  // Supply call for the enclosing object.
  call: async (path: string, body?: any) => {
    // Append {path, body} to downloadCalls.
    downloadCalls.push({path, body});
    // Take this branch when path === '/models'.
    if (path === '/models') return {models: downloadedModels};
    // Take this branch when path === '/models/pull'.
    if (path === '/models/pull') return downloadingModel;
    // Take this branch when path === '/models/pull/biology-download'.
    if (path === '/models/pull/biology-download') {
      // Update downloadedModels.
      downloadedModels = ['alpha', 'bio-model:latest'];
      // Return the configured fields.
      return {...downloadingModel, status: 'complete', message: 'Model downloaded.', completed: 100};
    }
    // Report the failure to the caller.
    throw new Error('Unexpected model request');
  }
}};
// Call renderModelPicker with downloadHost.
renderModelPicker(downloadHost, downloadPlugin);
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize downloadInput from downloadHost.querySelector<HTMLInputElement>('[aria-label="Model….
const downloadInput = downloadHost.querySelector<HTMLInputElement>('[aria-label="Model to download"]')!;
// Initialize downloadButton from [...downloadHost.querySelectorAll('button')].find(b => b.textCon….
const downloadButton = [...downloadHost.querySelectorAll('button')].find(b => b.textContent === 'Download model')!;
// Call assert.equal with downloadButton.disabled.
assert.equal(downloadButton.disabled, true, 'A model name is required');
// Update downloadInput.value.
const versionSelect = downloadHost.querySelector<HTMLSelectElement>('[aria-label="Multiple-choice model version"]')!;
assert.deepEqual(Array.from(versionSelect.options, option => option.value), ['', 'qwen2.5:1.5b', 'qwen2.5:3b', 'qwen2.5:7b']);
versionSelect.value = 'qwen2.5:7b';
versionSelect.dispatchEvent(new Event('change'));
assert.equal(downloadInput.value, 'qwen2.5:7b');
assert.equal(downloadButton.disabled, false);
assert.equal(downloadCalls.filter(call => call.path === '/models/pull').length, 0);
versionSelect.value = '';
versionSelect.dispatchEvent(new Event('change'));
downloadInput.value = '../invalid'; downloadInput.dispatchEvent(new Event('input')); downloadButton.click();
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.equal with downloadCalls.filter(c => c.path === '/models/pull').length.
assert.equal(downloadCalls.filter(c => c.path === '/models/pull').length, 0, 'Invalid names never start a download');
// Update downloadInput.value.
downloadInput.value = '  bio-model  '; downloadInput.dispatchEvent(new Event('input'));
// Call downloadButton.click.
downloadButton.click(); downloadButton.click();
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.deepEqual with downloadCalls.filter(c => c.path === '/models/pull').
assert.deepEqual(downloadCalls.filter(c => c.path === '/models/pull'), [{path: '/models/pull', body: {model: 'bio-model'}}]);
// Call assert.equal with downloadButton.disabled.
assert.equal(downloadButton.disabled, true, 'Duplicate clicks are disabled during a download');
// Call assert.equal with downloadHost.querySelector<HTMLProgressElement>('[aria-label="Mo….
assert.equal(downloadHost.querySelector<HTMLProgressElement>('[aria-label="Model download progress"]')!.value, 35);
// Call assert.ok with downloadHost.textContent!.includes('35%').
assert.ok(downloadHost.textContent!.includes('35%'));
// Wait for waitForModelDownload with the callback.
await waitForModelDownload(() => downloadPlugin.settings.quizModels['multiple-choice'] === 'bio-model:latest',
  'Completing a download selects the installed model');
// Call assert.equal with downloadPlugin.settings.quizModels.coding.
assert.equal(downloadPlugin.settings.quizModels.coding, 'code-model', 'Downloading an MC model preserves the coding preference');
// Call assert.equal with downloadHost.querySelector<HTMLSelectElement>('[aria-label="Mult….
assert.equal(downloadHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!.value, 'bio-model:latest');
assert.equal(downloadHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!.selectedOptions[0].textContent,
  'bio-model:latest · Installed');
assert.equal(downloadHost.querySelector<HTMLButtonElement>('[aria-label="Download selected model"]')!.hidden, true);
// Call assert.ok with downloadHost.textContent!.includes('downloaded and selected').
assert.ok(downloadHost.textContent!.includes('downloaded and selected'));
// Call assert.equal with downloadButton.disabled.
assert.equal(downloadButton.disabled, false);
// Call downloadHost.remove.
downloadHost.remove();

// Initialize retryDownloadHost from document.createElement('div').
const retryDownloadHost = document.createElement('div'); document.body.append(retryDownloadHost);
// Initialize downloadAttempts from 0.
let downloadAttempts = 0;
// Initialize retryDownloadPlugin from the configured fields.
const retryDownloadPlugin: any = {...downloadPlugin, settings: {ollamaModel: 'alpha'}, api: {
  // Supply call for the enclosing object.
  call: async (path: string) => {
    // Take this branch when path === '/models'.
    if (path === '/models') return {models: ['alpha', 'retry-model:latest']};
    // Take this branch when path === '/models/pull'.
    if (path === '/models/pull') {
      downloadAttempts++;
      // Return the configured fields.
      return {...downloadingModel, model: 'retry-model:latest', status: downloadAttempts === 1 ? 'error' : 'complete',
        // Supply error for the enclosing object.
        error: downloadAttempts === 1 ? 'Not enough disk space' : undefined};
    }
    // Report the failure to the caller.
    throw new Error('Unexpected download request');
  }
}};
// Call renderModelPicker with retryDownloadHost.
renderModelPicker(retryDownloadHost, retryDownloadPlugin);
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize retryDownloadInput from retryDownloadHost.querySelector<HTMLInputElement>('[aria-label="….
const retryDownloadInput = retryDownloadHost.querySelector<HTMLInputElement>('[aria-label="Model to download"]')!;
// Initialize retryDownloadButton from [...retryDownloadHost.querySelectorAll('button')].find(b => b.te….
const retryDownloadButton = [...retryDownloadHost.querySelectorAll('button')].find(b => b.textContent === 'Download model')!;
// Update retryDownloadInput.value.
retryDownloadInput.value = 'retry-model'; retryDownloadInput.dispatchEvent(new Event('input')); retryDownloadButton.click();
await new Promise(resolve => setTimeout(resolve, 0));
// Call assert.ok with retryDownloadHost.textContent!.includes('Not enough disk space').
assert.ok(retryDownloadHost.textContent!.includes('Not enough disk space'));
// Call assert.equal with retryDownloadButton.disabled.
assert.equal(retryDownloadButton.disabled, false, 'Failed downloads can be retried');
// Call assert.equal with retryDownloadPlugin.settings.quizModels.
assert.equal(retryDownloadPlugin.settings.quizModels, undefined, 'A failed download never changes selection');
// Call retryDownloadButton.click.
retryDownloadButton.click();
// Wait for waitForModelDownload with the callback.
await waitForModelDownload(() => retryDownloadPlugin.settings.quizModels?.['multiple-choice'] === 'retry-model:latest',
  'Retry can complete and select the model');
// Call retryDownloadHost.remove.
retryDownloadHost.remove();

// Initialize hiddenDownloadHost from document.createElement('div').
const hiddenDownloadHost = document.createElement('div'); document.body.append(hiddenDownloadHost);
// Initialize downloadPolls from 0.
let downloadPolls = 0;
// Initialize hiddenDownloadPlugin from the configured fields.
const hiddenDownloadPlugin: any = {...downloadPlugin, settings: {ollamaModel: 'alpha', apiModels: ['test-model']}, api: {
  call: async (path: string) => {
    if (path === '/models') return {models: ['alpha']};
    if (path === '/models/pull') return downloadingModel;
    downloadPolls++;
    // Return downloadingModel.
    return downloadingModel;
  }
}};
// Call renderModelPicker with hiddenDownloadHost.
renderModelPicker(hiddenDownloadHost, hiddenDownloadPlugin, 'multiple-choice');
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize hiddenDownloadInput from hiddenDownloadHost.querySelector<HTMLInputElement>('[aria-label=….
const hiddenDownloadInput = hiddenDownloadHost.querySelector<HTMLInputElement>('[aria-label="Model to download"]')!;
// Update hiddenDownloadInput.value.
hiddenDownloadInput.value = 'bio-model'; hiddenDownloadInput.dispatchEvent(new Event('input'));
// Call [...hiddenDownloadHost.querySelectorAll('button')].find(b => b.t….
[...hiddenDownloadHost.querySelectorAll('button')].find(b => b.textContent === 'Download model')!.click();
await new Promise(resolve => setTimeout(resolve, 0));
// Initialize hiddenDownloadProvider from hiddenDownloadHost.querySelector<HTMLSelectElement>('[aria-label….
const hiddenDownloadProvider = hiddenDownloadHost.querySelector<HTMLSelectElement>('[aria-label="Multiple Choice model"]')!;
// Update hiddenDownloadProvider.value.
hiddenDownloadProvider.value = 'api::test-model'; hiddenDownloadProvider.dispatchEvent(new Event('change'));
await new Promise(resolve => setTimeout(resolve, 1100));
// Call assert.equal with downloadPolls.
assert.equal(downloadPolls, 0, 'Switching to API pauses local-download polling');
// Call assert.equal with hiddenDownloadHost.querySelector<HTMLElement>('.mq-model-downloa….
assert.equal(hiddenDownloadHost.querySelector<HTMLElement>('.mq-model-download')!.hidden, true);
// Call assert.equal with [...hiddenDownloadHost.querySelectorAll('button')].find(b => b.t….
// Update hiddenDownloadProvider.value.
hiddenDownloadProvider.value = 'alpha'; hiddenDownloadProvider.dispatchEvent(new Event('change'));
// Call hiddenDownloadHost.remove.
hiddenDownloadHost.remove();
await new Promise(resolve => setTimeout(resolve, 1100));
// Call assert.equal with downloadPolls.
assert.equal(downloadPolls, 0, 'Detaching a settings view stops its download polling');
// Call validateResponse with '/models/pull'.
validateResponse('/models/pull', downloadingModel);
// Call assert.throws with the callback.
assert.throws(() => validateResponse('/models/pull/id', {...downloadingModel, total: '100'}));
// Call assert.throws with the callback.
assert.throws(() => validateResponse('/models/pull/id', {...downloadingModel, status: 'unknown'}));
// Call console.log with 'Model download validation, progress, completion, preference iso….
console.log('Model download validation, progress, completion, preference isolation, retry, provider switching, and cleanup checks passed.');
