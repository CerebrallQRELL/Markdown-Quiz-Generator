/** Model preferences and shared model/regeneration controls. */
import { renderApiSettings } from './serviceSettings';
import type { ModelDownload, ModelsResponse, QuizType, Settings } from '../types';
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
  const downloads = box.createDiv({cls: 'mq-model-download'});
  const downloadLabel = downloads.createEl('label', {cls: 'mq-field', text: 'Model to download'});
  const downloadName = downloadLabel.createEl('input', {type: 'text', attr: {
    'aria-label': 'Model to download', placeholder: 'e.g. qwen3.5:9b', autocomplete: 'off'
  }});
  const downloadButton = downloads.createEl('button', {text: 'Download model'});
  const downloadStatus = downloads.createEl('small', {attr: {role: 'status', 'aria-live': 'polite'}});
  const downloadProgress = downloads.createEl('progress', {attr: {'aria-label': 'Model download progress'}});
  downloadProgress.hidden = true;
  downloads.createEl('small', {text: 'Downloads run on the connected Ollama service and may use several GB. A completed download is selected for this quiz type.'});
  const coding = type === 'coding';
  const apiMode = () => type === 'multiple-choice' && plugin.settings.generationProvider === 'api';
  let selected = modelFor(plugin.settings, type) || '';
  let installed: string[] = [];
  let manual = false;
  let loading = false;
  let saving = false;
  let revision = 0;
  let downloading = false;
  let downloadRevision = 0;
  let downloadJob: ModelDownload | undefined;
  let downloadTimer: number | undefined;
  let downloadObserver: MutationObserver | undefined;
  const question = controller?.state?.question;
  const canRegenerate = controller && !question?.completed && !question?.attempts?.length;
  const regenerate = canRegenerate ? box.createEl('button', {text: 'Regenerate question'}) : null;
  box.createEl('small', {text: 'Start a new quiz or regenerate an unanswered question to apply changes. Cached answers are kept.'});
  if (coding) box.createEl('small', {text: 'Coding uses the built-in Python generator; its LLM preference is saved separately.'});

  function updateControls() {
    const disabled = saving || (!apiMode() && downloading) || !!controller?.busy;
    label.hidden = apiMode();
    customLabel.hidden = apiMode() || !manual;
    refresh.hidden = apiMode();
    downloads.hidden = apiMode();
    select.disabled = disabled;
    custom.disabled = disabled;
    refresh.disabled = disabled || loading;
    downloadName.disabled = disabled;
    downloadButton.disabled = disabled || !downloadName.value.trim();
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
        : 'No installed models. Download a model below or enter an installed model name.';
    } catch (error) {
      if (requestRevision !== revision || apiMode()) return;
      status.textContent = `Could not load Ollama models: ${errorMessage(error)} You can enter a model name, or start Ollama and refresh.`;
    } finally {
      if (requestRevision === revision) { loading = false; updateControls(); }
    }
  }
  function clearDownloadTimer() {
    if (downloadTimer !== undefined) window.clearTimeout(downloadTimer);
    downloadTimer = undefined;
  }
  function stopDownloadView() {
    clearDownloadTimer();
    downloadObserver?.disconnect();
    downloadObserver = undefined;
    downloading = false;
    updateControls();
  }
  function currentDownload(token: number) {
    return token === downloadRevision && box.isConnected;
  }
  function scheduleDownloadPoll(token: number) {
    clearDownloadTimer();
    if (!currentDownload(token) || apiMode()) return;
    downloadTimer = window.setTimeout(() => void pollDownload(token), 1000);
  }
  async function showDownload(job: ModelDownload, token: number) {
    if (!currentDownload(token)) return;
    downloadJob = job;
    // Keep the job available for resuming its view, but never change an API
    // selection or display a stale Ollama result after switching providers.
    if (apiMode()) return;
    if (job.status === 'error') {
      downloadStatus.textContent = `Download failed: ${job.error || job.message}. Retry with Download model.`;
      downloadProgress.hidden = true;
      stopDownloadView();
      return;
    }
    if (job.status === 'complete') {
      downloadStatus.textContent = `${job.model} downloaded. Refreshing installed models…`;
      const {models} = await plugin.api.call<ModelsResponse>('/models');
      if (!currentDownload(token) || apiMode()) return;
      installed = [...new Set(models)];
      selected = installed.includes(job.model) ? job.model
        : installed.find(model => model === `${job.model}:latest`) || job.model;
      manual = false;
      setModelFor(plugin.settings, type, selected);
      await plugin.saveSettings();
      if (!currentDownload(token) || apiMode()) return;
      renderOptions();
      status.textContent = 'Models from the connected Ollama service.';
      downloadStatus.textContent = `${selected} downloaded and selected. Start a new quiz or regenerate to use it.`;
      downloadProgress.hidden = true;
      stopDownloadView();
      return;
    }
    const percent = job.total > 0 ? Math.min(100, Math.floor(100 * job.completed / job.total)) : null;
    downloadStatus.textContent = `${job.message || `Downloading ${job.model}`} ${percent === null ? '' : `(${percent}%)`}`.trim();
    downloadProgress.hidden = percent === null;
    if (percent !== null) { downloadProgress.max = job.total; downloadProgress.value = Math.min(job.completed, job.total); }
    scheduleDownloadPoll(token);
  }
  async function pollDownload(token: number) {
    if (!currentDownload(token) || apiMode() || !downloadJob) return;
    try {
      const job = await plugin.api.call<ModelDownload>(`/models/pull/${encodeURIComponent(downloadJob.download_id)}`);
      await showDownload(job, token);
    } catch (error) {
      if (!currentDownload(token)) return;
      downloadStatus.textContent = `Could not check the download: ${errorMessage(error)} Retry with Download model to reconnect.`;
      downloadProgress.hidden = true;
      stopDownloadView();
    }
  }
  async function startDownload() {
    if (saving || downloading || controller?.busy || apiMode()) return;
    const model = downloadName.value.trim();
    if (!model || model.length > 200 || !/^(?:[A-Za-z0-9][A-Za-z0-9_-]*\/)?[A-Za-z0-9][A-Za-z0-9_.-]*(?::[A-Za-z0-9][A-Za-z0-9_.-]*)?$/.test(model)) {
      downloadStatus.textContent = 'Enter an Ollama model name, such as qwen3.5:9b, without a URL or spaces.';
      return;
    }
    const token = ++downloadRevision;
    downloading = true;
    downloadJob = undefined;
    updateControls();
    downloadStatus.textContent = `Starting download of ${model}…`;
    downloadObserver = new MutationObserver(() => {
      if (!box.isConnected) { ++downloadRevision; stopDownloadView(); }
    });
    downloadObserver.observe(box.ownerDocument.body, {childList: true, subtree: true});
    try {
      const job = await plugin.api.call<ModelDownload>('/models/pull', {model});
      await showDownload(job, token);
    } catch (error) {
      if (!currentDownload(token)) return;
      downloadStatus.textContent = `Download failed: ${errorMessage(error)} Retry with Download model.`;
      downloadProgress.hidden = true;
      stopDownloadView();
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
  downloadName.addEventListener('input', updateControls);
  downloadButton.addEventListener('click', () => void startDownload());
  regenerate?.addEventListener('click', () => {
    if ((!selected && !coding && !apiMode()) || saving || controller?.busy) return;
    saving = true; updateControls();
    void controller!.perform('regenerate', selected ? {model: selected} : {}).finally(() => { saving = false; updateControls(); });
  });
  host.addEventListener('mq-provider-change', () => {
    clearDownloadTimer();
    void load();
    if (!apiMode() && downloading && downloadJob) void showDownload(downloadJob, downloadRevision).catch(error => {
      downloadStatus.textContent = errorMessage(error); stopDownloadView();
    });
  });
  renderOptions();
  void load();
  return box;
}
