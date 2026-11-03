/** Model preferences and shared model/regeneration controls. */
import { renderApiSettings } from './serviceSettings';
import type { ModelsResponse, QuizType, Settings } from '../types';
import type QuizPlugin from '../main';
import type { SessionController } from '../quiz/session';
import { errorMessage } from '../backend/api';

export function modelFor(settings: Settings, type: QuizType): string {
  return settings.quizModels?.[type] || settings.ollamaModel;
}

export function setModelFor(settings: Settings, type: QuizType, model: string) {
  settings.quizModels = {...settings.quizModels, [type]: model};
}

export function renderRegeneration(host: HTMLElement, plugin: QuizPlugin, controller: SessionController) {
  const question = controller.state?.question;
  if (!question) return;
  renderModelPicker(host, plugin, controller);
}

/** One installed-model control for the menu and both regeneration surfaces. */
export function renderModelPicker(host: HTMLElement, plugin: QuizPlugin, controller?: SessionController, quizType?: QuizType) {
  const type = quizType ?? controller?.state?.question?.type ?? plugin.settings.quizType ?? 'multiple-choice';
  const section = host.createEl('details', {cls: 'mq-generation-settings'});
  const collapseKey = `generation-${type}`;
  section.open = plugin.settings.collapsed?.[collapseKey] === false;
  section.createEl('summary', {text: type === 'coding' ? 'Coding generation settings' : 'Generation settings'});
  section.addEventListener('toggle', () => {
    plugin.settings.collapsed = {...plugin.settings.collapsed, [collapseKey]: !section.open};
    void plugin.saveSettings();
  });
  host = section.createDiv();
  if (type === 'multiple-choice') renderApiSettings(host, plugin);
  const title = type === 'coding' ? 'Coding model' : 'Multiple Choice model';
  const box = host.createDiv({cls: 'mq-model-picker'});
  const label = box.createEl('label', {cls: 'mq-field'});
  label.createSpan({text: title});
  const select = label.createEl('select', {attr: {'aria-label': title}});
  const customLabel = box.createEl('label', {cls: 'mq-field', text: 'Ollama model name'});
  const custom = customLabel.createEl('input', {type: 'text', attr: {
    'aria-label': 'Ollama model name', placeholder: 'e.g. llama3.2:latest'
  }});
  const status = box.createEl('small', {attr: {role: 'status'}});
  const refresh = box.createEl('button', {text: 'Refresh models'});
  const coding = type === 'coding';
  const apiMode = () => type === 'multiple-choice' && plugin.settings.generationProvider === 'api';
  let selected = modelFor(plugin.settings, type) || '';
  let installed: string[] = [];
  let manual = false;
  let loading = false;
  let saving = false;
  let revision = 0;
  const question = controller?.state?.question;
  const canRegenerate = controller && !question?.completed && !question?.attempts?.length;
  const regenerate = canRegenerate ? box.createEl('button', {text: 'Regenerate question'}) : null;
  box.createEl('small', {text: 'Start a new quiz or regenerate an unanswered question to apply changes. Cached answers are kept.'});
  if (coding) box.createEl('small', {text: 'Coding uses the built-in Python generator; its LLM preference is saved separately.'});

  function updateControls() {
    const disabled = saving || !!controller?.busy;
    label.hidden = apiMode();
    customLabel.hidden = apiMode() || !manual;
    refresh.hidden = apiMode();
    select.disabled = disabled;
    custom.disabled = disabled;
    refresh.disabled = disabled || loading;
    if (regenerate) regenerate.disabled = disabled || (!selected && !coding && !apiMode());
  }
  function renderOptions() {
    select.empty();
    if (!selected) select.createEl('option', {value: '', text: 'Choose an Ollama model'});
    for (const model of installed) select.createEl('option', {value: model, text: model});
    if (selected && !installed.includes(selected)) select.createEl('option', {value: selected, text: `${selected} (saved)`});
    select.createEl('option', {value: '__custom__', text: 'Enter model name…'});
    select.value = manual ? '__custom__' : selected;
    custom.value = selected;
    updateControls();
  }
  async function load() {
    const requestRevision = ++revision;
    loading = false;
    updateControls();
    if (apiMode()) {
      status.textContent = 'API selected. Enter an API model and key above.';
      return;
    }
    loading = true;
    updateControls();
    status.textContent = 'Loading installed models…';
    try {
      const {models} = await plugin.api.call<ModelsResponse>('/models');
      if (requestRevision !== revision || apiMode()) return;
      installed = [...new Set(models)];
      renderOptions();
      status.textContent = installed.length ? 'Models from the connected Ollama service.'
        : 'No installed models. Install a model in Ollama, then refresh, or enter a model name.';
    } catch (error) {
      if (requestRevision !== revision || apiMode()) return;
      status.textContent = `Could not load Ollama models: ${errorMessage(error)} You can enter a model name, or start Ollama and refresh.`;
    } finally {
      if (requestRevision === revision) { loading = false; updateControls(); }
    }
  }
  select.addEventListener('change', () => {
    manual = select.value === '__custom__';
    if (manual) { custom.value = selected; updateControls(); custom.focus(); return; }
    selected = select.value;
    updateControls();
    // The selected model is applied atomically with start/regenerate, not via a
    // separate model-changing request that could race another quiz view.
    if (selected) { setModelFor(plugin.settings, type, selected); void plugin.saveSettings(); }
  });
  custom.addEventListener('input', () => {
    selected = custom.value.trim();
    setModelFor(plugin.settings, type, selected);
    void plugin.saveSettings();
    updateControls();
  });
  refresh.addEventListener('click', () => { if (!saving) void load(); });
  regenerate?.addEventListener('click', () => {
    if ((!selected && !coding && !apiMode()) || saving || controller?.busy) return;
    saving = true; updateControls();
    void controller!.perform('regenerate', selected ? {model: selected} : {}).finally(() => { saving = false; updateControls(); });
  });
  host.addEventListener('mq-provider-change', () => void load());
  renderOptions();
  void load();
  return box;
}
