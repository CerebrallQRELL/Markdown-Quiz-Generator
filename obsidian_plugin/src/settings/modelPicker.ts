/** Model preferences and shared model/regeneration controls. */
// Import types from ../types.
import type { ModelDownload, ModelsResponse, QuizType, Settings } from '../types';
// Import types from ../main.
import type QuizPlugin from '../main';
// Import types from ../quiz/session.
import type { SessionController } from '../quiz/session';
// Import dependencies from ../backend/api.
import { errorMessage } from '../backend/api';

// Model for.
export function modelFor(settings: Settings, type: QuizType): string {
  // Return settings.quizModels?.[type] || settings.ollamaModel.
  return settings.quizModels?.[type] || settings.ollamaModel;
}

// Set model for.
export function setModelFor(settings: Settings, type: QuizType, model: string) {
  // Update settings.quizModels.
  settings.quizModels = {...settings.quizModels, [type]: model};
}

/** Regenerate an unanswered question with the preferences saved in Settings. */
export function renderRegeneration(host: HTMLElement, controller: SessionController) {
  const question = controller.state?.question;
  if (!question || question.completed || question.attempts?.length) return;
  const button = host.createEl('button', {text: 'Regenerate question'});
  if (question.type === 'multiple-choice') button.title = 'Generate three new distractors for this question';
  button.disabled = controller.busy;
  button.addEventListener('click', () => void controller.perform('regenerate'));
}

/** Manage the installed models and optional downloads for one quiz type in Settings. */
export function renderModelPicker(host: HTMLElement, plugin: QuizPlugin, type: QuizType = 'multiple-choice') {
  // Initialize section from host.createEl('details', {cls: 'mq-generation-settings'}).
  const section = host.createEl('details', {cls: 'mq-generation-settings'});
  // Initialize collapseKey from `generation-${type}`.
  const collapseKey = `generation-${type}`;
  // Update section.open.
  section.open = plugin.settings.collapsed?.[collapseKey] === false;
  // Add a 'summary' element to section.
  section.createEl('summary', {text: type === 'coding' ? 'Coding generation settings' : 'Multiple-choice generation settings'});
  // Handle 'toggle' events on section.
  section.addEventListener('toggle', () => {
    // Update plugin.settings.collapsed.
    plugin.settings.collapsed = {...plugin.settings.collapsed, [collapseKey]: !section.open};
    void plugin.saveSettings();
  });
  // Update host.
  const settingsHost = host;
  host = section.createDiv();
  // Initialize title from type === 'coding' ? 'Coding model' : 'Multiple Choice model'.
  const title = type === 'coding' ? 'Coding model' : 'Multiple Choice model';
  // Initialize box from host.createDiv({cls: 'mq-model-picker'}).
  const box = host.createDiv({cls: 'mq-model-picker'});
  // Initialize label from box.createEl('label', {cls: 'mq-field'}).
  const label = box.createEl('label', {cls: 'mq-field'});
  // Call label.createSpan with {text: title}.
  label.createSpan({text: title});
  // Initialize select from label.createEl('select', {attr: {'aria-label': title}}).
  const select = label.createEl('select', {attr: {'aria-label': title}});
  const downloadSelected = box.createEl('button', {text: 'Download selected model', attr: {'aria-label': 'Download selected model'}});
  downloadSelected.hidden = true;
  // Initialize status from box.createEl('small', {attr: {role: 'status'}}).
  const status = box.createEl('small', {attr: {role: 'status'}});
  // Initialize refresh from box.createEl('button', {text: 'Refresh models'}).
  const refresh = box.createEl('button', {text: 'Refresh models'});
  // Initialize downloads from box.createDiv({cls: 'mq-model-download'}).
  const downloads = box.createEl('details', {cls: 'mq-model-download'});
  downloads.createEl('summary', {text: 'Download additional models'});
  // Offer quantized models that fit individually on an 8 GB RTX 3070.
  const family = type === 'coding' ? 'qwen2.5-coder' : 'qwen2.5';
  const versionTitle = type === 'coding' ? 'Coding model version' : 'Multiple-choice model version';
  const versionLabel = downloads.createEl('label', {cls: 'mq-field', text: versionTitle});
  const version = versionLabel.createEl('select', {attr: {'aria-label': versionTitle}});
  version.createEl('option', {value: '', text: 'Choose a download or enter a model name'});
  const presets: string[] = [];
  for (const [size, disk] of [['1.5b', '986 MB'], ['3b', '1.9 GB'], ['7b', '4.7 GB']]) {
    const tag = `${family}:${size}`;
    presets.push(tag);
    version.createEl('option', {value: tag, text: `${tag} (${disk})`});
  }
  // Initialize downloadLabel from downloads.createEl(…).
  const downloadLabel = downloads.createEl('label', {cls: 'mq-field', text: 'Model to download'});
  // Initialize downloadName from downloadLabel.createEl(…).
  const downloadName = downloadLabel.createEl('input', {type: 'text', attr: {
    // Supply 'aria-label' for the enclosing object.
    'aria-label': 'Model to download', placeholder: 'e.g. qwen3.5:9b', autocomplete: 'off'
  }});
  // Initialize downloadButton from downloads.createEl('button', {text: 'Download model'}).
  const downloadButton = downloads.createEl('button', {text: 'Download model'});
  // Initialize downloadStatus from downloads.createEl(…).
  const downloadStatus = downloads.createEl('small', {attr: {role: 'status', 'aria-live': 'polite'}});
  // Initialize downloadProgress from downloads.createEl(…).
  const downloadProgress = downloads.createEl('progress', {attr: {'aria-label': 'Model download progress'}});
  // Update downloadProgress.hidden.
  downloadProgress.hidden = true;
  // Add a 'small' element to downloads.
  downloads.createEl('small', {text: 'Downloads run on the connected Ollama service and may use several GB. A completed download is selected for this quiz type.'});
  // Initialize coding from type === 'coding'.
  const coding = type === 'coding';
  // Define the api mode callback.
  const apiMode = () => coding ? !!plugin.settings.codingApiModel : plugin.settings.generationProvider === 'api';
  // Initialize selected from modelFor(plugin.settings, type) || ''.
  let selected = modelFor(plugin.settings, type) || '';
  // Initialize installed from [].
  let installed: string[] = [];
  let modelListLoaded = false;
  let pendingModel = '';
  // Initialize loading from false.
  let loading = false;
  // Initialize revision from 0.
  let revision = 0;
  // Initialize downloading from false.
  let downloading = false;
  // Initialize downloadRevision from 0.
  let downloadRevision = 0;
  // Reserve downloadJob for the result.
  let downloadJob: ModelDownload | undefined;
  // Reserve downloadTimer for the result.
  let downloadTimer: number | undefined;
  // Reserve downloadObserver for the result.
  let downloadObserver: MutationObserver | undefined;
  box.createEl('small', {text: type === 'multiple-choice'
    ? 'Regenerate an unanswered question to replace its three distractors using this model.'
    : 'Start a new quiz or regenerate an unanswered coding question to apply changes.'});
  // Take this branch when coding.
  if (coding) {
    // Initialize variation from box.createEl('label', {cls: 'mq-field'}).
    const variation = box.createEl('label', {cls: 'mq-field'});
    // Initialize checkbox from variation.createEl('input', {type: 'checkbox'}).
    const checkbox = variation.createEl('input', {type: 'checkbox'});
    // Update checkbox.checked.
    checkbox.checked = !!plugin.settings.codingModelVariations;
    // Call variation.createSpan with {text: 'Use the selected model for fill-in-the-blank variations'}.
    variation.createSpan({text: 'Use the selected model for fill-in-the-blank variations'});
    // Handle 'change' events on checkbox.
    checkbox.addEventListener('change', () => {
      // Update plugin.settings.codingModelVariations.
      plugin.settings.codingModelVariations = checkbox.checked;
      void plugin.saveSettings();
    });
  }

  // Update controls.
  function updateControls() {
    const disabled = downloading && !apiMode();
    // Update downloads.hidden.
    downloads.hidden = apiMode();
    // Update select.disabled.
    select.disabled = !modelListLoaded && !apiModels().length;
    downloadSelected.hidden = apiMode() || !pendingModel || !modelListLoaded;
    downloadSelected.disabled = disabled;
    // Update refresh.disabled.
    refresh.disabled = disabled || loading;
    // Update downloadName.disabled.
    downloadName.disabled = disabled;
    // Lock the version along with the active download.
    version.disabled = disabled;
    downloadLabel.hidden = !!version.value;
    // Update downloadButton.disabled.
    downloadButton.disabled = disabled || !downloadName.value.trim();
  }
  // Render options.
  const apiModels = () => plugin.settings.apiModels ?? [];
  function renderOptions() {
    // Clear the contents of select.
    select.empty();
    if (!modelListLoaded || (!selected && !apiMode())) {
      select.createEl('option', {value: '', text: 'Choose an installed model'}).disabled = true;
    }
    for (const model of installed) select.createEl('option', {value: model, text: `${model} · Installed`});
    if (modelListLoaded) {
      const missing = [selected, ...presets].filter(model => model && !installed.includes(model));
      for (const model of new Set(missing)) {
        select.createEl('option', {value: model, text: `${model} · Not installed`});
      }
    }
    for (const name of apiModels()) select.createEl('option', {value: 'api::' + name, text: 'API · ' + name});
    select.value = apiMode() ? 'api::' + (coding ? plugin.settings.codingApiModel : plugin.settings.apiModel)
      : pendingModel || (modelListLoaded ? selected : '');
    pendingModel = modelListLoaded && !apiMode() && select.value && !installed.includes(select.value) ? select.value : '';
    // Remove installed presets from the optional download list.
    for (const option of Array.from(version.options)) {
      option.hidden = installed.includes(option.value);
      option.disabled = option.hidden;
    }
    if (installed.includes(version.value)) {
      version.value = '';
      downloadName.value = '';
    }
    updateControls();
  }
  // Load.
  async function load() {
    // Initialize requestRevision from ++revision.
    const requestRevision = ++revision;
    // Update loading.
    loading = true;
    // Call updateControls.
    updateControls();
    // Update status.textContent.
    status.textContent = 'Loading installed models…';
    // Ensure cleanup runs on every exit.
    try {
      // Initialize {models} from await plugin.api.call<ModelsResponse>('/models').
      const {models} = await plugin.api.call<ModelsResponse>('/models');
      // Take this branch when requestRevision !== revision.
      if (requestRevision !== revision) return;
      // Update installed.
      installed = [...new Set(models)];
      modelListLoaded = true;
      // Call renderOptions.
      renderOptions();
      // Update status.textContent.
      status.textContent = installed.length ? 'Models from the connected Ollama service.'
        : 'No installed models. Download a model below, then refresh.';
    } catch (error) {
      // Take this branch when requestRevision !== revision.
      if (requestRevision !== revision) return;
      // Update status.textContent.
      installed = [];
      modelListLoaded = false;
      pendingModel = '';
      renderOptions();
      status.textContent = `Could not load Ollama models: ${errorMessage(error)} Start Ollama and refresh.`;
    } finally {
      // Take this branch when requestRevision === revision.
      if (requestRevision === revision) { loading = false; updateControls(); }
    }
  }
  // Clear download timer.
  function clearDownloadTimer() {
    // Take this branch when downloadTimer !== undefined.
    if (downloadTimer !== undefined) window.clearTimeout(downloadTimer);
    // Update downloadTimer.
    downloadTimer = undefined;
  }
  // Stop download view.
  function stopDownloadView() {
    // Call clearDownloadTimer.
    clearDownloadTimer();
    // Call downloadObserver?.disconnect.
    downloadObserver?.disconnect();
    // Update downloadObserver.
    downloadObserver = undefined;
    // Update downloading.
    downloading = false;
    // Call updateControls.
    updateControls();
  }
  // Current download.
  function currentDownload(token: number) {
    // Return token === downloadRevision && box.isConnected.
    return token === downloadRevision && box.isConnected;
  }
  // Schedule download poll.
  function scheduleDownloadPoll(token: number) {
    // Call clearDownloadTimer.
    clearDownloadTimer();
    // Take this branch when !currentDownload(token) || apiMode().
    if (!currentDownload(token) || apiMode()) return;
    // Update downloadTimer.
    downloadTimer = window.setTimeout(() => void pollDownload(token), 1000);
  }
  // Show download.
  async function showDownload(job: ModelDownload, token: number) {
    // Take this branch when !currentDownload(token).
    if (!currentDownload(token)) return;
    // Update downloadJob.
    downloadJob = job;
    // Keep the job available for resuming its view, but never change an API
    // selection or display a stale Ollama result after switching providers.
    if (apiMode()) return;
    // Take this branch when job.status === 'error'.
    if (job.status === 'error') {
      // Update downloadStatus.textContent.
      downloadStatus.textContent = `Download failed: ${job.error || job.message}. Retry with Download model.`;
      // Update downloadProgress.hidden.
      downloadProgress.hidden = true;
      // Call stopDownloadView.
      stopDownloadView();
      // Finish this operation early.
      return;
    }
    // Take this branch when job.status === 'complete'.
    if (job.status === 'complete') {
      // Update downloadStatus.textContent.
      downloadStatus.textContent = `${job.model} downloaded. Refreshing installed models…`;
      // Initialize {models} from await plugin.api.call<ModelsResponse>('/models').
      const {models} = await plugin.api.call<ModelsResponse>('/models');
      // Take this branch when !currentDownload(token) || apiMode().
      if (!currentDownload(token) || apiMode()) return;
      // Update installed.
      installed = [...new Set(models)];
      modelListLoaded = true;
      // Update selected.
      selected = installed.includes(job.model) ? job.model
        : installed.find(model => model === `${job.model}:latest`) || '';
      if (!selected) throw new Error('Ollama has not listed the downloaded model yet. Refresh models to check again.');
      pendingModel = '';
      // Call setModelFor with plugin.settings.
      setModelFor(plugin.settings, type, selected);
      // Wait for plugin.saveSettings.
      await plugin.saveSettings();
      // Take this branch when !currentDownload(token) || apiMode().
      if (!currentDownload(token) || apiMode()) return;
      // Call renderOptions.
      renderOptions();
      // Update status.textContent.
      status.textContent = 'Models from the connected Ollama service.';
      // Update downloadStatus.textContent.
      downloadStatus.textContent = `${selected} downloaded and selected. Start a new quiz or regenerate to use it.`;
      // Update downloadProgress.hidden.
      downloadProgress.hidden = true;
      // Call stopDownloadView.
      stopDownloadView();
      // Finish this operation early.
      return;
    }
    // Initialize percent from job.total > 0 ? Math.min(100, Math.floor(100 * job.completed / j….
    const percent = job.total > 0 ? Math.min(100, Math.floor(100 * job.completed / job.total)) : null;
    // Update downloadStatus.textContent.
    downloadStatus.textContent = `${job.message || `Downloading ${job.model}`} ${percent === null ? '' : `(${percent}%)`}`.trim();
    // Update downloadProgress.hidden.
    downloadProgress.hidden = percent === null;
    // Take this branch when percent !== null.
    if (percent !== null) { downloadProgress.max = job.total; downloadProgress.value = Math.min(job.completed, job.total); }
    // Call scheduleDownloadPoll with token.
    scheduleDownloadPoll(token);
  }
  // Poll download.
  async function pollDownload(token: number) {
    // Take this branch when !currentDownload(token) || apiMode() || !downloadJob.
    if (!currentDownload(token) || apiMode() || !downloadJob) return;
    // Handle errors raised by this operation.
    try {
      // Initialize job from await plugin.api.call<ModelDownload>(`/models/pull/${encodeURICo….
      const job = await plugin.api.call<ModelDownload>(`/models/pull/${encodeURIComponent(downloadJob.download_id)}`, undefined, true);
      // Wait for showDownload with job.
      await showDownload(job, token);
    } catch (error) {
      // Take this branch when !currentDownload(token).
      if (!currentDownload(token)) return;
      // Update downloadStatus.textContent.
      downloadStatus.textContent = `Could not check the download: ${errorMessage(error)} Retry with Download model to reconnect.`;
      // Update downloadProgress.hidden.
      downloadProgress.hidden = true;
      // Call stopDownloadView.
      stopDownloadView();
    }
  }
  // Start download.
  async function startDownload() {
    // Take this branch when downloading || apiMode().
    if (downloading || apiMode()) return;
    // Initialize model from downloadName.value.trim().
    const model = downloadName.value.trim();
    // Take this branch when !model || model.length > 200 || !/^(?:[A-Za-z0-9][A-Za-z0-9_-]*\….
    if (!model || model.length > 200 || !/^(?:[A-Za-z0-9][A-Za-z0-9_-]*\/)?[A-Za-z0-9][A-Za-z0-9_.-]*(?::[A-Za-z0-9][A-Za-z0-9_.-]*)?$/.test(model)) {
      // Update downloadStatus.textContent.
      downloadStatus.textContent = 'Enter an Ollama model name, such as qwen3.5:9b, without a URL or spaces.';
      // Finish this operation early.
      return;
    }
    // Initialize token from ++downloadRevision.
    const token = ++downloadRevision;
    // Update downloading.
    downloading = true;
    // Update downloadJob.
    downloadJob = undefined;
    // Call updateControls.
    updateControls();
    // Update downloadStatus.textContent.
    downloadStatus.textContent = `Starting download of ${model}…`;
    // Update downloadObserver.
    downloadObserver = new MutationObserver(() => {
      // Take this branch when !box.isConnected.
      if (!box.isConnected) { ++downloadRevision; stopDownloadView(); }
    });
    // Call downloadObserver.observe with box.ownerDocument.body.
    downloadObserver.observe(box.ownerDocument.body, {childList: true, subtree: true});
    // Handle errors raised by this operation.
    try {
      // Initialize job from await plugin.api.call<ModelDownload>('/models/pull', {model}).
      const job = await plugin.api.call<ModelDownload>('/models/pull', {model});
      // Wait for showDownload with job.
      await showDownload(job, token);
    } catch (error) {
      // Take this branch when !currentDownload(token).
      if (!currentDownload(token)) return;
      // Update downloadStatus.textContent.
      downloadStatus.textContent = `Download failed: ${errorMessage(error)} Retry with Download model.`;
      // Update downloadProgress.hidden.
      downloadProgress.hidden = true;
      // Call stopDownloadView.
      stopDownloadView();
    }
  }
  // Handle 'change' events on select.
  select.addEventListener('change', () => {
    if (select.value.startsWith('api::') && apiModels().includes(select.value.slice(5))) {
      pendingModel = '';
      const name = select.value.slice(5);
      if (coding) plugin.settings.codingApiModel = name;
      else {
        plugin.settings.generationProvider = 'api';
        plugin.settings.apiModel = name;
      }
      clearDownloadTimer();
      updateControls();
      void plugin.saveSettings();
      return;
    }
    if (!installed.includes(select.value)) {
      pendingModel = modelListLoaded ? select.value : '';
      updateControls();
      return;
    }
    pendingModel = '';
    if (coding) delete plugin.settings.codingApiModel;
    else plugin.settings.generationProvider = 'ollama';
    updateControls();
    if (downloading && downloadJob) void showDownload(downloadJob, downloadRevision).catch(error => {
      downloadStatus.textContent = errorMessage(error); stopDownloadView();
    });
    selected = select.value;
    setModelFor(plugin.settings, type, selected);
    void plugin.saveSettings();
  });
  refresh.addEventListener('click', () => void load());
  downloadName.addEventListener('input', updateControls);
  // A selection prepares the exact Ollama tag. The download button starts the transfer.
  version.addEventListener('change', () => {
    downloadName.value = version.value;
    updateControls();
  });
  // Handle 'click' events on downloadButton.
  downloadButton.addEventListener('click', () => void startDownload());
  downloadSelected.addEventListener('click', () => {
    if (!pendingModel || downloading || apiMode()) return;
    downloadName.value = pendingModel;
    version.value = presets.includes(pendingModel) ? pendingModel : '';
    downloads.open = true;
    updateControls();
    void startDownload();
  });
  settingsHost.addEventListener('mq-api-models', renderOptions);
  const onBackendConnected = () => {
    if (!box.isConnected) { settingsHost.removeEventListener('mq-backend-connected', onBackendConnected); return; }
    void load();
  };
  settingsHost.addEventListener('mq-backend-connected', onBackendConnected);
  // Call renderOptions.
  renderOptions();
  void load();
  // Return box.
  return box;
}
