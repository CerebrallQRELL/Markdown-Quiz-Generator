// Import types from ../main.
import type QuizPlugin from '../main';
// Import types from ../types.
import type { Selection } from '../types';

// Collect the active quiz filters for the backend.
export function selection(plugin: QuizPlugin): Selection {
  // Initialize settings from plugin.settings.
  const settings = plugin.settings;
  // Initialize coding from settings.quizType === 'coding'.
  const coding = settings.quizType === 'coding';
  // Return the configured fields.
  return {
    // Supply quiz type for the enclosing object.
    quiz_type: settings.quizType,
    // Supply tags for the enclosing object.
    tags: [...plugin.selectedTags],
    // Supply exclude tags for the enclosing object.
    exclude_tags: [...settings.excludeTags],
    // Supply date from for the enclosing object.
    date_from: settings.dateFrom,
    // Supply date to for the enclosing object.
    date_to: settings.dateTo,
    // Supply due only for the enclosing object.
    due_only: settings.dueOnly,
    // Supply source file for the enclosing object.
    source_file: settings.currentOnly ? plugin.currentNote : undefined,
    // Supply direction for the enclosing object.
    direction: coding || settings.direction === 'source' ? 'random' : settings.direction,
    // Supply length for the enclosing object.
    length: settings.length,
    // Supply difficulty for the enclosing object.
    difficulty: settings.difficulty,
    // Supply python imports for the enclosing object.
    python_imports: settings.pythonImports || '',
  };
}

/** Render filter controls and return a tag updater that preserves the search inputs. */
export function renderFilters(host: HTMLElement, plugin: QuizPlugin, tags: string[], changed: () => void) {
  // Initialize settings from plugin.settings.
  const settings = plugin.settings;
  // Define the save callback.
  const save = () => { void plugin.saveSettings(); changed(); };
  // Initialize rerender from [].
  const rerender: (() => void)[] = [];
  // Process each entry from [false, true].
  for (const exclude of [false, true]) {
    // Initialize key from exclude ? 'exclude' : 'include'.
    const key = exclude ? 'exclude' : 'include';
    // Initialize section from host.createEl('details', {cls: 'mq-filter'}).
    const section = host.createEl('details', {cls: 'mq-filter'});
    // Update section.open.
    section.open = !settings.collapsed[key];
    // Initialize summary from section.createEl('summary').
    const summary = section.createEl('summary');
    // Handle 'toggle' events on section.
    section.addEventListener('toggle', () => { settings.collapsed[key] = !section.open; void plugin.saveSettings(); });
    // Define the selected callback.
    const selected = () => exclude ? settings.excludeTags : plugin.selectedTags;
    // Define the set callback.
    const set = (values: string[]) => { if (exclude) settings.excludeTags = values; else plugin.selectedTags = values; };
    const entry = section.createDiv({cls: 'mq-tag-entry'});
    const search = entry.createEl('input', {type: 'search', placeholder: 'Add a tag…', attr: {'aria-label': `Type a tag to ${key}`}});
    const add = entry.createEl('button', {text: 'Add', attr: {'aria-label': `Add ${key} tag`}});
    const chips = section.createDiv({cls: 'mq-tags mq-chips', attr: {role: 'group', 'aria-label': `Selected ${key} tags`}});
    // Initialize options from section.createDiv(…).
    const options = section.createDiv({cls: 'mq-tags', attr: {role: 'group', 'aria-label': `${key} tag options`}});
    const tagKey = (tag: string) => tag.trim().replace(/^#/, '').trim().toLowerCase();
    // Define the toggle callback.
    const toggle = (tag: string) => {
      // Initialize normal from tag.toLowerCase().
      const normal = tagKey(tag);
      // Take this branch when selected().some(t => t.toLowerCase() === normal).
      if (selected().some(t => tagKey(t) === normal)) set(selected().filter(t => tagKey(t) !== normal));
      else {
        // Call set with [...selected(), tag].
        set([...selected(), tag]);
        // Take this branch when exclude.
        if (exclude) plugin.selectedTags = plugin.selectedTags.filter(t => tagKey(t) !== normal);
        else settings.excludeTags = settings.excludeTags.filter(t => tagKey(t) !== normal);
        // Call plugin.rememberTag with tag.
        plugin.rememberTag(tag);
      }
      // Process each entry from rerender.
      for (const render of rerender) render(); save();
    };
    const typedTag = () => {
      const entered = search.value.trim().replace(/^#/, '').trim();
      const query = tagKey(entered);
      if (!query || query === 'quiz' || selected().some(tag => tagKey(tag) === query)) return;
      return tags.find(tag => tagKey(tag) === query) ?? entered;
    };
    const addTag = (tag: string, focus = true) => {
      search.value = '';
      toggle(tag);
      if (focus) search.focus();
    };
    add.addEventListener('click', () => {
      const tag = typedTag();
      if (tag) addTag(tag);
    });
    // Define the render callback.
    const render = () => {
      // Update summary.textContent.
      summary.textContent = `${exclude ? 'Exclude' : 'Include'} tags (${selected().length} selected)`;
      add.disabled = !typedTag();
      // Clear the contents of chips.
      chips.empty(); options.empty();
      // Process each entry from selected().
      for (const tag of selected()) {
        // Initialize chip from chips.createEl(…).
        const chip = chips.createDiv({cls: 'mq-tag-chip'});
        chip.createSpan({text: tag});
        const remove = chip.createEl('button', {text: 'X', attr: {'aria-label': `Remove ${tag}`}});
        remove.addEventListener('click', () => { toggle(tag); search.focus(); });
      }
      // Initialize history from settings.tagHistory.
      const history = settings.tagHistory;
      // Initialize selectedKeys from new Set(selected().map(tag => tag.toLowerCase())).
      const selectedKeys = new Set(selected().map(tagKey));
      // Initialize query from search.value.toLowerCase().
      const query = tagKey(search.value);
      // Initialize matches from tags.filter(t => t.toLowerCase() !== 'quiz' && t.toLowerCase().i…(…).
      const matches = tags.filter(tag => tagKey(tag) !== 'quiz' && tagKey(tag).includes(query)
        && !selectedKeys.has(tagKey(tag)))
        .sort((a, b) => (history[b]?.last ?? 0) - (history[a]?.last ?? 0) || (history[b]?.count ?? 0) - (history[a]?.count ?? 0));
      // Process each entry from matches.slice(0, 40).
      for (const tag of matches.slice(0, 40)) {
        // Initialize button from options.createEl('button', {text: tag}).
        const button = options.createEl('button', {text: tag}); button.addEventListener('click', () => addTag(tag));
      }
      // Take this branch when matches.length > 40.
      if (matches.length > 40) options.createEl('small', {text: 'Type more to narrow the list.'});
      if (query && !matches.length) {
        options.createEl('small', {text: selectedKeys.has(query) ? 'Tag already selected.' : 'No matching tags. Add to use this filter.'});
      }
    };
    // Append render to rerender.
    rerender.push(render); render();
    // Handle 'input' events on search.
    search.addEventListener('input', render);
    section.addEventListener('focusout', event => {
      if (event.relatedTarget && section.contains(event.relatedTarget as Node)) return;
      const tag = typedTag();
      if (tag) addTag(tag, false);
    });
    // Define the keyboard callback.
    const keyboard = (event: KeyboardEvent) => {
      // Initialize buttons from [...options.querySelectorAll('button')].
      const buttons = [...options.querySelectorAll('button')];
      // Take this branch when event.key === 'Escape'.
      if (event.key === 'Escape') { search.value = ''; render(); section.open = false; search.blur(); event.stopPropagation(); }
      // Take this branch when event.key === 'ArrowDown' || event.key === 'ArrowUp'.
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        // Call event.preventDefault.
        event.preventDefault();
        // Initialize index from buttons.indexOf(document.activeElement as HTMLButtonElement).
        const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
        // Call buttons[(index + (event.key === 'ArrowDown' ? 1 : -1) + buttons.….
        buttons[(index + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length]?.focus();
      }
      // Take this branch when event.key === 'Enter' && event.target === search.
      if ((event.key === 'Enter' || event.key === ',') && event.target === search && !event.isComposing) {
        event.preventDefault();
        const tag = typedTag();
        if (tag) {
          if (event.key === 'Enter' && buttons.length === 1 && tagKey(buttons[0].textContent ?? '').startsWith(tagKey(tag))) buttons[0].click();
          else addTag(tag);
        }
      }
    };
    // Handle 'keydown' events on search.
    search.addEventListener('keydown', keyboard); options.addEventListener('keydown', keyboard);
    // Initialize clear from section.createEl('button', {text: 'Clear'}).
    const clear = section.createEl('button', {text: 'Clear'}); clear.addEventListener('click', () => { set([]); render(); save(); });
    // Add a 'small' element to section.
  }
  // Initialize dates from host.createEl('details', {cls: 'mq-filter'}).
  const dates = host.createEl('details', {cls: 'mq-filter'}); dates.open = !settings.collapsed.dates;
  // Initialize dateSummary from dates.createEl('summary').
  const dateSummary = dates.createEl('summary');
  // Define the summary callback.
  const summary = () => { dateSummary.textContent = `Date range (${settings.dateFrom || 'Any'} – ${settings.dateTo || 'Any'})`; };
  // Call summary.
  summary();
  // Handle 'toggle' events on dates.
  dates.addEventListener('toggle', () => { settings.collapsed.dates = !dates.open; void plugin.saveSettings(); });
  // Initialize dateInputs from [].
  const dateInputs: HTMLInputElement[] = [];
  // Process each entry from [false, true].
  for (const end of [false, true]) {
    // Initialize label from dates.createEl('label', {cls: 'mq-field'}).
    const label = dates.createEl('label', {cls: 'mq-field'}); label.createSpan({text: end ? 'Through' : 'From'});
    // Initialize input from label.createEl('input', {type: 'date'}).
    const input = label.createEl('input', {type: 'date'}); dateInputs.push(input);
    // Update input.value.
    input.value = end ? settings.dateTo : settings.dateFrom;
    // Handle 'click' events on input.
    input.addEventListener('click', () => { try { input.showPicker?.(); } catch { /* Native control remains available. */ } });
    // Handle 'keydown' events on input.
    input.addEventListener('keydown', event => { if (event.key === 'Escape') { input.blur(); event.stopPropagation(); } });
    // Handle 'change' events on input.
    input.addEventListener('change', () => { if (end) settings.dateTo = input.value; else settings.dateFrom = input.value; summary(); save(); });
  }
  // Add a 'small' element to dates.
  dates.createEl('small', {text: 'Inclusive dates from #YYYY-MM-DD or #date/YYYY-MM-DD tags.'});
  // Initialize clearDates from dates.createEl('button', {text: 'Clear dates'}).
  const clearDates = dates.createEl('button', {text: 'Clear dates'});
  // Handle 'click' events on clearDates.
  clearDates.addEventListener('click', () => { settings.dateFrom = settings.dateTo = ''; for (const input of dateInputs) input.value = ''; summary(); save(); });
  // Process each entry from [['dueOnly', 'Due only'], ['currentOnly', 'Current note only']] ….
  for (const [key, label] of [['dueOnly', 'Due only'], ['currentOnly', 'Current note only']] as const) {
    // Initialize row from host.createEl('label', {cls: 'mq-check'}).
    const row = host.createEl('label', {cls: 'mq-check'}); const input = row.createEl('input', {type: 'checkbox'});
    // Update input.checked.
    input.checked = settings[key]; row.createSpan({text: label}); input.addEventListener('change', () => { settings[key] = input.checked; save(); });
  }
  // Define the select callback.
  const select = (label: string, options: Record<string, string>, value: string, update: (value: string) => void) => {
    // Initialize row from host.createEl('label', {cls: 'mq-field'}).
    const row = host.createEl('label', {cls: 'mq-field'}); row.createSpan({text: label}); const input = row.createEl('select');
    // Process each entry from Object.entries(options).
    for (const [value, text] of Object.entries(options)) input.createEl('option', {value, text});
    // Update input.value.
    input.value = value; input.addEventListener('change', () => { update(input.value); save(); });
  };
  // Call select with 'Direction'.
  if (settings.quizType !== 'coding') select('Direction',
    {random: 'Random', forward: 'Term → Definition', reverse: 'Definition → Term'}, selection(plugin).direction,
    value => { settings.direction = value as Selection['direction']; });
  // Take this branch when settings.quizType === 'coding'.
  if (settings.quizType === 'coding') select('Difficulty', {easy: 'Easy', medium: 'Medium', hard: 'Hard'}, settings.difficulty,
    value => { settings.difficulty = value as Selection['difficulty']; });
  // Call select with 'Questions'.
  select('Questions', {'5': '5', '10': '10', '20': '20', all: 'All matching', until: 'Until I stop'}, String(settings.length),
    value => { settings.length = value === 'all' || value === 'until' ? value : Number(value); });
  // Return the callback.
  return (updatedTags: string[]) => {
    // Update tags.
    tags = updatedTags;
    // Process each entry from rerender.
    for (const render of rerender) render();
  };
}
