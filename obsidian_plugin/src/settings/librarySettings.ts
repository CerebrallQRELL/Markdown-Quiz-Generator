// Import types from ../main.
import type QuizPlugin from '../main';
// Import dependencies from ../backend/api.
import { errorMessage } from '../backend/api';
// Import types from ../types.
import type { LibrariesResponse } from '../types';

// Initialize suggestions from the listed values.
const suggestions = ['numpy', 'pandas', 'scipy', 'sympy', 'matplotlib', 'requests', 'pillow', 'scikit-learn', 'networkx', 'pytest'];
// Define the identity callback.
const identity = (name: string) => name.split('==')[0].toLowerCase().replace(/[-_.]+/g, '-');
// Render library settings.
export function renderLibrarySettings(host: HTMLElement, plugin: QuizPlugin) {
  // Add a 'h3' element to host.
  host.createEl('h3', {text: 'Python libraries'});
  // Add a 'p' element to host.
  host.createEl('p', {text: 'Search suggested and added packages, or enter a package name to add it. Built-in Python libraries are always available. Changes apply to new questions; existing questions keep their original environment.'});
  // Initialize search from host.createEl(…).
  const search = host.createEl('input', {type: 'search', attr: {'aria-label': 'Search Python libraries', placeholder: 'Search libraries or enter package==version'}});
  // Initialize add from host.createEl('button', {text: 'Add library'}).
  const add = host.createEl('button', {text: 'Add library'});
  // Initialize refresh from host.createEl('button', {text: 'Refresh libraries'}).
  const refresh = host.createEl('button', {text: 'Refresh libraries'});
  // Initialize status from host.createEl('p', {attr: {role: 'status'}}).
  const status = host.createEl('p', {attr: {role: 'status'}});
  // Initialize list from host.createDiv({cls: 'mq-library-list'}).
  const list = host.createDiv({cls: 'mq-library-list'});
  // Initialize enabled from [].
  let enabled: string[] = [];
  // Initialize disabled from [...(plugin.settings.disabledLibraries || [])].
  let disabled = [...(plugin.settings.disabledLibraries || [])];
  // Initialize busy from true.
  let busy = true;
  // Define the render callback.
  const render = () => {
    // Clear the contents of list.
    list.empty(); add.disabled = busy; refresh.disabled = busy;
    // Initialize known from new Map<string, string>().
    const known = new Map<string, string>();
    // Process each entry from [...suggestions, ...disabled, ...enabled].
    for (const name of [...suggestions, ...disabled, ...enabled]) known.set(identity(name), name);
    // Initialize matches from [...known.values()].filter(name => name.toLowerCase().includes(s…(…).
    const matches = [...known.values()].filter(name => name.toLowerCase().includes(search.value.trim().toLowerCase())).sort();
    // Take this branch when !matches.length.
    if (!matches.length) list.createEl('p', {text: 'No matches. Enter an exact package name and click Add library.'});
    // Process each entry from matches.
    for (const name of matches) {
      // Initialize active from enabled.includes(name).
      const active = enabled.includes(name), added = active || disabled.includes(name);
      // Initialize row from list.createDiv({cls: 'mq-library-row'}).
      const row = list.createDiv({cls: 'mq-library-row'});
      // Initialize label from row.createEl('label').
      const label = row.createEl('label');
      // Initialize toggle from label.createEl(…).
      const toggle = label.createEl('input', {type: 'checkbox', attr: {'aria-label': `Enable ${name}`}});
      // Update toggle.checked.
      toggle.checked = active; toggle.disabled = busy;
      // Call label.createSpan with the configured fields.
      label.createSpan({text: name + (active ? ' · Enabled' : added ? ' · Disabled' : ' · Suggested')});
      // Handle 'change' events on toggle.
      toggle.addEventListener('change', () => void change(name, active ? 'disable' : 'enable'));
      // Initialize action from row.createEl(…).
      const action = row.createEl('button', {text: added ? 'Remove' : 'Add', attr: {'aria-label': `${added ? 'Remove' : 'Add'} ${name}`}});
      // Update action.disabled.
      action.disabled = busy;
      // Handle 'click' events on action.
      action.addEventListener('click', () => void change(name, added ? 'remove' : 'enable'));
    }
  };
  // Change.
  async function change(name: string, action: 'enable' | 'disable' | 'remove') {
    // Take this branch when busy.
    if (busy) return;
    // Take this branch when !/^[A-Za-z0-9][A-Za-z0-9_.-]*(?:==[A-Za-z0-9][A-Za-z0-9_.+-]*)?$….
    if (!/^[A-Za-z0-9][A-Za-z0-9_.-]*(?:==[A-Za-z0-9][A-Za-z0-9_.+-]*)?$/.test(name)) {
      // Update status.textContent.
      status.textContent = 'Enter one package name, optionally with ==version.'; return;
    }
    // Define the same callback.
    const same = (p: string) => identity(p) === identity(name);
    // Initialize next from enabled.filter(p => !same(p)).
    const next = enabled.filter(p => !same(p));
    // Initialize off from disabled.filter(p => !same(p)).
    const off = disabled.filter(p => !same(p));
    // Take this branch when action === 'enable'.
    if (action === 'enable') next.push(name);
    // Take this branch when action === 'disable'.
    if (action === 'disable') off.push(name);
    // Update busy.
    busy = true; render(); status.textContent = 'Applying libraries… This may take several minutes.';
    // Ensure cleanup runs on every exit.
    try {
      // Initialize result from await plugin.api.call<LibrariesResponse>('/libraries', {packages….
      const result = await plugin.api.call<LibrariesResponse>('/libraries', {packages: next.join(' ')});
      // Update enabled.
      enabled = result.packages.split(/\s+/).filter(Boolean); disabled = off;
      // Update plugin.settings.disabledLibraries.
      plugin.settings.disabledLibraries = off; await plugin.saveSettings();
      // Update status.textContent.
      status.textContent = 'Libraries updated. Start a new quiz to use this environment.';
    } catch (error) { status.textContent = errorMessage(error); }
    finally { busy = false; render(); }
  }
  // Load.
  async function load() {
    // Update busy.
    busy = true; render(); status.textContent = 'Loading libraries…';
    // Ensure cleanup runs on every exit.
    try {
      // Initialize result from await plugin.api.call<LibrariesResponse>('/libraries').
      const result = await plugin.api.call<LibrariesResponse>('/libraries');
      // Update enabled.
      enabled = result.packages.split(/\s+/).filter(Boolean);
      // Update status.textContent.
      status.textContent = enabled.length ? `${enabled.length} enabled libraries.` : 'Built-in Python libraries only.';
    } catch (error) { status.textContent = errorMessage(error); }
    finally { busy = false; render(); }
  }
  // Handle 'input' events on search.
  search.addEventListener('input', render);
  // Handle 'click' events on add.
  add.addEventListener('click', () => void change(search.value.trim(), 'enable'));
  // Handle 'click' events on refresh.
  refresh.addEventListener('click', () => void load());
  // Add a 'small' element to host.
  host.createEl('small', {text: 'Third-party installation requires Docker and internet access on the backend. Up to 20 enabled packages; Python 3.13 wheels only. Disable keeps a package in your list; Remove removes it from your list and future environments.'});
  // Initialize importsLabel from host.createEl(…).
  const importsLabel = host.createEl('label', {cls: 'mq-field', text: 'Additional Python imports (optional)'});
  // Initialize imports from importsLabel.createEl(…).
  const imports = importsLabel.createEl('textarea', {attr: {'aria-label': 'Additional Python imports', placeholder: 'import numpy as np\nfrom math import sqrt'}});
  // Update imports.rows.
  imports.rows = 3; imports.maxLength = 4000; imports.value = plugin.settings.pythonImports || '';
  // Handle 'input' events on imports.
  imports.addEventListener('input', () => { plugin.settings.pythonImports = imports.value; void plugin.saveSettings(); });
  // Add a 'small' element to host.
  host.createEl('small', {text: 'These imports are added to new coding questions only when the source uses their imported names, and are used for expected output and your answers.'});
  void load();
}
