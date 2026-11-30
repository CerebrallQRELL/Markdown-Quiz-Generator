/** HTTP transport, active-vault connection and response validation. */
import { sendJson } from './transport';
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
  } else if (path === '/auth/pair' || path === '/auth/renew') {
    valid = typeof value.credential === 'string' && value.credential.length >= 32;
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

/** Connect Obsidian to one backend and vault at a time. Share pending requests and reject stale responses after a switch. */
export class QuizClient {
  // Track vault id.
  private vaultId = '';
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
    this.revision++;
    // Update this.vaultId.
    this.vaultId = ''; this.scope = ''; this.connecting = null;
  }
  // Track pending.
  private pending = new Map<string, Promise<unknown>>();
  /** Read current settings, credentials and vault through callbacks so later requests see changes. */
  constructor(private settings: () => Settings, private token: () => string = () => '', private vault: () => string = () => '',
    private prepareLocal?: () => Promise<void>) {}

  /** Request a JSON result of type T. Omit body for a GET or supply data for a POST. */
  async call<T>(path: string, body?: unknown): Promise<T> {
    // Return this.request<T>(path, body, true).
    const initial = this.settings();
    if (this.prepareLocal && initial.connectionMode === 'local' && !this.token() && !['/auth/pair', '/ready'].includes(path)) {
      const {backendUrl, vaultKey} = initial;
      await this.prepareLocal();
      const current = this.settings();
      if (current.connectionMode !== 'local' || current.backendUrl !== backendUrl || current.vaultKey !== vaultKey)
        throw new Error('Connection changed during local setup.');
    }
    return this.request<T>(path, body, true);
  }

  /** Connect the vault if needed, send the request and validate its reply. reconnect permits one retry after an expired handshake. */
  private async request<T>(path: string, body: unknown, reconnect: boolean): Promise<T> {
    // Initialize settings from this.settings().
    const settings = this.settings();
    // Initialize base from settings.backendUrl.replace(/\/$/, '').
    const base = settings.backendUrl.replace(/\/$/, '');
    // Initialize token from this.token().
    const token = this.token(), vault = this.vault();
    // Initialize scope from this.scopeKey(settings, token, vault).
    const scope = this.scopeKey(settings, token, vault);
    // Initialize timeoutSeconds from settings.timeoutSeconds.
    const timeoutSeconds = path === '/ready' ? 2 : settings.timeoutSeconds;
    // Initialize payload from body === undefined ? undefined : JSON.stringify(body).
    const payload = body === undefined ? undefined : JSON.stringify(body);
    // Initialize url from new URL(base).
    const url = new URL(base);
    // Initialize loopback from ['127.0.0.1', 'localhost'].includes(url.hostname).
    const loopback = ['127.0.0.1', 'localhost'].includes(url.hostname);
    if (url.username || url.password || url.search || url.hash || url.protocol !== 'https:' ||
        (settings.connectionMode === 'local' && !loopback)) throw new Error('Use an HTTPS backend URL. Local Docker requires loopback.');
    const publicRequest = ['/auth/pair', '/ready'].includes(path);
    if (!publicRequest && !token) throw new Error('Pair with the backend in plugin settings.');
    // Take this branch when scope !== this.scope.
    if (scope !== this.scope) { this.resetConnection(); this.scope = scope; }
    // Initialize revision from this.revision.
    const revision = this.revision;
    // Define the current callback.
    const current = () => revision === this.revision && scope === this.scopeKey(this.settings(), this.token(), this.vault());
    // Define the switched callback.
    const switched = () => new Error('Connection settings changed. Retry on the current backend.');
    // Take this branch when !path.startsWith('/auth/') && !['/ready', '/vault/connect', '/health'].includes(path) ….
    if (!path.startsWith('/auth/') && !['/ready', '/vault/connect', '/health'].includes(path) && vault && !this.vaultId) {
      // Initialize connectionBody from settings.connectionMode === 'server' ? {vault_key: settings.vaul….
      const connectionBody = {vault_key: settings.vaultKey};
      // Take this branch when !this.connecting.
      if (!this.connecting) {
        // Initialize connecting from this.call<VaultConnection>('/vault/connect', connectionBody) .th…(…).
        const connecting = this.call<VaultConnection>('/vault/connect', connectionBody)
          .then(value => {
            // Take this branch when !current().
            if (!current()) throw switched();
            // Update this.vaultId.
            this.vaultId = value.vault_id; this.vaultEpoch++;
          })
          .finally(() => { if (this.connecting === connecting) this.connecting = null; });
        // Update this.connecting.
        this.connecting = connecting;
      }
      await this.connecting;
    }
    // A handshake can outlive a token, server, or vault switch. Keep every
    // continuation bound to the credentials and payload captured before it.
    if (!current()) throw switched();
    // Initialize requestVault from this.vaultId.
    const requestVault = this.vaultId, requestEpoch = this.vaultEpoch;
    // Initialize key from JSON.stringify([revision, requestVault, path, payload]).
    const key = JSON.stringify([revision, requestVault, path, payload, path === '/quiz/catalog' ? this.catalogRevision : 0]);
    // Initialize existing from this.pending.get(key).
    const existing = this.pending.get(key);
    // Take this branch when existing.
    if (existing) return existing as Promise<T>;
    // Reserve request for the result.
    let request!: Promise<T>;
    // Update request.
    request = (async () => {
      // Reserve response for the result.
      let response;
      // Handle errors raised by this operation.
      try {
        // Update response.
        response = await sendJson({url: base + '/api/v1' + path, method: body === undefined ? 'GET' : 'POST',
          // Supply content type for the enclosing object.
          ca: settings.certificateAuthority, pin: settings.certificatePin, timeout: timeoutSeconds * 1000, body: payload,
          // Supply headers for the enclosing object.
          headers: {...(token ? {Authorization: `Bearer ${token}`} : {}),
            ...(requestVault && path !== '/vault/connect' ? {'X-Quiz-Vault': requestVault} : {})}});
      } catch (error) {
        // Take this branch when !current().
        if (!current()) throw switched();
        // Take this branch when requestEpoch === this.vaultEpoch.
        if (requestEpoch === this.vaultEpoch) this.vaultId = '';
        // Report the failure to the caller.
        throw new Error(`Quiz backend is not available. ${base}: ${errorMessage(error)}`);
      }
      // Take this branch when !current().
      if (!current()) throw switched();
      // Reserve value for the result.
      let value: unknown;
      // Handle errors raised by this operation.
      try { value = JSON.parse(response.text); }
      catch { throw new Error('Backend returned invalid JSON. Check its address and version.'); }
      // Take this branch when response.status === 409 && object(value) && value.error === 'Vau….
      if (response.status === 409 && object(value) &&
            value.error === 'Vault connection expired. Reconnect the plugin.') {
        // Take this branch when requestEpoch === this.vaultEpoch.
        if (requestEpoch === this.vaultEpoch) this.vaultId = '';
        // Take this branch when reconnect && requestVault && vault && path !== '/vault/connect'.
        if (reconnect && requestVault && vault && path !== '/vault/connect') {
          // This specific response is emitted before dispatch, so no generation
          // or answer was performed. Release our entry before reconnecting: the
          // server assigns the same vault ID, which would otherwise await itself.
          if (this.pending.get(key) === request) this.pending.delete(key);
          // Return this.request(…).
          return this.request<T>(path, payload === undefined ? undefined : JSON.parse(payload), false);
        }
      }
      // Take this branch when response.status >= 400.
      if (response.status >= 400) throw new Error(object(value) && typeof value.error === 'string' ? value.error : 'Backend request failed.');
      // Call validateResponse with path.
      validateResponse(path, value);
      // A post-sync filter refresh must read the new index even with identical filters.
      if (path === '/sync' || path === '/sync/file' || path === '/sync/manifest') this.catalogRevision++;
      // Return value as T.
      return value as T;
    })();
    // Keep a request in flight after a UI timeout
    // after a UI timeout, so another click cannot start the same work twice.
    this.pending.set(key, request);
    void request.finally(() => {
      // Take this branch when this.pending.get(key) === request.
      if (this.pending.get(key) === request) this.pending.delete(key);
    }).catch(() => {});
    // Reserve timer for the result.
    let timer: number | undefined;
    // Ensure cleanup runs on every exit.
    try {
      // Return await Promise.race([request, new Promise<never>((_, reject) => {….
      return await Promise.race([request, new Promise<never>((_, reject) => {
        // Update timer.
        timer = window.setTimeout(() => reject(new Error('Backend request timed out. Work may still be finishing; retry shortly.')),
          (path === '/libraries' && body !== undefined ? Math.max(330, timeoutSeconds) : timeoutSeconds) * 1000);
      })]);
    } finally { if (timer !== undefined) window.clearTimeout(timer); }
  }

  /** Combine the settings, token and vault that identify a connection. A change requires a fresh handshake. */
  private scopeKey(settings: Settings, token: string, vault: string) {
    // Return JSON.stringify(…).
    return JSON.stringify([settings.backendUrl.replace(/\/$/, ''), settings.connectionMode,
      settings.vaultKey, settings.certificateAuthority, settings.certificatePin, token, vault]);
  }

  /** Send a session action and its input, returning the updated quiz state for the view. */
  quiz(action: QuizAction, body: unknown) { return this.call<QuizSession>('/quiz/' + action, body); }
  /** Ask which sources match the supplied filters and return their catalog summary. */
  catalog(body: unknown) { return this.call<Catalog>('/quiz/catalog', body); }
  /** Read server health and reject servers missing the session features the plugin uses. */
  async health() {
    // Initialize health from await this.call<Health>('/health').
    const health = await this.call<Health>('/health');
    // Take this branch when !health.capabilities?.includes('shared-sessions-v2') || !health.….
    if (!health.capabilities?.includes('shared-sessions-v2') || !health.capabilities?.includes('session-models')) throw new Error('The backend lacks required quiz features. Update the Docker image and plugin together.');
    // Return health.
    return health;
  }
  /** Fetch the tag names available for filtering the connected vault. */
  tags() { return this.call<{tags: string[]}>('/tags'); }
}
