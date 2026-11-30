/** Coordinate quiz views with the Python session API. Store a session ID in plugin settings so the backend can restore progress when a view reopens. */
import { modelFor } from '../settings/modelPicker';
// Import types from ../main.
import type QuizPlugin from '../main';
// Import types from ../types.
import type { AnswerPayload, QuizAction, QuizSession, Selection } from '../types';
// Import dependencies from ../backend/api.
import { errorMessage } from '../backend/api';

/** One controller for every view; views never own or discard quiz state. */
export class SessionController {
  // Track state.
  state: QuizSession | null = null;
  // Track busy.
  busy = false;
  // Track error.
  error = '';
  // Track listeners.
  private listeners = new Set<() => void>();
  // Track draft timer.
  private draftTimer?: number;
  // Track pending attempt.
  private pendingAttempt: {payload: string; id: string} | null = null;
  /** Use plugin for settings and transport, and key to find the saved session for this controller. */
  constructor(private plugin: QuizPlugin, readonly key: string) {}
  // Edits can arrive while an answer or a previous refresh is still in flight.
  private staleQuestions = new Set<string>();

  /** Resume only a changed snapshot, leaving unrelated questions and unsaved drafts intact. */
  sourceChanged(questionIds: string[]) {
    for (const id of questionIds) this.staleQuestions.add(id);
    this.refreshChangedQuestion();
  }

  private refreshChangedQuestion() {
    if (this.busy) return;
    const id = this.state?.question?.question_id;
    const needsRefresh = !!id && this.staleQuestions.has(id);
    this.staleQuestions.clear();
    if (needsRefresh) void this.perform('resume');
  }

  /** Register a view refresh callback and return a function that removes that subscription. */
  subscribe(listener: () => void) { this.listeners.add(listener); return () => { this.listeners.delete(listener); }; }
  /** Refresh every subscribed view after local state changes. */
  private notify() { for (const listener of this.listeners) listener(); }
  /** Resume the saved session for this key when the controller has no state in memory. */
  async restore() {
    // Initialize id from this.plugin.settings.sessionIds[this.key].
    const id = this.plugin.settings.sessionIds[this.key];
    // Take this branch when !this.state && id.
    if (!this.state && id) await this.perform('resume', {session_id: id});
  }
  /** Pass the selected filters to the backend to build a new queue. */
  async start(filters: Selection) { await this.perform('start', filters); }
  /** Send action and payload with the current question identifiers. Publish the returned session to views, or expose a readable error if the request fails. */
  async perform(action: QuizAction, payload: object = {}) {
    // Take this branch when this.busy.
    if (this.busy) return;
    // Take this branch when ['difficulty', 'skip', 'next', 'retry', 'fill', 'terminal'].includes(action) && this….
    if (['fill', 'difficulty', 'skip', 'next', 'retry'].includes(action) && this.draftTimer) window.clearTimeout(this.draftTimer);
    // Update this.busy.
    this.busy = true; this.error = ''; this.notify();
    // Ensure cleanup runs on every exit.
    try {
      // Take this branch when action === 'start' && this.plugin.settings.connectionMode === 's….
      if (action === 'start') {
        const filters = payload as Selection;
        await this.plugin.ensureInitialized(filters.code_hash ? filters.source_file : undefined, filters.regenerate_code);
      }
      // Initialize settings from this.plugin.settings.
      const settings = this.plugin.settings;
      // Initialize type from action === 'start' ? (payload as Selection).quiz_type : this.sta….
      const type = action === 'start' ? (payload as Selection).quiz_type : this.state?.quiz_type ?? settings.quizType;
      // Initialize choosingModel from action === 'start' || action === 'regenerate'.
      const choosingModel = action === 'start' || action === 'regenerate';
      // Initialize data from {}.
      const data: Record<string, unknown> = {};
      // Take this branch when choosingModel.
      if (choosingModel) data.model = modelFor(settings, type);
      // Take this branch when this.state.
      if (this.state) {
        // Update data.session_id.
        data.session_id = this.state.session_id;
        // Update data.question_id.
        data.question_id = this.state.question?.question_id;
        // Update data.index.
        data.index = this.state.index;
      }
      // Call Object.assign with data.
      Object.assign(data, payload);
      if (choosingModel) {
        // Update data.provider.
        data.provider = type === 'coding' ? (settings.codingApiModel ? 'api' : 'ollama') : settings.generationProvider ?? 'ollama';
        // Update data.api_url.
        data.api_url = settings.apiUrl;
        // Update data.api_model.
        data.api_model = type === 'coding' ? settings.codingApiModel : settings.apiModel;
      }
      // Take this branch when choosingModel && type === 'coding'.
      if (choosingModel && type === 'coding') {
        data.coding_model = !!settings.codingModelVariations;
        data.coding_options = settings.codingOptions;
        if (action === 'start') data.python_imports = settings.pythonImports || '';
      }
      // Credentials accompany each request but never enter saved plugin settings.
      data.api_key = this.plugin.generationApiKey || '';
      // Update data.api_key_url.
      data.api_key_url = settings.apiUrl || '';
      // Update this.state.
      this.state = await this.plugin.api.quiz(action, data);
      // Update this.plugin.settings.sessionIds[this.key].
      this.plugin.settings.sessionIds[this.key] = this.state.session_id;
      // Wait for this.plugin.saveSettings.
      await this.plugin.saveSettings();
    } catch (error) {
      // Update this.error.
      this.error = errorMessage(error);
      // A failed advance may already have moved the server to an unrendered question.
      // Refresh that position before the next Skip, instead of resending the old ID.
      if (this.state && ['next', 'skip', 'regenerate', 'retry'].includes(action)) {
        // Handle errors raised by this operation.
        try {
          // Update this.state.
          this.state = await this.plugin.api.quiz('resume', {session_id: this.state.session_id});
          // Take this branch when !this.state.question && (this.state.total === null || this.state….
          if (!this.state.question && (this.state.total === null || this.state.index < this.state.total)) {
            // Update this.state.complete.
            this.state.complete = false;
            // Update this.state.preparation_error.
            this.state.preparation_error ||= this.error;
          }
        }
        catch { /* Keep the last known state and original error if reconnect fails. */ }
      }
    }
    finally { this.busy = false; this.notify(); this.refreshChangedQuestion(); }
  }
  /** Submit the answer with a stable attempt ID so retrying the same payload after a lost reply cannot award credit twice. */
  async answer(payload: AnswerPayload) {
    // Take this branch when this.busy.
    if (this.busy) return;
    // Initialize signature from JSON.stringify(…).
    const signature = JSON.stringify({question: this.state?.question?.question_id, payload});
    // Take this branch when this.pendingAttempt?.payload !== signature.
    if (this.pendingAttempt?.payload !== signature) this.pendingAttempt = {payload: signature, id: crypto.randomUUID()};
    // Wait for this.perform with 'answer'.
    await this.perform('answer', {...payload, request_id: this.pendingAttempt.id});
    // Take this branch when !this.error.
    if (!this.error) this.pendingAttempt = null;
  }
  /** Copy the current blank answers into the displayed question immediately. After a pause in typing, send them to the backend for later resumption. */
  draft(answers: Record<string, string>) {
    // Initialize q from this.state?.question.
    const q = this.state?.question;
    // Take this branch when !q || q.type !== 'coding'.
    if (!q || q.type !== 'coding') return;
    // Update q.draft.
    q.draft = {...answers};
    // Take this branch when this.draftTimer.
    if (this.draftTimer) window.clearTimeout(this.draftTimer);
    // Initialize session_id from this.state!.session_id.
    const session_id = this.state!.session_id, question_id = q.question_id;
    // Update this.draftTimer.
    this.draftTimer = window.setTimeout(() => {
      void this.plugin.api.quiz('draft', {session_id, question_id, answers}).catch(() => {});
    }, 400);
  }
  /** Abandon an unfinished question before forgetting the saved session. Keep the session available when abandonment fails. */
  async reset() {
    // Take this branch when this.busy.
    if (this.busy) return;
    // Take this branch when this.state?.question && !this.state.question.completed.
    if (this.state?.question && !this.state.question.completed) {
      // Wait for this.perform with 'abandon'.
      await this.perform('abandon');
      // Take this branch when this.error.
      if (this.error) return;
    }
    // Update this.state.
    this.state = null; this.error = ''; this.pendingAttempt = null;
    delete this.plugin.settings.sessionIds[this.key];
    void this.plugin.saveSettings(); this.notify();
  }
  /** Cancel a scheduled draft save and release view subscriptions when the controller is removed. */
  dispose() { if (this.draftTimer) window.clearTimeout(this.draftTimer); this.listeners.clear(); }
}
