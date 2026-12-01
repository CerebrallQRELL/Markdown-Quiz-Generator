/** HTTP transport, active-vault connection and response validation. */
import { ServerTransport } from './transport';
// Import types from ../types.
import type { QuizAction, QuizSession, Catalog, Health, Settings, VaultConnection } from '../types';

/** Turn a caught value into a message the plugin can display, including a fallback for non-Error values. */
export function errorMessage(error: unknown): string {
  // Return error instanceof Error ? error.message : 'The request could not ….
  return error instanceof Error ? error.message : 'The request could not finish. Please retry.';
}

/** Narrow an unknown JSON value to an object whose fields can be checked individually. */
function object(value: unknown): value is Record<string, unknown> {
  // Return typeof value === 'object' && value !== null && !Array.isArray(value).
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

// Small runtime checks keep an incompatible/malformed backend out of the UI.
export function validateResponse(path: string, value: unknown): void {
  // Every supported response has a JSON object at its root.
  if (!object(value)) throw new Error('Invalid backend response. Update the backend and plugin together.');
  // Endpoints with no additional schema checks still require that object.
  let valid = true;
  if (path === '/ready') {
    valid = value.ready === true && value.api_version === 1;
  } else if (path === '/vault/connect') {
    // Both fields are needed to associate the connection with the active vault.
    valid = typeof value.vault_id === 'string' && typeof value.vault_path === 'string';
  } else if (path === '/quiz/catalog') {
    // The filter pane needs a match count and a list of tags.
    valid = typeof value.count === 'number' && Array.isArray(value.tags);
  } else if (/^\/quiz\/(start|resume|answer|next|skip|regenerate|draft|terminal|fill|abandon|input|difficulty|retry)$/.test(path)) {
    // Session actions return progress even after the last question is dismissed.
    valid = typeof value.session_id === 'string' && typeof value.complete === 'boolean'
      && object(value.progress) && (value.question === null || object(value.question));
    if (object(value.question) && value.question.type === 'multiple-choice') {
      valid = valid && validMultipleChoiceAnswers(value.question.answers);
    }
  } else if (path === '/health') {
    // The connection screen displays separate model and runner status indicators.
    valid = value.api_version === 1 && typeof value.ollama === 'boolean' && typeof value.sandbox === 'boolean'
      && (value.ollama_status === undefined || ['ready', 'offline', 'model_missing'].includes(value.ollama_status as string))
      && (value.ollama_model === undefined || typeof value.ollama_model === 'string');
  } else if (path === '/tags' || path === '/models') {
    // Both selectors expect a list of names under their endpoint-specific field.
    const names = path === '/tags' ? value.tags : value.models;
    valid = Array.isArray(names) && names.every(name => typeof name === 'string');
  } else if (path === '/models/pull' || path.startsWith('/models/pull/')) {
    // Identify the download so the picker can continue polling the same model.
    const identified = typeof value.download_id === 'string' && !!value.download_id && typeof value.model === 'string';
    // The progress display expects a known state and a human-readable message.
    const knownStatus = ['downloading', 'complete', 'error'].includes(value.status as string)
      && typeof value.message === 'string';
    // Reject invalid byte counts before the view calculates a percentage.
    const byteCounts = [value.completed, value.total];
    const validCounts = byteCounts.every(count => typeof count === 'number' && Number.isFinite(count) && count >= 0);
    // A failed download may include an optional explanation.
    valid = identified && knownStatus && validCounts && (value.error === undefined || typeof value.error === 'string');
  } else if (path === '/stats') {
    // Every counter rendered by the statistics panel must be numeric.
    valid = ['due', 'mastered', 'learning', 'new', 'correct', 'incorrect', 'total']
      .every(field => typeof value[field] === 'number');

  }
  // Reject an incompatible payload before the calling view updates its state.
  if (!valid) throw new Error('Incompatible or invalid backend response. Use backend API version 1.');
}

function validMultipleChoiceAnswers(value: unknown): boolean {
  if (!Array.isArray(value) || value.length !== 4) return false;
  const ids = new Set<string>();
  const texts = new Set<string>();
  for (const answer of value) {
    if (!object(answer) || typeof answer.id !== 'string' || !answer.id.trim()
        || typeof answer.text !== 'string' || !answer.text.trim()) return false;
    ids.add(answer.id);
    texts.add(answer.text.normalize('NFKC').trim().replace(/\s+/g, ' ').toLowerCase());
  }
  return ids.size === 4 && texts.size === 4;
}

/** Connect Obsidian to one backend and vault at a time. Share pending requests and reject stale responses after a switch. */
export class QuizClient {
  // Track vault id.
  private vaultId = '';
  private enabled = true;
  private transport = new ServerTransport();
  private requests = new AbortController();

  setEnabled(enabled: boolean) {
    if (enabled === this.enabled) return;
    this.enabled = enabled;
    this.resetConnection();
  }

  async testConnection() {
    if (this.password()) return this.request<Health>('/health', undefined, false, 8, true);
    await this.request('/ready', undefined, false);
    return null;
  }
  // A catalog started before a committed edit may still be in flight.
  private catalogRevision = 0;
  // Track scope.
  private scope = '';
  // Track revision.
  private revision = 0;
  // Track vault epoch.
  private vaultEpoch = 0;
  // Track connecting.
  private connecting: Promise<void> | null = null;
  /** Forget the handshake and invalidate work started under the old connection. */
  resetConnection() {
    this.requests.abort();
    this.transport = new ServerTransport();
    this.requests = new AbortController();
    this.revision++;
    // Update this.vaultId.
    this.vaultId = ''; this.scope = ''; this.connecting = null;
  }
  // Track pending.
  private pending = new Map<string, Promise<unknown>>();
  /** Read current settings, credentials and vault through callbacks so later requests see changes. */
  constructor(private settings: () => Settings, private password: () => string = () => '', private installation: () => string = () => '',
    private prepareLocal?: () => Promise<void>) {}

  /** Request a JSON result of type T. Omit body for a GET or supply data for a POST. */
  async call<T>(path: string, body?: unknown, passive = false): Promise<T> {
    if (!this.enabled) throw new Error('Disconnected. Open Markdown Quiz Generator settings and select Connect.');
    const initial = this.settings();
    if (this.prepareLocal && initial.connectionMode === 'local' && !this.password() && path !== '/ready') {
      const {backendUrl, vaultKey} = initial;
      await this.prepareLocal();
      const current = this.settings();
      if (!this.enabled || current.connectionMode !== 'local' || current.backendUrl !== backendUrl || current.vaultKey !== vaultKey)
        throw new Error('Connection changed during local setup.');
    }
    return this.request<T>(path, body, !passive, undefined, passive);
  }

  /** Connect the vault if needed, send the request and validate its reply. reconnect permits one retry after an expired handshake. */
  private async request<T>(path: string, body: unknown, reconnect: boolean, timeout?: number, passive = false): Promise<T> {
    const settings = this.settings();
    const base = settings.backendUrl.replace(/\/$/, '');
    const password = this.password(), clientKey = this.installation();
    const scope = this.scopeKey(settings, password, clientKey);
    const timeoutSeconds = timeout ?? (path === '/ready' ? 2 : settings.timeoutSeconds);
    const payload = body === undefined ? undefined : JSON.stringify(body);
    let url: URL;
    try { url = new URL(base); }
    catch { throw new Error('Enter the complete HTTPS server URL in plugin settings.'); }
    const loopback = ['127.0.0.1', 'localhost'].includes(url.hostname);
    if (url.username || url.password || url.search || url.hash || url.protocol !== 'https:' ||
        (settings.connectionMode === 'local' && !loopback)) throw new Error('Use an HTTPS backend URL. Local Docker requires loopback.');
    if (path !== '/ready' && (!password || !settings.username)) throw new Error('Enter the server username and password in plugin settings.');
    if (scope !== this.scope) { this.resetConnection(); this.scope = scope; }
    const revision = this.revision;
    const current = () => revision === this.revision && scope === this.scopeKey(this.settings(), this.password(), this.installation());
    const switched = () => new Error('Connection settings changed. Retry on the current backend.');
    if (!['/ready', '/vault/connect'].includes(path) && !passive && !this.vaultId) {
      const connectionBody = {vault_key: settings.vaultKey, client_key: clientKey};
      if (!this.connecting) {
        const connecting = this.call<VaultConnection>('/vault/connect', connectionBody)
          .then(value => {
            if (!current()) throw switched();
            this.vaultId = value.vault_id; this.vaultEpoch++;
          })
          .finally(() => { if (this.connecting === connecting) this.connecting = null; });
        this.connecting = connecting;
      }
      await this.connecting;
    }
    // Settings can change while a handshake is pending. Keep every
    // continuation bound to the credentials and payload captured before it.
    if (!current()) throw switched();
    const requestVault = this.vaultId, requestEpoch = this.vaultEpoch;
    const key = JSON.stringify([revision, requestVault, passive, path, payload, path === '/quiz/catalog' ? this.catalogRevision : 0]);
    const existing = this.pending.get(key);
    if (existing) return existing as Promise<T>;
    let request!: Promise<T>;
    request = (async () => {
      let response;
      try {
        response = await this.transport.send({url: base + '/api/v1' + path, method: body === undefined ? 'GET' : 'POST',
          signal: this.requests.signal, base, password, timeout: timeoutSeconds * 1000, body: payload,
          headers: {...(password && path !== '/ready' ? {Authorization: 'Basic ' + Buffer.from(settings.username + ':' + password).toString('base64')} : {}),
            ...(requestVault && path !== '/vault/connect' ? {'X-Quiz-Vault': requestVault} : {}),
            ...(!reconnect && !passive && requestVault ? {'X-Quiz-Reconnect': '1'} : {})}});
      } catch (error) {
        if (!current()) throw switched();
        if (requestEpoch === this.vaultEpoch) this.vaultId = '';
        throw new Error(`Quiz backend is not available. ${base}: ${errorMessage(error)}`);
      }
      if (!current()) throw switched();
      let value: unknown;
      try { value = JSON.parse(response.text); }
      catch { throw new Error('Backend returned invalid JSON. Check its address and version.'); }
      if (response.status === 409 && object(value) &&
            value.error === 'Vault connection expired. Reconnect the plugin.') {
        if (requestEpoch === this.vaultEpoch) this.vaultId = '';
        if (reconnect && requestVault && clientKey && path !== '/vault/connect') {
          // This specific response is emitted before dispatch, so no generation
          // or answer was performed. Release our entry before reconnecting: the
          // server assigns the same vault ID, which would otherwise await itself.
          if (this.pending.get(key) === request) this.pending.delete(key);
          return this.request<T>(path, payload === undefined ? undefined : JSON.parse(payload), false);
        }
      }
      if (response.status >= 400) throw new Error(object(value) && typeof value.error === 'string' ? value.error : 'Backend request failed.');
      validateResponse(path, value);
      // A post-sync filter refresh must read the new index even with identical filters.
      if (path === '/sync' || path === '/sync/file' || path === '/sync/manifest') this.catalogRevision++;
      return value as T;
    })();
    // Keep pending work after a UI timeout so a second click cannot start it twice.
    this.pending.set(key, request);
    void request.finally(() => {
      if (this.pending.get(key) === request) this.pending.delete(key);
    }).catch(() => {});
    let timer: number | undefined;
    // Ensure cleanup runs on every exit.
    try {
      return await Promise.race([request, new Promise<never>((_, reject) => {
        timer = window.setTimeout(() => reject(new Error('Backend request timed out. Work may still be finishing; retry shortly.')),
          (path === '/libraries' && body !== undefined ? Math.max(330, timeoutSeconds) : timeoutSeconds) * 1000);
      })]);
    } finally { if (timer !== undefined) window.clearTimeout(timer); }
  }

  /** Combine the account, installation and server that identify a connection. A change requires a fresh handshake. */
  private scopeKey(settings: Settings, password: string, clientKey: string) {
    return JSON.stringify([settings.backendUrl.replace(/\/$/, ''), settings.connectionMode,
      settings.vaultKey, settings.username, password, clientKey]);
  }

  /** Send a session action and its input, returning the updated quiz state for the view. */
  quiz(action: QuizAction, body: unknown) { return this.call<QuizSession>('/quiz/' + action, body); }
  /** Ask which sources match the supplied filters and return their catalog summary. */
  catalog(body: unknown) { return this.call<Catalog>('/quiz/catalog', body); }
  /** Read server health and reject servers missing the session features the plugin uses. */
  async health(passive = false) {
    // Initialize health from await this.call<Health>('/health').
    const health = await this.call<Health>('/health', undefined, passive);
    // Take this branch when !health.capabilities?.includes('shared-sessions-v2') || !health.….
    if (!health.capabilities?.includes('shared-sessions-v2') || !health.capabilities?.includes('session-models')) throw new Error('The backend lacks required quiz features. Update the Docker image and plugin together.');
    // Return health.
    return health;
  }
  /** Fetch the tag names available for filtering the connected vault. */
  tags() { return this.call<{tags: string[]}>('/tags'); }
}
