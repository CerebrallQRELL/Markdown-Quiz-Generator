/** Sidebar presentation; SessionController owns the quiz state. */
import { renderResetControls } from '../settings/serviceSettings';
// Import dependencies from ../settings/modelPicker.
import { renderRegeneration } from '../settings/modelPicker';
// Import dependencies from obsidian.
import { ItemView, WorkspaceLeaf } from 'obsidian';
// Import types from ../main.
import type QuizPlugin from '../main';
// Import dependencies from ../backend/api.
import { errorMessage } from '../backend/api';
// Import dependencies from ../quiz/filters.
import { selection, renderFilters } from '../quiz/filters';
// Import dependencies from ./questionRenderers.
import { renderCoding, renderMultipleChoice, renderSessionError } from './questionRenderers';
// Import types from ../types.
import type { Catalog, Health, RegenerationStatus } from '../types';
// Import types from ../quiz/session.
import type { SessionController } from '../quiz/session';

// Initialize VIEW_TYPE from 'markdown-quiz-view'.
export const VIEW_TYPE = 'markdown-quiz-view';
// Define the quiz view implementation.
export class QuizView extends ItemView {
  // Track controller.
  private controller: SessionController;
  // Track catalog.
  private catalog: Catalog | null = null;
  // Track health.
  private health: Health | null = null;
  private healthEl?: HTMLElement;
  private healthPoll?: number;
  // Track error.
  private error = '';
  // Track alive.
  private alive = true;
  // Track connecting.
  private connecting = false;
  private refreshRequested = false;
  // Track unsubscribe.
  private unsubscribe?: () => void;
  // Track dispose question.
  private disposeQuestion?: () => void;
  // Track countdown.
  private countdown?: number;
  // Track countdown question.
  private countdownQuestion = '';
  // Track deadline.
  private deadline = 0;
  // Track count revision.
  private countRevision = 0;
  // Track count message.
  private countMessage = '';
  // Track count el.
  private countEl?: HTMLElement;
  // Track start button.
  private startButton?: HTMLButtonElement;
  // Track update tag controls.
  private updateTagControls?: (tags: string[]) => void;
  // Track statistics.
  private statistics?: {details: HTMLDetailsElement; text: HTMLParagraphElement};
  // Track generation status.
  private generationStatus: RegenerationStatus | null = null;
  // Track generation status el.
  private generationStatusEl?: HTMLElement;
  // Track generation revision.
  private generationRevision = 0;
  // Track generation poll.
  private generationPoll?: number;
  // Initialize this instance from the supplied arguments.
  constructor(leaf: WorkspaceLeaf, private plugin: QuizPlugin) { super(leaf); this.controller = plugin.session('sidebar'); }
  // Current only.
  get currentOnly() { return this.plugin.settings.currentOnly; }
  set currentOnly(value: boolean) { this.plugin.settings.currentOnly = value; }
  // Due only.
  get dueOnly() { return this.plugin.settings.dueOnly; }
  set dueOnly(value: boolean) { this.plugin.settings.dueOnly = value; }
  // Get view type.
  getViewType() { return VIEW_TYPE; }
  // Get display text.
  getDisplayText() { return 'Quiz'; }
  // Get icon.
  getIcon() { return 'brain'; }
  // On open.
  async onOpen() {
    // Update this.alive.
    this.alive = true; this.contentEl.addClass('mq-pane'); this.contentEl.tabIndex = 0;
    // Update this.unsubscribe.
    this.unsubscribe = this.controller.subscribe(() => this.render());
    // Call this.registerDomEvent with this.contentEl.
    this.registerDomEvent(this.contentEl, 'keydown', event => {
      // Take this branch when (event.target as HTMLElement).closest('button, summary, input, t….
      if ((event.target as HTMLElement).closest('button, summary, input, textarea, select, [contenteditable="true"]') || event.ctrlKey || event.metaKey || event.altKey) return;
      // Initialize q from this.controller.state?.question.
      const q = this.controller.state?.question;
      // Take this branch when !q || this.controller.busy.
      if (!q || this.controller.busy) return;
      // Take this branch when event.key === 'Enter' && q.completed.
      if (event.key === 'Enter' && q.completed) { event.preventDefault(); void this.controller.perform('next'); }
      // Take this branch when q.type !== 'multiple-choice' || q.completed.
      if (q.type !== 'multiple-choice' || q.completed) return;
      // Initialize index from ['1a', '2b', '3c', '4d'].findIndex(…).
      const index = ['1a', '2b', '3c', '4d'].findIndex(keys => event.key.length === 1 && keys.includes(event.key.toLowerCase()));
      // Take this branch when index >= 0.
      if (index >= 0) { event.preventDefault(); void this.controller.answer({answer_id: q.answers[index].id}); }
    });
    // Call this.render.
    this.render();
    // Take this branch when this.app.workspace.layoutReady.
    if (this.app.workspace.layoutReady) await this.refresh();
    else this.app.workspace.onLayoutReady(() => { if (this.alive) void this.refresh(); });
  }
  // On close.
  async onClose() {
    // Update this.alive.
    this.alive = false; this.unsubscribe?.(); this.disposeQuestion?.();
    window.clearTimeout(this.healthPoll);
    // Call this.stopGenerationPolling.
    this.stopGenerationPolling(); this.generationRevision++;
    // Take this branch when this.countdown.
    if (this.countdown) window.clearInterval(this.countdown);
    // Update this.countdown.
    this.countdown = undefined; this.countdownQuestion = ''; this.countRevision++;
  }
  // Note changed.
  noteChanged() { if (!this.controller.state && this.currentOnly) void this.updateCount(); }
  // Refresh tags.
  async refreshTags() {
    // Wait for Promise.all with the listed values.
    await Promise.all([this.updateGenerationStatus(), this.updateCount()]);
  }
  // Refresh.
  async refresh() {
    // Take this branch when this.connecting.
    if (this.connecting) { this.refreshRequested = true; return; }
    window.clearTimeout(this.healthPoll);
    // Call this.stopGenerationPolling.
    this.stopGenerationPolling(); this.generationRevision++; this.generationStatus = null;
    // Update this.connecting.
    this.connecting = true; this.error = ''; this.render();
    // Ensure cleanup runs on every exit.
    try {
      // Update this.health.
      this.health = await this.plugin.api.health();
      // Wait for this.plugin.ensureInitialized.
      await this.plugin.ensureInitialized();
      // Wait for this.controller.restore.
      if (this.controller.state && this.controller.error) await this.controller.perform('resume');
      else await this.controller.restore();
      // Wait for Promise.all with [this.updateCount(), this.updateGenerationStatus()].
      await Promise.all([this.updateCount(), this.updateGenerationStatus()]);
    } catch (error) { this.error = errorMessage(error); this.health = null; }
    finally {
      this.connecting = false; this.render(); this.scheduleHealthCheck();
      if (this.refreshRequested && this.alive) {
        this.refreshRequested = false;
        void this.refresh();
      }
    }
  }

  private scheduleHealthCheck() {
    if (!this.alive || !this.health) return;
    this.healthPoll = window.setTimeout(() => void this.checkHealth(), this.health.ollama ? 30_000 : 5_000);
  }

  private async checkHealth() {
    const previous = this.health;
    try {
      const health = await this.plugin.api.health(true);
      if (this.alive && !this.connecting && this.health === previous) {
        this.health = health;
        this.paintHealth();
      }
    } catch {
      // A connection change or restart can interrupt the probe.
    } finally {
      if (!this.connecting) {
        window.clearTimeout(this.healthPoll);
        this.scheduleHealthCheck();
      }
    }
  }

  private paintHealth() {
    if (!this.healthEl) return;
    const health = this.health;
    if (!health) {
      this.healthEl.textContent = 'Backend offline';
      return;
    }
    let ollama = health.ollama ? 'Ollama ready' : 'Ollama unreachable';
    if (health.ollama_status === 'model_missing') {
      ollama = health.ollama_model ? `Ollama model missing (${health.ollama_model})` : 'Ollama model missing';
    } else if (!health.ollama && !health.ollama_status) {
      ollama = 'Ollama unavailable';
    }
    this.healthEl.textContent = `Connected · ${ollama} · Sandbox ${health.sandbox ? 'ready' : 'unavailable'}`;
  }
  // Start.
  async start(missed?: string[]) {
    // Take this branch when this.controller.state && !this.controller.state.complete.
    if (this.controller.state && !this.controller.state.complete) return;
    // Initialize filters from selection(this.plugin).
    const filters = selection(this.plugin);
    // Take this branch when filters.date_from && filters.date_to && filters.date_from > filt….
    if (filters.date_from && filters.date_to && filters.date_from > filters.date_to) { this.error = 'From must be on or before Through.'; this.render(); return; }
    // Take this branch when this.currentOnly && !filters.source_file.
    if (this.currentOnly && !filters.source_file) { this.error = 'Open a Markdown note first.'; this.render(); return; }
    // Take this branch when missed.
    if (missed) { filters.question_ids = missed; filters.length = 'all'; filters.due_only = false; }
    // Wait for this.controller.start with filters.
    await this.controller.start(filters);
  }
  // Update count.
  private async updateCount() {
    // Initialize revision from ++this.countRevision.
    const revision = ++this.countRevision;
    // Initialize filters from selection(this.plugin).
    const filters = selection(this.plugin);
    // Update this.catalog.
    this.catalog = null; this.showCount('Checking matching questions…');
    // Take this branch when this.currentOnly && !filters.source_file.
    if (this.currentOnly && !filters.source_file) { this.showCount('Open a Markdown note for Current note only.'); return; }
    // Take this branch when filters.date_from && filters.date_to && filters.date_from > filt….
    if (filters.date_from && filters.date_to && filters.date_from > filters.date_to) { this.showCount('From must be on or before Through.'); return; }
    // Handle errors raised by this operation.
    try {
      // Initialize catalog from await this.plugin.api.catalog(filters).
      let catalog = await this.plugin.api.catalog(filters);
      // Take this branch when revision !== this.countRevision || !this.alive.
      if (revision !== this.countRevision || !this.alive) return;
      // Initialize surviving from catalog.selection.
      const surviving = catalog.selection;
      // Define the unchanged callback.
      const unchanged = (left: string[], right: string[]) =>
        left.length === right.length && left.every((tag, index) => tag === right[index]);
      // The backend resolves Unicode tag identity and can report a tag removed by a vault edit.
      // Apply the reply only if another pane has not changed these filters since the request.
      if (surviving && this.plugin.settings.quizType === filters.quiz_type
        && unchanged(this.plugin.selectedTags, filters.tags)
        && unchanged(this.plugin.settings.excludeTags, filters.exclude_tags)
        && (!unchanged(surviving.tags, filters.tags) || !unchanged(surviving.exclude_tags, filters.exclude_tags))) {
        // Update this.plugin.selectedTags.
        this.plugin.selectedTags = surviving.tags;
        // Update this.plugin.settings.excludeTags.
        this.plugin.settings.excludeTags = surviving.exclude_tags;
        void this.plugin.saveSettings();
        // Call this.updateTagControls with catalog.tags.
        this.updateTagControls?.(catalog.tags);
        // The count in the first reply still corresponds to the original request.
        catalog = await this.plugin.api.catalog({...filters, ...surviving});
        // Take this branch when revision !== this.countRevision || !this.alive.
        if (revision !== this.countRevision || !this.alive) return;
      }
      // Call this.updateTagControls with catalog.tags.
      this.updateTagControls?.(catalog.tags);
      // Update this.catalog.
      this.catalog = catalog; this.showCount();
    } catch (error) { if (revision === this.countRevision) this.showCount(errorMessage(error)); }
  }
  // Show count.
  private showCount(message?: string) {
    // Take this branch when message !== undefined.
    if (message !== undefined) this.countMessage = message;
    else if (this.catalog) this.countMessage = '';
    // Take this branch when this.countEl.
    if (this.countEl) this.countEl.textContent = this.countMessage || (this.catalog?.count ? `${this.catalog.count} questions available`
      : 'No questions match these filters. Add #quiz to notes you want to include, then Rescan vault.');
    // Take this branch when this.startButton.
    if (this.startButton) this.startButton.disabled = !this.catalog?.count || this.controller.busy || this.connecting;
    // Take this branch when this.statistics.
    if (this.statistics) {
      // Initialize stats from this.catalog?.stats.
      const stats = this.catalog?.stats;
      // Update this.statistics.details.hidden.
      this.statistics.details.hidden = !stats;
      // Take this branch when stats.
      if (stats) this.statistics.text.textContent = `Due: ${stats.due} · Mastered: ${stats.mastered} · Learning: ${stats.learning} · New: ${stats.new}`;
    }
  }
  // Stop generation polling.
  private stopGenerationPolling() {
    // Take this branch when this.generationPoll !== undefined.
    if (this.generationPoll !== undefined) window.clearTimeout(this.generationPoll);
    // Update this.generationPoll.
    this.generationPoll = undefined;
  }
  // Update generation status.
  private async updateGenerationStatus() {
    // Call this.stopGenerationPolling.
    this.stopGenerationPolling();
    // Take this branch when !this.alive || !this.health?.capabilities?.includes('note-regene….
    if (!this.alive || !this.health?.capabilities?.includes('note-regeneration-v1')) return;
    // Initialize revision from ++this.generationRevision.
    const revision = ++this.generationRevision;
    // Handle errors raised by this operation.
    try {
      // Initialize status from await this.plugin.api.call<RegenerationStatus>('/sync/status').
      const status = await this.plugin.api.call<RegenerationStatus>('/sync/status', undefined, true);
      // Take this branch when !this.alive || revision !== this.generationRevision.
      if (!this.alive || revision !== this.generationRevision) return;
      // Take this branch when ![status.pending, status.failed, status.ready, status.waiting ??….
      if (![status.pending, status.failed, status.ready, status.waiting ?? 0].every(value => Number.isSafeInteger(value) && value >= 0)) {
        // Report the failure to the caller.
        throw new Error('Invalid question generation status.');
      }
      // Update this.generationStatus.
      this.generationStatus = status;
      // Call this.paintGenerationStatus.
      this.paintGenerationStatus();
      // A busy queue needs progress checks. Note events or the retry button wake an idle panel.
      if (status.pending) this.generationPoll = window.setTimeout(() => void this.updateGenerationStatus(), 1000);
    } catch {
      // Take this branch when !this.alive || revision !== this.generationRevision.
      if (!this.alive || revision !== this.generationRevision) return;
      // Update this.generationStatus.
      this.generationStatus = null;
      // Call this.paintGenerationStatus.
      this.paintGenerationStatus();
    }
  }
  // Paint generation status.
  private paintGenerationStatus() {
    // Initialize element from this.generationStatusEl.
    const element = this.generationStatusEl;
    // Take this branch when !element.
    if (!element) return;
    // Initialize status from this.generationStatus.
    const status = this.generationStatus;
    // Clear the contents of element.
    element.empty();
    // Update element.hidden.
    element.hidden = !status || !(status.pending || status.failed || status.ready || status.waiting);
    // Take this branch when !status || element.hidden.
    if (!status || element.hidden) return;
    // Add a 'p' element to element.
    element.createEl('p', {
      // Supply text for the enclosing object.
      text: `Questions preparing: ${status.pending} · Ready: ${status.ready} · Failed: ${status.failed}`
        + (status.waiting ? ` · Awaiting generation: ${status.waiting}` : ''),
      // Supply attr for the enclosing object.
      attr: {role: 'status'},
    });
    // Take this branch when status.failed || status.waiting.
    if (status.failed || status.waiting) {
      // Initialize label from status.failed ? 'Retry question generation' : 'Prepare pending q….
      const label = status.failed ? 'Retry question generation' : 'Prepare pending questions';
      // Initialize retry from this.button(…).
      const retry = this.button(element, label, () => {
        // Update retry.disabled.
        retry.disabled = true;
        void this.plugin.api.call('/sync/retry', {}).then(() => this.updateGenerationStatus(), error => {
          // Update retry.disabled.
          retry.disabled = false;
          // Add a 'p' element to element.
          element.createEl('p', {text: errorMessage(error), attr: {role: 'alert'}});
        });
      });
    }
  }
  // Button.
  private button(parent: HTMLElement, text: string, callback: () => void) {
    // Initialize button from parent.createEl('button', {text}).
    const button = parent.createEl('button', {text}); button.disabled = this.controller.busy || this.connecting;
    // Handle 'click' events on button.
    button.addEventListener('click', callback); return button;
  }
  // Home.
  private home() {
    // Initialize el from this.contentEl.
    const el = this.contentEl, settings = this.plugin.settings;
    // Initialize group from el.createEl('fieldset', {cls: 'mq-quiz-type'}).
    const group = el.createEl('fieldset', {cls: 'mq-quiz-type'}); group.createEl('legend', {text: 'Quiz type'});
    // Process each entry from [['multiple-choice', 'Multiple Choice'], ['coding', 'Coding']] a….
    for (const [value, text] of [['multiple-choice', 'Multiple Choice'], ['coding', 'Coding']] as const) {
      // Initialize label from group.createEl('label').
      const label = group.createEl('label'); const input = label.createEl('input', {type: 'radio', attr: {name: 'mq-quiz-type', value}});
      // Update input.checked.
      input.checked = settings.quizType === value; label.createSpan({text});
      // Handle 'change' events on input.
      input.addEventListener('change', () => {
        // Update settings.quizType.
        settings.quizType = value; this.catalog = null;
        void this.plugin.saveSettings(); this.render(); void this.updateCount();
      });
    }
    // Update this.updateTagControls.
    this.updateTagControls = renderFilters(el, this.plugin, this.catalog?.tags ?? [], () => void this.updateCount());
    // Update this.countEl.
    this.countEl = el.createEl('p', {attr: {role: 'status'}});
    // Update this.startButton.
    this.startButton = this.button(el, 'Start quiz', () => void this.start()); this.startButton.addClass('mod-cta');
    // Initialize details from el.createEl('details').
    const details = el.createEl('details'); details.createEl('summary', {text: 'Statistics for matching questions'});
    // Update this.statistics.
    this.statistics = {details, text: details.createEl('p')}; this.showCount();
  }

  private renderVaultControls() {
    const footer = this.contentEl.createDiv({cls: 'mq-vault-controls'});
    this.button(footer, 'Rescan vault', () => void this.plugin.fullSync().then(() => this.refreshTags()).catch(error => {
      this.error = errorMessage(error);
      this.render();
    }));
    if (this.health?.capabilities?.includes('note-regeneration-v1')) {
      this.generationStatusEl = footer.createDiv({attr: {'aria-label': 'Question generation'}});
      this.paintGenerationStatus();
    }
  }

  // Refresh the view from the current state.
  private render() {
    // Take this branch when !this.alive.
    if (!this.alive) return;
    // Call this.disposeQuestion.
    this.disposeQuestion?.(); this.disposeQuestion = undefined;
    // Initialize el from this.contentEl.
    const el = this.contentEl, focused = el.contains(el.ownerDocument.activeElement);
    // Clear the contents of el.
    el.empty(); this.countEl = undefined; this.startButton = undefined;
    // Update this.updateTagControls.
    this.updateTagControls = undefined; this.statistics = undefined; this.generationStatusEl = undefined;
    // Add a 'h2' element to el.
    el.createEl('h2', {text: 'Quiz'});
    // Call el.createDiv with the configured fields.
    this.healthEl = el.createDiv({cls: 'mq-status', attr: {role: 'status'}});
    this.paintHealth();
    renderResetControls(el, this.plugin);
    // Take this branch when !this.health.
    if (!this.health) this.button(el, this.plugin.settings.connectionMode === 'server' ? 'Connect to server' : 'Start backend', () => void this.plugin.startBackend().then(() => this.refresh()).catch(error => { this.error = errorMessage(error); this.render(); }));
    // Initialize error from renderSessionError(…).
    const error = renderSessionError(el, this.controller, this.error, this.controller.busy || this.connecting);
    // Take this branch when error.
    if (error) {
      // Call this.button with el.
      this.button(el, 'Reconnect', () => void this.refresh());
    }
    // Take this branch when this.controller.busy || this.connecting.
    if (this.controller.busy || this.connecting) el.createEl('p', {text: 'Working…', attr: {role: 'status'}});
    // Initialize state from this.controller.state.
    const state = this.controller.state;
    // Take this branch when !state.
    if (!state) { this.home(); this.renderVaultControls(); return; }
    // Take this branch when state.notice.
    if (state.notice) el.createEl('p', {text: state.notice, attr: {role: 'status'}});
    // Take this branch when state.complete.
    if (state.complete) {
      // Add a 'h3' element to el.
      el.createEl('h3', {text: 'Quiz complete'});
      // Initialize p from state.progress.
      const p = state.progress;
      // Add a 'p' element to el.
      el.createEl('p', {text: `${p.correct}/${p.answered} correct · ${p.percent}% · First try: ${p.first_correct} · After retry: ${p.retry_correct} · Incorrect/skipped: ${p.incorrect}`});
      // Take this branch when p.missed.length.
      if (p.missed.length) this.button(el, 'Practice missed questions', () => void this.start(p.missed));
    } else if (state.question) {
      // Initialize q from state.question.
      const q = state.question;
      // Add a 'p' element to el.
      el.createEl('p', {text: `Question ${state.index + 1}${state.total === null ? '' : ` of ${state.total}`}`});
      // Initialize progress from el.createEl('progress', {attr: {'aria-label': 'Quiz progress'}}).
      const progress = el.createEl('progress', {attr: {'aria-label': 'Quiz progress'}});
      // Update progress.max.
      progress.max = state.total ?? state.index + 1; progress.value = state.progress.answered;
      // Add a 'small' element to el.
      el.createEl('small', {text: `First try: ${state.progress.first_correct} · After retry: ${state.progress.retry_correct} · Incorrect: ${state.progress.incorrect}`});
      // Take this branch when q.type === 'coding'.
      if (q.type === 'coding') this.disposeQuestion = renderCoding(el, this.controller);
      else renderMultipleChoice(el, this.controller);
      // Take this branch when q.completed.
      if (q.completed) {
        // Take this branch when q.type === 'multiple-choice'.
        if (q.type === 'multiple-choice') {
          // Take this branch when this.countdownQuestion !== q.question_id.
          if (this.countdownQuestion !== q.question_id) {
            // Take this branch when this.countdown.
            if (this.countdown) window.clearInterval(this.countdown);
            // Update this.countdownQuestion.
            this.countdownQuestion = q.question_id; this.deadline = Date.now() + 5000;
            // Update this.countdown.
            this.countdown = window.setInterval(() => {
              // Take this branch when !this.alive || this.controller.state?.question?.question_id !== ….
              if (!this.alive || this.controller.state?.question?.question_id !== q.question_id) return;
              // Initialize left from Math.max(0, Math.ceil((this.deadline - Date.now()) / 1000)).
              const left = Math.max(0, Math.ceil((this.deadline - Date.now()) / 1000));
              // Initialize output from this.contentEl.querySelector('.mq-countdown').
              const output = this.contentEl.querySelector('.mq-countdown'); if (output) output.textContent = `Next question in ${left}…`;
              // Take this branch when !left && !this.controller.busy.
              if (!left && !this.controller.busy) {
                // Call window.clearInterval with this.countdown.
                window.clearInterval(this.countdown); this.countdown = undefined;
                void this.controller.perform('next');
              }
            }, 200);
          }
          // Add a 'p' element to el.
          el.createEl('p', {cls: 'mq-countdown', text: `Next question in ${Math.max(0, Math.ceil((this.deadline - Date.now()) / 1000))}…`, attr: {role: 'status'}});
        }
        // Call this.button with el.
        this.button(el, 'Next now', () => { if (this.countdown) window.clearInterval(this.countdown); this.countdown = undefined; void this.controller.perform('next'); });
      } else {
        // Take this branch when !error.
        if (!error) this.button(el, 'Skip question', () => void this.controller.perform('skip'));
      }
      // Call renderRegeneration with el.
      renderRegeneration(el, this.controller);
      // Call this.button with el.
      this.button(el, 'Open source note', () => void this.plugin.openSource(q.source_file, q.source_line));
    }
    // Call this.button with el.
    this.button(el, 'Start over', () => {
      // Take this branch when this.countdown.
      if (this.countdown) window.clearInterval(this.countdown); this.countdown = undefined; this.countdownQuestion = '';
      void this.controller.reset().then(() => this.updateCount()).then(() => this.render());
    });
    this.renderVaultControls();
    // Take this branch when focused.
    if (focused) el.focus({preventScroll: true});
  }
}
