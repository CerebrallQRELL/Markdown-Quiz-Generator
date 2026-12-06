/** Plugin lifecycle, backend startup and vault synchronization. */
import { readFile } from 'node:fs/promises';
import { lstatSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import { SessionController } from './quiz/session';
import { LocalDocker } from './backend/lifecycle';
import { installLocalBackend } from './backend/installer';
// Import dependencies from obsidian.
import { FileSystemAdapter, MarkdownView, Notice, Plugin, TAbstractFile, TFile, TFolder } from 'obsidian';
// Import dependencies from ./backend/api.
import { QuizClient, errorMessage } from './backend/api';
// Import dependencies from ./views/QuizView.
import { QuizView, VIEW_TYPE } from './views/QuizView';
// Import dependencies from ./settings/settings.
import { QuizSettingsTab, defaults, dockerConnectionSettings, isDockerDesktop } from './settings/settings';
// Import dependencies from ./views/inlineCodeQuiz.
import { livePreviewExtension, registerReadingWidgets, refreshWidgets } from './views/inlineCodeQuiz';
// Import dependencies from ./views/blocks.
import { findBlocks } from './views/blocks';
// Import types from ./types.
import type { CodeBlock, Settings } from './types';
// Import dependencies from @codemirror/view.
import { ViewPlugin } from '@codemirror/view';
// Import types from @codemirror/view.
import type { EditorView } from '@codemirror/view';

/** A changed build must settle before reload, and generation must finish first. */
export class DevelopmentBuildReloader {
  // Track signature.
  private signature: string | undefined;
  // Track pending.
  private pending = '';
  // Track checking.
  private checking = false;
  // Track stopped.
  private stopped = false;
  // Initialize this instance from the supplied arguments.
  constructor(private readSignature: () => Promise<string>, private busy: () => boolean,
    private reload: () => Promise<void>) {}
  // Stop.
  stop() { this.stopped = true; }
  // Check.
  async check() {
    // Take this branch when this.checking || this.stopped.
    if (this.checking || this.stopped) return;
    // Update this.checking.
    this.checking = true;
    // Ensure cleanup runs on every exit.
    try {
      // Initialize signature from await this.readSignature().
      const signature = await this.readSignature();
      // Take this branch when this.stopped.
      if (this.stopped) return;
      // Take this branch when this.signature === undefined.
      if (this.signature === undefined) { this.signature = signature; return; }
      // Take this branch when signature === this.signature.
      if (signature === this.signature) { this.pending = ''; return; }
      // Take this branch when signature !== this.pending.
      if (signature !== this.pending) { this.pending = signature; return; }
      // Take this branch when this.busy().
      if (this.busy()) return;
      // The old instance is unloaded by reload. Never schedule another reload.
      this.stopped = true;
      // Wait for this.reload.
      await this.reload();
    } finally { this.checking = false; }
  }
}

// Define the development plugin manager type.
interface DevelopmentPluginManager {
  disablePlugin(id: string): Promise<void>;
  enablePlugin(id: string): Promise<void>;
}

// Define the pending note sync type.
interface PendingNoteSync {
  // Track source file.
  source_file: string;
  // Track old path.
  old_path?: string;
  // Track attempts.
  attempts: number;
}

// Define the note sync response type.
interface NoteSyncResponse { sync_revision?: number; stale_questions?: string[] }

// Initialize MAX_SYNC_ATTEMPTS from 3.
const MAX_SYNC_ATTEMPTS = 3;
// Initialize SYNC_RETRY_MS from 250.
const SYNC_RETRY_MS = 250;

// Define the quiz plugin implementation.
export default class QuizPlugin extends Plugin {
  private modelSettingsTab?: QuizSettingsTab;
  // Track sessions.
  private sessions = new Map<string, SessionController>();
  // Session.
  session(key: string) {
    // Initialize controller from this.sessions.get(key).
    let controller = this.sessions.get(key);
    // Take this branch when !controller.
    if (!controller) { controller = new SessionController(this, key); this.sessions.set(key, controller); }
    // Return controller.
    return controller;
  }
  // Track settings.
  settings: Settings = {...defaults};
  // Track selected tags.
  selectedTags: string[] = [];
  private lifecycle?: LocalDocker;
  private clientKey = '';
  private localPassword = '';

  private get credentialId() {
    const identity = [this.settings.backendUrl.replace(/\/$/, ''), this.settings.username, this.settings.vaultKey];
    return createHash('sha256').update(JSON.stringify(['quiz-server-login', ...identity])).digest('hex');
  }
  get serverPassword() {
    return this.settings.connectionMode === 'local' ? this.localPassword : this.app.secretStorage.getSecret(this.credentialId) || '';
  }
  set serverPassword(value: string) { this.app.secretStorage.setSecret(this.credentialId, value); }
  // Track generation api key.
  generationApiKey = '';
  // Track docker desktop.
  readonly dockerDesktop = isDockerDesktop();

  // Reset server.
  async resetServer() {
    await this.api.call('/admin/reset', {target: 'server'});
    this.api.resetConnection();
    // Update this.settings.initialized.
    this.settings.initialized = false;
  }
  // Track api.
  api = new QuizClient(() => this.settings, () => this.serverPassword, () => this.clientKey, () => this.prepareLocalClient());
  // Track current note.
  currentNote: string | undefined;
  // Track active.
  active = false;
  // Track widget revision.
  widgetRevision = 0;
  // Track inline disposers.
  inlineDisposers = new Set<() => void>();
  // Track editor views.
  private editorViews = new Set<EditorView>();
  // Track block cache.
  private blockCache = new Map<string, {mtime: number; blocks: CodeBlock[]}>();
  // Track timers.
  private timers = new Map<string, number>();
  // Track pending sync.
  private pendingSync = new Map<string, PendingNoteSync>();
  // Track in flight sync.
  private inFlightSync?: PendingNoteSync;
  // Track sync running.
  private syncRunning: Promise<void> | null = null;
  // Track full sync running.
  private fullSyncRunning: Promise<void> | null = null;
  // Track ready.
  private ready = false;
  // Track development reloader.
  private developmentReloader?: DevelopmentBuildReloader;
  // Track development interval.
  private developmentInterval?: number;

  // Register the plugin commands, views and vault listeners.
  async onload() {
    // Take this branch when this.dockerDesktop.
    if (this.dockerDesktop) document.body.classList.add('mq-docker-desktop');
    // Fresh installations use the multiple-choice default. Older vaults keep their saved model.
    const saved = await this.loadData() as Partial<Settings> | null;
    this.settings = dockerConnectionSettings({...defaults, ...saved});
    this.settings.apiModels = saved?.apiModels ?? [...new Set([...defaults.apiModels, ...(saved?.apiModel ? [saved.apiModel] : [])])];
    if (!this.settings.apiModels.includes(this.settings.apiModel)) this.settings.apiModel = this.settings.apiModels[0] || '';
    if (!this.settings.apiModel) this.settings.generationProvider = 'ollama';
    if (saved?.ollamaModel && !saved.quizModels) this.settings.quizModels = {};
    // Take this branch when !this.settings.vaultKey.
    if (!this.settings.vaultKey) this.settings.vaultKey = crypto.randomUUID();
    const storageKey = 'markdown-quiz-installation';
    this.clientKey = this.app.loadLocalStorage(storageKey) || crypto.randomUUID();
    this.app.saveLocalStorage(storageKey, this.clientKey);
    this.api.setEnabled(false);
    this.settings.quizModels = {...this.settings.quizModels};
    // Update this.settings.collapsed.
    this.settings.collapsed = {...this.settings.collapsed};
    // Update this.settings.sessionIds.
    this.settings.sessionIds = {...this.settings.sessionIds};
    // Update this.settings.tagHistory.
    this.settings.tagHistory = {...this.settings.tagHistory};
    // Define the unique tags callback.
    const uniqueTags = (tags: string[]) => [...new Map(tags.filter(t => t.toLowerCase() !== 'quiz').map(t => [t.toLowerCase(), t])).values()];
    // Update this.selectedTags.
    this.selectedTags = this.settings.rememberTags ? uniqueTags(this.settings.tags) : [];
    // Initialize included from new Set(this.selectedTags.map(t => t.toLowerCase())).
    const included = new Set(this.selectedTags.map(t => t.toLowerCase()));
    // Update this.settings.excludeTags.
    this.settings.excludeTags = uniqueTags(this.settings.excludeTags).filter(t => !included.has(t.toLowerCase()));
    // Update this.settings.initialized.
    this.settings.initialized = false;
    // Wait for this.saveSettings.
    await this.saveSettings();
    // Update this.active.
    this.active = true;
    // Call this.registerView with VIEW_TYPE.
    this.registerView(VIEW_TYPE, leaf => new QuizView(leaf, this));
    // Call this.addRibbonIcon with 'brain'.
    this.addRibbonIcon('brain', 'Open Quiz pane', () => void this.openQuiz());
    // Call this.addCommand with the configured fields.
    this.addCommand({id: 'open-quiz-pane', name: 'Open Quiz pane', callback: () => void this.openQuiz()});
    // Call this.addCommand with the configured fields.
    this.addCommand({id: 'start-quiz', name: 'Start quiz', callback: () => void this.openAndStart()});
    // Call this.addCommand with the configured fields.
    this.addCommand({id: 'quiz-current-note', name: 'Quiz current note', callback: () => void this.openAndStart(true)});
    // Call this.addCommand with the configured fields.
    this.addCommand({id: 'practice-next-due-term', name: 'Practice next due term', callback: () => void this.openAndStart(false, true)});
    // Call this.addCommand with the configured fields.
    this.addCommand({id: 'rescan-quiz-data', name: 'Rescan quiz data', callback: () => {
      new Notice('Syncing quiz data...');
      void this.fullSync().then(() => new Notice('Quiz data synced.')).catch(error => new Notice(errorMessage(error)));
    }});
    // Call this.addSettingTab with new QuizSettingsTab(this.app, this).
    const settingsTab = new QuizSettingsTab(this.app, this);
    this.modelSettingsTab = settingsTab;
    this.addSettingTab(settingsTab);
    this.register(() => settingsTab.hide());
    // Call registerReadingWidgets with this.
    registerReadingWidgets(this);
    // Call this.registerEditorExtension with livePreviewExtension(this).
    this.registerEditorExtension(livePreviewExtension(this));
    // Initialize owner from this.
    const owner = this;
    // Call this.registerEditorExtension with ViewPlugin.fromClass(…).
    this.registerEditorExtension(ViewPlugin.fromClass(class {
      // Initialize this instance from the supplied arguments.
      constructor(private view: EditorView) { owner.editorViews.add(view); }
      // Destroy.
      destroy() { owner.editorViews.delete(this.view); }
    }));
    // Call this.registerEvent with this.app.workspace.on(…).
    this.registerEvent(this.app.workspace.on('file-open', file => {
      // Take this branch when file?.extension === 'md' && file.path !== this.currentNote.
      if (file?.extension === 'md' && file.path !== this.currentNote) {
        // Update this.currentNote.
        this.currentNote = file.path;
        // Process each entry from this.app.workspace.getLeavesOfType(VIEW_TYPE).
        for (const leaf of this.app.workspace.getLeavesOfType(VIEW_TYPE)) (leaf.view as QuizView).noteChanged();
      }
    }));
    // Call this.registerEvent with this.app.vault.on('modify', file => this.changed(file)).
    this.registerEvent(this.app.vault.on('modify', file => this.changed(file)));
    // Call this.registerEvent with this.app.vault.on('create', file => this.changed(file)).
    this.registerEvent(this.app.vault.on('create', file => this.changed(file)));
    // Call this.registerEvent with this.app.vault.on('delete', file => this.changed(file)).
    this.registerEvent(this.app.vault.on('delete', file => this.changed(file)));
    // Call this.registerEvent with this.app.vault.on(…).
    this.registerEvent(this.app.vault.on('rename', (file, oldPath) => {
      // Take this branch when file instanceof TFile.
      if (file instanceof TFile) this.queueSync(file.path, oldPath);
      else if (file instanceof TFolder) {
        // Define the visit callback.
        const visit = (folder: TFolder) => {
          // Process each entry from folder.children.
          for (const child of folder.children) {
            // Take this branch when child instanceof TFolder.
            if (child instanceof TFolder) visit(child);
            else if (child instanceof TFile) this.queueSync(child.path, oldPath + child.path.slice(file.path.length));
          }
        };
        // Call visit with file.
        visit(file);
      }
      // Call this.blockCache.clear.
      this.blockCache.clear();
    }));
    // Call this.app.workspace.onLayoutReady with the callback.
    this.app.workspace.onLayoutReady(() => {
      // Take this branch when !this.active.
      if (!this.active) return;
      // Update this.ready.
      this.ready = true;
      // Initialize file from this.app.workspace.getActiveFile().
      const file = this.app.workspace.getActiveFile();
      // Take this branch when file?.extension === 'md'.
      if (file?.extension === 'md') this.currentNote = file.path;
      // No eager scan/model request. First pane use performs initial sync.
    });
    // Call this.watchDevelopmentBuild.
    this.watchDevelopmentBuild();
    if (this.settings.autoConnect) void this.connectBackend().catch(() => {});
  }

  // Watch development build.
  private watchDevelopmentBuild() {
    let linkedBuild = false;
    try {
      linkedBuild = lstatSync(join(this.vaultPath(), this.app.vault.configDir, 'plugins', this.manifest.id, 'main.js')).isSymbolicLink();
    } catch { /* An unlinked or non-filesystem installation uses normal reload behavior. */ }
    if (!linkedBuild && (!this.dockerDesktop || process.env.MQ_DEMO_DEVELOPMENT !== '1')) return;
    // Initialize folder from this.manifest.dir ?? `${this.app.vault.configDir}/plugins/${this….
    const folder = this.manifest.dir ?? `${this.app.vault.configDir}/plugins/${this.manifest.id}`;
    // Update this.developmentReloader.
    this.developmentReloader = new DevelopmentBuildReloader(async () => {
      // Initialize files from await Promise.all(['main.js', 'styles.css', 'manifest.json'].map….
      const files = await Promise.all(['main.js', 'styles.css', 'manifest.json'].map(name =>
        this.app.vault.adapter.stat(`${folder}/${name}`)));
      // Take this branch when files.some(file => !file).
      if (files.some(file => !file)) throw new Error('Development plugin files are unavailable.');
      // Return files.map(file => `${file!.mtime}:${file!.size}`).join('|').
      return files.map(file => `${file!.mtime}:${file!.size}`).join('|');
    }, () => [...this.sessions.values()].some(controller => controller.busy), async () => {
      // Obsidian exposes no public plugin reload API. Use the internal bridge
      // only for an explicit linked build or the opt-in Docker development environment.
      const manager = (this.app as unknown as {plugins?: DevelopmentPluginManager}).plugins;
      // Take this branch when !manager || typeof manager.disablePlugin !== 'function' || typeo….
      if (!manager || typeof manager.disablePlugin !== 'function' || typeof manager.enablePlugin !== 'function') {
        // Report the failure to the caller.
        throw new Error('Automatic development reload is unavailable in this Obsidian version.');
      }
      // Initialize reopen from this.app.workspace.getLeavesOfType(VIEW_TYPE).length > 0.
      const reopen = this.app.workspace.getLeavesOfType(VIEW_TYPE).length > 0;
      // Wait for this.saveSettings.
      await this.saveSettings();
      // Wait for manager.disablePlugin with this.manifest.id.
      await manager.disablePlugin(this.manifest.id);
      // Wait for manager.enablePlugin with this.manifest.id.
      await manager.enablePlugin(this.manifest.id);
      // Take this branch when reopen.
      if (reopen) {
        // Initialize leaf from this.app.workspace.getRightLeaf(false) ?? this.app.workspace.get….
        const leaf = this.app.workspace.getRightLeaf(false) ?? this.app.workspace.getLeaf(true);
        // Wait for leaf.setViewState with {type: VIEW_TYPE, active: true}.
        await leaf.setViewState({type: VIEW_TYPE, active: true});
        // Wait for this.app.workspace.revealLeaf with leaf.
        await this.app.workspace.revealLeaf(leaf);
      }
    });
    // Define the check callback.
    const check = () => void this.developmentReloader?.check().catch(error => {
      // Call this.developmentReloader?.stop.
      this.developmentReloader?.stop();
      // Take this branch when this.developmentInterval !== undefined.
      if (this.developmentInterval !== undefined) window.clearInterval(this.developmentInterval);
      // Call console.warn with 'Markdown Quiz development reload:'.
      console.warn('Markdown Quiz development reload:', errorMessage(error));
      new Notice('Plugin updated. Use Reload app to load the development changes.');
    });
    // Call check.
    check();
    // Update this.developmentInterval.
    this.developmentInterval = window.setInterval(check, 1000);
  }

  // Vault path.
  vaultPath(): string {
    // Initialize adapter from this.app.vault.adapter.
    const adapter = this.app.vault.adapter;
    // Take this branch when !(adapter instanceof FileSystemAdapter).
    if (!(adapter instanceof FileSystemAdapter)) throw new Error('This plugin needs a local desktop Obsidian vault.');
    // Return adapter.getBasePath().
    return adapter.getBasePath();
  }

  // Connection changed.
  private connectionEpoch = 0;

  connectionStatus = 'Disconnected';
  connected = false;
  private connectingBackend?: Promise<void>;
  private installation?: Promise<void>;

  get initializingLocalBackend() { return !!this.installation; }

  initializeLocalBackend() {
    if (this.settings.connectionMode !== 'local' || this.dockerDesktop)
      return Promise.reject(new Error('Select Local Docker on your desktop to initialize the backend.'));
    if (this.installation) return this.installation;
    this.disconnectBackend();
    const epoch = this.connectionEpoch;
    const current = () => this.active && epoch === this.connectionEpoch;
    this.connectionStatus = 'Starting the local Docker installer…';
    this.installation = installLocalBackend(message => {
      if (current()) this.connectionStatus = message;
    }).then(async () => {
      if (current()) await this.openBackend();
    }).catch(error => {
      if (current()) {
        this.connectionStatus = errorMessage(error);
        throw error;
      }
    }).finally(() => { this.installation = undefined; });
    return this.installation;
  }

  connectBackend(startLocal = false) {
    if (this.settings.connectionMode === 'local' && this.installation) return this.installation;
    return this.openBackend(startLocal || this.settings.autoStart);
  }

  private async openBackend(startLocal = false) {
    if (this.connectingBackend) return this.connectingBackend;
    const epoch = this.connectionEpoch;
    this.connectionStatus = 'Connecting…';
    this.api.setEnabled(true);
    const check = () => {
      if (!this.active || epoch !== this.connectionEpoch) throw new Error('Connection changed.');
    };
    const connect = async () => {
      if (this.settings.connectionMode === 'local') {
        this.attachLocal();
        if (startLocal) await this.launchBackend();
        await this.prepareLocalClient();
      }
      check();
      const health = await this.api.health();
      check();
      this.connected = true;
      this.connectionStatus = this.healthMessage(health);
      this.modelSettingsTab?.containerEl.dispatchEvent(new Event('mq-backend-connected'));
      // A pane opened before the connection finished has already failed its
      // initial refresh. Retry it now so the first vault sync populates its
      // tag choices and question count without another click.
      for (const leaf of this.app?.workspace?.getLeavesOfType?.(VIEW_TYPE) ?? []) void (leaf.view as QuizView).refresh();
    };
    this.connectingBackend = connect().catch(error => {
      if (epoch === this.connectionEpoch) {
        this.connected = false;
        this.api.setEnabled(false);
        this.connectionStatus = errorMessage(error);
      }
      throw error;
    }).finally(() => { if (epoch === this.connectionEpoch) this.connectingBackend = undefined; });
    return this.connectingBackend;
  }

  private healthMessage(h: {api_version: number, ollama: boolean, sandbox: boolean}) {
    return `API v${h.api_version} connected · Ollama ${h.ollama ? 'ready' : 'unavailable'} · Sandbox ${h.sandbox ? 'ready' : 'unavailable'}`;
  }

  async testConnection() {
    const epoch = this.connectionEpoch;
    try {
      const health = await this.api.testConnection();
      if (epoch === this.connectionEpoch) this.connectionStatus = health
        ? (this.connected ? this.healthMessage(health) : 'Disconnected · Saved credential verified.')
        : 'Server reachable. Select Connect to authenticate.';
    } catch (error) {
      if (epoch === this.connectionEpoch) this.connectionStatus = errorMessage(error);
    }
  }

  disconnectBackend(clearSessions = false) {
    this.connectionStatus = 'Disconnected';
    this.connected = false;
    this.localPassword = '';
    this.connectingBackend = undefined;
    this.connectionEpoch++;
    for (const timer of this.timers.values()) window.clearTimeout(timer);
    this.timers.clear();
    this.pendingSync.clear();
    // Call this.api.resetConnection.
    this.lifecycle?.close();
    this.lifecycle = undefined;
    this.api.setEnabled(false);
    this.settings.initialized = false;
    if (clearSessions) this.settings.sessionIds = {};
    // Process each entry from this.sessions.values().
    for (const controller of this.sessions.values()) { controller.state = null; controller.error = ''; }
  }

  startBackend() {
    return this.connectBackend(true);
  }

  private attachLocal() {
    if (this.lifecycle || this.settings.connectionMode !== 'local' || this.dockerDesktop) return;
    const folder = join(this.vaultPath(), this.manifest.dir ?? this.app.vault.configDir + '/plugins/' + this.manifest.id);
    this.lifecycle = new LocalDocker(join(folder, 'supervisor.cjs'));
    const local = this.lifecycle;
    void local.command('attach', this.settings.stopOnExit)
      .catch(error => { if (local === this.lifecycle) new Notice(errorMessage(error)); });
  }

  private provisioning?: Promise<void>;

  private async prepareLocalClient() {
    if (this.settings.connectionMode !== 'local' || this.localPassword) return;
    if (!this.provisioning) {
      const epoch = this.connectionEpoch;
      const readLogin = async (): Promise<{username: string, password: string}> => {
        if (this.dockerDesktop) return JSON.parse(await readFile('/run/quiz-desktop/login.json', 'utf8'));
        return require('../supervisor.cjs').localClient();
      };
      this.provisioning = readLogin().then(({username, password}) => {
        if (epoch !== this.connectionEpoch || !this.active) throw new Error('Connection changed during local setup.');
        if (!username || !password) throw new Error('Update the backend and plugin together.');
        this.settings.username = username;
        this.localPassword = password;
      }).finally(() => { this.provisioning = undefined; });
    }
    await this.provisioning;
  }

  async stopBackend() {
    if (!this.lifecycle) throw new Error('Only an owned local backend can be stopped.');
    await this.lifecycle.command('stop', this.settings.stopOnExit);
    this.api.resetConnection();
  }

  async setShutdownPreference() {
    await this.lifecycle?.command('attach', this.settings.stopOnExit);
  }

  private async waitReady(local = this.lifecycle) {
    let failure: unknown;
    for (let attempt = 0; attempt < 20; attempt++) {
      if (!this.active || this.lifecycle !== local) return;
      try {
        await this.prepareLocalClient();
        await this.api.call('/ready');
        return;
      }
      catch (error) { failure = error; await new Promise(resolve => window.setTimeout(resolve, 500)); }
    }
    throw new Error('Backend readiness check failed. ' + errorMessage(failure));
  }

  private async launchBackend() {
    const local = this.lifecycle;
    if (local) {
      // An administrator may already be serving this address from a different Compose project.
      try { await local.command('start', this.settings.stopOnExit); }
      catch (error) {
        if (this.lifecycle !== local || !this.active || !errorMessage(error).includes('Provision one markdown-quiz backend')) throw error;
        try { await this.api.call('/ready'); } catch { throw error; }
      }
      await this.waitReady(local);
    } else await this.waitReady();
    if (!this.active || this.lifecycle !== local) return;
    if (local) await this.prepareLocalClient();
  }

  async openSource(path: string, line: number) {
    // Initialize file from this.app.vault.getAbstractFileByPath(path).
    const file = this.app.vault.getAbstractFileByPath(path);
    // Take this branch when !(file instanceof TFile).
    if (!(file instanceof TFile)) { new Notice('Source note no longer exists in this vault.'); return; }
    // Initialize leaf from this.app.workspace.getLeaf('tab').
    const leaf = this.app.workspace.getLeaf('tab');
    // Wait for leaf.openFile with file.
    await leaf.openFile(file, {eState: {line: Math.max(0, line - 1)}});
    // Take this branch when leaf.view instanceof MarkdownView.
    if (leaf.view instanceof MarkdownView) leaf.view.editor.setCursor({line: Math.max(0, line - 1), ch: 0});
  }

  // Remember tag.
  rememberTag(tag: string) {
    // Initialize old from this.settings.tagHistory[tag].
    const old = this.settings.tagHistory[tag];
    // Update this.settings.tagHistory[tag].
    this.settings.tagHistory[tag] = {count: (old?.count ?? 0) + 1, last: Date.now()};
    void this.saveSettings();
  }

  // Save settings.
  async saveSettings() {
    // Update this.settings.tags.
    this.settings.tags = this.settings.rememberTags ? [...this.selectedTags] : [];
    // Wait for this.saveData with this.settings.
    await this.saveData(this.settings);
  }

  // Open quiz.
  async openQuiz(): Promise<QuizView> {
    // Initialize leaf from this.app.workspace.getLeavesOfType(VIEW_TYPE)[0].
    let leaf = this.app.workspace.getLeavesOfType(VIEW_TYPE)[0];
    // Take this branch when !leaf.
    if (!leaf) {
      // Update leaf.
      leaf = this.app.workspace.getRightLeaf(false) ?? this.app.workspace.getLeaf(true);
      // Wait for leaf.setViewState with {type: VIEW_TYPE, active: true}.
      await leaf.setViewState({type: VIEW_TYPE, active: true});
    }
    // Wait for this.app.workspace.revealLeaf with leaf.
    await this.app.workspace.revealLeaf(leaf);
    // Return leaf.view as QuizView.
    return leaf.view as QuizView;
  }

  // Open and start.
  private async openAndStart(current = false, due = false) {
    // Initialize view from await this.openQuiz().
    const view = await this.openQuiz();
    // Update view.currentOnly.
    view.currentOnly = current;
    // Update view.dueOnly.
    view.dueOnly = due || this.settings.dueOnly;
    // Wait for view.start.
    await view.start();
  }

  // Ensure initialized.
  async ensureInitialized(practiceSource?: string, regenerate = false) {
    // Take this branch when this.fullSyncRunning.
    if (this.fullSyncRunning) await this.fullSyncRunning;
    else if (this.settings.initialized) await this.flushSync();
    else await this.fullSync();
    if (!practiceSource || !this.syncablePath(practiceSource)) return;
    // A newly edited block can still be waiting for the vault debounce timer.
    if (!this.pendingSync.has(practiceSource) && !regenerate) return;
    const event = this.pendingSync.get(practiceSource) ?? {source_file: practiceSource, attempts: 0};
    event.attempts = 0;
    this.pendingSync.set(practiceSource, event);
    window.clearTimeout(this.timers.get(practiceSource));
    this.timers.delete(practiceSource);
    await this.flushSync();
    if (this.pendingSync.has(practiceSource)) throw new Error('The note has not finished syncing. Try regenerating the code again.');
  }

  // Full sync.
  fullSync(): Promise<void> {
    // Take this branch when this.fullSyncRunning.
    if (this.fullSyncRunning) return this.fullSyncRunning;
    // Process each entry from this.pendingSync.values().
    for (const event of this.pendingSync.values()) event.attempts = 0;
    // Initialize runningEvents from this.flushSync().
    const runningEvents = this.flushSync();
    // Take the snapshot after earlier events settle. Later events remain queued
    // until the manifest commits so a snapshot cannot prune a newer upload.
    this.fullSyncRunning = this.syncSnapshot(runningEvents).finally(() => {
      // Update this.fullSyncRunning.
      this.fullSyncRunning = null;
      void this.flushSync();
    });
    // Return this.fullSyncRunning.
    return this.fullSyncRunning;
  }

  // Sync snapshot.
  private async syncSnapshot(runningEvents: Promise<void>) {
    const epoch = this.connectionEpoch;
    await runningEvents;
    // Take this branch when !this.active.
    if (!this.active || epoch !== this.connectionEpoch) throw new Error('Vault sync interrupted. Retry on the current backend.');
    // Initialize revision from await this.readSyncRevision().
    let revision = await this.readSyncRevision();
    // Initialize paths from this.app.vault.getMarkdownFiles().map(file => file.path).filter(…).
    const paths = this.app.vault.getMarkdownFiles().map(file => file.path).filter(path => this.syncablePath(path));
    // Initialize uploaded from [].
    const uploaded = [];
    // Process each entry from paths.
    for (const path of paths) {
      // Take this branch when !this.active.
      if (!this.active || epoch !== this.connectionEpoch) throw new Error('Vault sync interrupted. Retry on the current backend.');
      // Initialize file from this.app.vault.getAbstractFileByPath(path).
      const file = this.app.vault.getAbstractFileByPath(path);
      // Take this branch when !(file instanceof TFile).
      if (!(file instanceof TFile)) continue;
      // Initialize content from await this.app.vault.read(file).
      const content = await this.app.vault.read(file);
      // Take this branch when !this.active.
      if (!this.active || epoch !== this.connectionEpoch) throw new Error('Vault sync interrupted. Retry on the current backend.');
      // Update revision.
      revision = await this.sendNoteSync('/sync/file', {source_file: path, content}, revision);
      // Append path to uploaded.
      uploaded.push(path);
    }
    // Take this branch when !this.active.
    if (!this.active || epoch !== this.connectionEpoch) throw new Error('Vault sync interrupted. Retry on the current backend.');
    // Wait for this.sendNoteSync with '/sync/manifest'.
    await this.sendNoteSync('/sync/manifest', {files: uploaded, regenerate: true}, revision);
    // Take this branch when !this.active.
    if (!this.active || epoch !== this.connectionEpoch) throw new Error('Vault sync interrupted. Retry on the current backend.');
    // Update this.settings.initialized.
    this.settings.initialized = true;
    this.refreshQuizFilters();
    // Wait for this.saveSettings.
    await this.saveSettings();
  }

  // Read sync revision.
  private async readSyncRevision(): Promise<number> {
    return this.syncRevision(await this.api.call<NoteSyncResponse>('/sync/revision'));
  }

  // Sync revision.
  private syncRevision(response: NoteSyncResponse): number {
    // Initialize revision from response.sync_revision.
    const revision = response.sync_revision;
    // Take this branch when typeof revision !== 'number' || !Number.isSafeInteger(revision) ….
    if (typeof revision !== 'number' || !Number.isSafeInteger(revision) || revision < 0) {
      // Report the failure to the caller.
      throw new Error('The backend returned an invalid note revision. Retry syncing.');
    }
    // Return revision.
    return revision;
  }

  // Send note sync.
  private async sendNoteSync(endpoint: '/sync/file' | '/sync/manifest', data: object, revision: number) {
    const payload = {...data, expected_revision: revision};
    const response = await this.api.call<NoteSyncResponse>(endpoint, payload);
    if (this.active && response?.stale_questions?.length) {
      for (const controller of this.sessions.values()) controller.sourceChanged(response.stale_questions);
    }
    return this.syncRevision(response);
  }

  // Changed.
  private changed(file: TAbstractFile) {
    // Call this.blockCache.delete with file.path.
    this.blockCache.delete(file.path);
    // Take this branch when file instanceof TFile.
    if (file instanceof TFile) this.queueSync(file.path);
  }

  // Syncable path.
  private syncablePath(path: string): boolean {
    // Return path.toLowerCase().endsWith('.md') && !path.split('/').some(part….
    return path.toLowerCase().endsWith('.md') && !path.split('/').some(part => part.startsWith('.'));
  }

  // Queue sync.
  private queueSync(path: string, oldPath?: string) {
    // Take this branch when !this.active || !this.ready || !this.connected || !this.settings.autoSync.
    if (!this.active || !this.ready || !this.connected || !this.settings.autoSync) return;
    // Take this branch when oldPath && !this.syncablePath(oldPath).
    if (oldPath && !this.syncablePath(oldPath)) oldPath = undefined;
    // Take this branch when !this.syncablePath(path).
    if (!this.syncablePath(path)) {
      // Take this branch when oldPath.
      if (oldPath) this.queueSync(oldPath);
      // Finish this operation early.
      return;
    }
    // Chain rapid A -> B -> C renames to preserve the original backend identity.
    const previous = oldPath ? this.pendingSync.get(oldPath) : this.pendingSync.get(path);
    // Take this branch when oldPath.
    if (oldPath) {
      // Call this.pendingSync.delete with oldPath.
      this.pendingSync.delete(oldPath);
      // Initialize timer from this.timers.get(oldPath).
      const timer = this.timers.get(oldPath); if (timer !== undefined) window.clearTimeout(timer);
      // Call this.timers.delete with oldPath.
      this.timers.delete(oldPath);
    }
    // A rename already sent to the backend must finish before its successor;
    // only collapse paths for a rename that is still waiting in the queue.
    const original = oldPath && previous === this.inFlightSync ? oldPath : previous?.old_path ?? oldPath;
    // Call this.pendingSync.set with path.
    this.pendingSync.set(path, {source_file: path, old_path: original, attempts: 0});
    // Call this.scheduleSync with path.
    this.scheduleSync(path, this.settings.debounceMs);
  }

  // Schedule sync.
  private scheduleSync(path: string, delay: number) {
    // Initialize timer from this.timers.get(path).
    const timer = this.timers.get(path); if (timer !== undefined) window.clearTimeout(timer);
    // Call this.timers.set with path.
    this.timers.set(path, window.setTimeout(() => {
      // Call this.timers.delete with path.
      this.timers.delete(path); void this.flushSync();
    }, delay));
  }

  // Flush sync.
  private flushSync(): Promise<void> {
    // Take this branch when this.syncRunning.
    if (this.syncRunning) return this.syncRunning;
    // Take this branch when !this.active || this.fullSyncRunning.
    if (!this.active || this.fullSyncRunning) return Promise.resolve();
    // Update this.syncRunning.
    this.syncRunning = this.syncPendingFiles().finally(() => {
      // Update this.syncRunning.
      this.syncRunning = null;
      // Take this branch when this.active && !this.fullSyncRunning && [...this.pendingSync].so….
      if (this.active && !this.fullSyncRunning && [...this.pendingSync].some(([path, event]) =>
        !this.timers.has(path) && event.attempts < MAX_SYNC_ATTEMPTS)) {
        void this.flushSync();
      }
    });
    // Return this.syncRunning.
    return this.syncRunning;
  }

  // Sync pending files.
  private async syncPendingFiles() {


    // Reserve revision for the result.
    let revision: number | undefined;
    // Process each entry from [...this.pendingSync].
    for (const [path, event] of [...this.pendingSync]) {
      // Take this branch when !this.active.
      if (!this.active) return;
      // Take this branch when this.timers.has(path) || this.pendingSync.get(path) !== event ||….
      if (this.timers.has(path) || this.pendingSync.get(path) !== event || event.attempts >= MAX_SYNC_ATTEMPTS) continue;
      // Ensure cleanup runs on every exit.
      try {
        revision ??= await this.readSyncRevision();
        // Take this branch when !this.active || this.pendingSync.get(path) !== event.
        if (!this.active || this.pendingSync.get(path) !== event) continue;
        // Update this.inFlightSync.
        this.inFlightSync = event;
        // Initialize {source_file, old_path} from event.
        const {source_file, old_path} = event;
        // Initialize payload from {source_file, old_path, regenerate: true}.
        const file = this.app.vault.getAbstractFileByPath(source_file);
        const content = file instanceof TFile ? await this.app.vault.read(file) : null;
        if (this.pendingSync.get(path) !== event) continue;
        const payload = {source_file, old_path, regenerate: true, content};
        // Take this branch when !this.active.
        if (!this.active) return;
        // Update revision.
        revision = await this.sendNoteSync('/sync/file', payload, revision);
        // Take this branch when this.pendingSync.get(path) === event.
        if (this.pendingSync.get(path) === event) this.pendingSync.delete(path);
        // Publish the new catalog as soon as this write succeeds, even if other files are still uploading.
        if (this.active) this.refreshQuizFilters();
      } catch (error) {
        revision = undefined;
        event.attempts++;
        // Call console.warn with 'Markdown Quiz sync:'.
        console.warn('Markdown Quiz sync:', errorMessage(error));
        // A failed note backs off independently. Ready events for other notes
        // can finish now, and the retry reads fresh contents and revision state.
        if (this.active && this.pendingSync.get(path) === event && event.attempts < MAX_SYNC_ATTEMPTS) {
          // Call this.scheduleSync with path.
          this.scheduleSync(path, SYNC_RETRY_MS * 2 ** (event.attempts - 1));
        }
      } finally {
        // Update this.inFlightSync.
        this.inFlightSync = undefined;
      }
    }
  }

  /** Refresh each open pane from the committed vault index. */
  private refreshQuizFilters() {
    for (const leaf of this.app.workspace.getLeavesOfType(VIEW_TYPE)) void (leaf.view as QuizView).refreshTags();
  }

  // Blocks for.
  async blocksFor(file: TFile): Promise<CodeBlock[]> {
    // Initialize cached from this.blockCache.get(file.path).
    const cached = this.blockCache.get(file.path);
    // Take this branch when cached?.mtime === file.stat.mtime.
    if (cached?.mtime === file.stat.mtime) return cached.blocks;
    // Initialize blocks from findBlocks(await this.app.vault.cachedRead(file)).
    const blocks = findBlocks(await this.app.vault.cachedRead(file));
    // Take this branch when this.blockCache.size >= 100.
    if (this.blockCache.size >= 100) this.blockCache.delete(this.blockCache.keys().next().value!);
    // Call this.blockCache.set with file.path.
    this.blockCache.set(file.path, {mtime: file.stat.mtime, blocks});
    // Return blocks.
    return blocks;
  }

  // Refresh inline.
  refreshInline() {
    this.widgetRevision++;
    // Process each entry from [...this.inlineDisposers].
    for (const dispose of [...this.inlineDisposers]) dispose();
    // Process each entry from this.editorViews.
    for (const view of this.editorViews) view.dispatch({effects: refreshWidgets.of(null)});
  }

  // Release plugin resources and subscriptions.
  onunload() {
    // Take this branch when this.dockerDesktop.
    if (this.dockerDesktop) document.body.classList.remove('mq-docker-desktop');
    // Update this.active.
    this.active = false;
    this.disconnectBackend();
    // Call this.developmentReloader?.stop.
    this.developmentReloader?.stop();
    // Take this branch when this.developmentInterval !== undefined.
    if (this.developmentInterval !== undefined) window.clearInterval(this.developmentInterval);
    // Process each entry from this.sessions.values().
    for (const controller of this.sessions.values()) controller.dispose();
    // Call this.sessions.clear.
    this.sessions.clear();
    // Update this.generationApiKey.
    this.generationApiKey = '';
    // Process each entry from this.timers.values().
    for (const timer of this.timers.values()) window.clearTimeout(timer);
    // Call this.timers.clear.
    this.timers.clear(); this.pendingSync.clear(); this.blockCache.clear();
    // Process each entry from [...this.inlineDisposers].
    for (const dispose of [...this.inlineDisposers]) dispose();
    // Call this.app.workspace.detachLeavesOfType with VIEW_TYPE.
    this.app.workspace.detachLeavesOfType(VIEW_TYPE);
    // Call this.editorViews.clear.
    this.editorViews.clear();
  }
}
