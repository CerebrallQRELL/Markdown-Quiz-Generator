// Import types from ../main.
import type QuizPlugin from '../main';
// Import dependencies from ../backend/api.
import { errorMessage } from '../backend/api';
// Import types from ../types.
import type { ResetResponse } from '../types';

// Render api settings.
export function renderApiSettings(host: HTMLElement, plugin: QuizPlugin) {
  const fields = host.createEl('details', {cls: 'mq-api-settings'});
  fields.createEl('summary', {text: 'API settings'});
  const settings = plugin.settings;
  const url = fields.createEl('label', {cls: 'mq-field', text: 'API base URL'}).createEl('input');
  url.value = settings.apiUrl;
  url.addEventListener('change', () => {
    if (url.value.trim() === settings.apiUrl) return;
    settings.apiUrl = url.value.trim();
    plugin.generationApiKey = '';
    key.value = '';
    void plugin.saveSettings();
  });
  const list = fields.createDiv();
  const input = fields.createEl('label', {cls: 'mq-field', text: 'Model name'}).createEl('input');
  input.maxLength = 200;
  const add = fields.createEl('button', {text: 'Add API model'});
  function changed() {
    renderList();
    host.dispatchEvent(new Event('mq-api-models'));
    void plugin.saveSettings();
  }
  function renderList() {
    list.empty();
    for (const name of settings.apiModels) {
      const row = list.createDiv();
      row.createSpan({text: name});
      row.createEl('button', {text: 'Remove', attr: {'aria-label': 'Remove ' + name}})
        .addEventListener('click', () => {
          settings.apiModels = settings.apiModels.filter(model => model !== name);
          if (settings.codingApiModel === name) delete settings.codingApiModel;
          if (settings.apiModel === name) {
            settings.apiModel = settings.apiModels[0] || '';
            if (!settings.apiModel) settings.generationProvider = 'ollama';
          }
          changed();
        });
    }
    add.disabled = !input.value.trim() || settings.apiModels.includes(input.value.trim());
  }
  input.addEventListener('input', () => {
    add.disabled = !input.value.trim() || settings.apiModels.includes(input.value.trim());
  });
  add.addEventListener('click', () => {
    const name = input.value.trim();
    if (!name || settings.apiModels.includes(name)) return;
    settings.apiModels = [...settings.apiModels, name];
    input.value = '';
    changed();
  });
  renderList();
  // Initialize keyLabel from fields.createEl(…).
  const keyLabel = fields.createEl('label', {cls: 'mq-field', text: 'API key (session only)'});
  // Initialize key from keyLabel.createEl(…).
  const key = keyLabel.createEl('input', {type: 'password', attr: {'aria-label': 'API key', autocomplete: 'off'}});
  // Update key.value.
  key.value = plugin.generationApiKey || '';
  // Handle 'input' events on key.
  key.addEventListener('input', () => { plugin.generationApiKey = key.value.trim(); });
  // Initialize clear from fields.createEl('button', {text: 'Clear API key'}).
  const clear = fields.createEl('button', {text: 'Clear API key'});
  // Handle 'click' events on clear.
  clear.addEventListener('click', () => { plugin.generationApiKey = ''; key.value = ''; });
  // Add a 'small' element to fields.
  fields.createEl('small', {text: 'API sends quiz text through your backend to this provider. Use an OpenAI-compatible Chat Completions endpoint with JSON support. The key is never saved; enter it again after restarting Obsidian. Start a new quiz or regenerate to apply a source change.'});
}

// Render reset controls.
export function renderResetControls(host: HTMLElement, plugin: QuizPlugin) {
  // Initialize box from host.createEl('details').
  const box = host.createEl('details');
  // Add a 'summary' element to box.
  box.createEl('summary', {text: 'Server, sandbox & Ollama'});
  // Add a 'small' element to box.
  box.createEl('small', {text: 'Reset server reloads this vault on the backend. Reset sandbox prepares a fresh test run with enabled libraries. Reset Ollama unloads the selected model; the next request loads it again. Study progress is kept.'});
  // Initialize status from box.createEl('p', {attr: {role: 'status'}}).
  const status = box.createEl('p', {attr: {role: 'status'}});
  // Initialize buttons from [].
  const buttons: HTMLButtonElement[] = [];
  // Process each entry from ['server', 'sandbox', 'ollama'].
  for (const target of ['server', 'sandbox', 'ollama']) {
    // Initialize button from box.createEl(…).
    const button = box.createEl('button', {text: `Reset ${target === 'ollama' ? 'Ollama' : target}`});
    // Append button to buttons.
    buttons.push(button);
    // Handle 'click' events on button.
    button.addEventListener('click', async () => {
      // Call buttons.forEach with b => b.disabled = true.
      buttons.forEach(b => b.disabled = true);
      // Update status.textContent.
      status.textContent = `Resetting ${target}…`;
      // Ensure cleanup runs on every exit.
      try {
        // Take this branch when target === 'server'.
        if (target === 'server') { await plugin.resetServer(); status.textContent = 'Server reset complete.'; }
        else {
          // Initialize result from await plugin.api.call<ResetResponse>('/admin/reset', {target, mo….
          const result = await plugin.api.call<ResetResponse>('/admin/reset', {target, model: plugin.settings.quizModels?.['multiple-choice'] || plugin.settings.ollamaModel});
          // Update status.textContent.
          status.textContent = result.message;
        }
      } catch (error) { status.textContent = errorMessage(error); }
      finally { buttons.forEach(b => b.disabled = false); }
    });
  }
}
