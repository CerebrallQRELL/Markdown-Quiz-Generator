// Import dependencies from ./serviceSettings.
import { renderApiSettings, renderResetControls } from './serviceSettings';
// Import dependencies from ./librarySettings.
import { renderLibrarySettings } from './librarySettings';
// Import dependencies from ./modelPicker.
import { renderModelPicker } from './modelPicker';
// Import dependencies from obsidian.
import { App, PluginSettingTab, Setting } from 'obsidian';
// Import types from ../main.
import type QuizPlugin from '../main';
// Import types from ../types.
import type { Direction, Difficulty, QuizLength, Settings } from '../types';

// Initialize defaults from the configured fields.
export const defaults: Settings = {
  codingModelVariations: true,
  codingOptions: {rank_blanks: true, identifiers: true, intensity: 'balanced', min_blanks: 1, max_blanks: 6,
    pool_size: 3, retry_limit: 2},
  // Supply generation provider for the enclosing object.
  generationProvider: 'ollama', apiUrl: 'https://api.openai.com/v1', apiModel: 'gpt-4o-mini', apiModels: ['gpt-4o-mini'], disabledLibraries: [],
  // Supply connection mode for the enclosing object.
  connectionMode: 'local', vaultKey: '', quizType: 'multiple-choice', collapsed: {}, sessionIds: {}, dateFrom: '', dateTo: '', currentOnly: false,
  // Supply python imports for the enclosing object.
  pythonImports: '', quizModels: {'multiple-choice': 'qwen2.5:3b'}, autoStart: false, stopOnExit: false, certificateAuthority: '', certificatePin: '', ollamaModel: 'qwen2.5-coder:7b', excludeTags: [], tagHistory: {},
  // Supply backend url for the enclosing object.
  backendUrl: 'https://127.0.0.1:8765', length: 10, direction: 'random', difficulty: 'medium',
  // Supply due only for the enclosing object.
  dueOnly: false, rememberTags: true, tags: [], inline: true, reading: true, livePreview: true,
  // Supply auto sync for the enclosing object.
  autoSync: true, debounceMs: 1500, timeoutSeconds: 600, initialized: false
};

// Detect the Docker-provided Obsidian desktop.
export function isDockerDesktop(environment: NodeJS.ProcessEnv = process.env): boolean {
  // Return environment.MQ_DOCKER_DESKTOP === '1'.
  return environment.MQ_DOCKER_DESKTOP === '1';
}

/** Docker supplies its own backend; old saved server settings must not override it. */
export function dockerConnectionSettings(settings: Settings, environment: NodeJS.ProcessEnv = process.env): Settings {
  // Take this branch when !isDockerDesktop(environment).
  // Strip the former host interpreter field from persisted settings on upgrade.
  if ('pythonPath' in settings) {
    settings = {...settings};
    delete (settings as Settings & {pythonPath?: string}).pythonPath;
  }
  if (!isDockerDesktop(environment) && settings.connectionMode === 'server') return settings;
  // Initialize changed from settings.connectionMode !== 'local' || settings.backendUrl !== d….
  const changed = settings.connectionMode !== 'local' || settings.backendUrl !== defaults.backendUrl;
  // Return the configured fields.
  return {...settings, connectionMode: 'local', backendUrl: defaults.backendUrl,
    ...(changed ? {initialized: false} : {}),
    ...(settings.connectionMode === 'server' ? {sessionIds: {}} : {}),
    ...(isDockerDesktop(environment) ? {vaultKey: '/config/vault'} : {})};
}

// Define the quiz settings tab implementation.
export class QuizSettingsTab extends PluginSettingTab {
  // Initialize this instance from the supplied arguments.
  constructor(app: App, private plugin: QuizPlugin) { super(app, plugin); }
  // Build the settings controls.
  display(): void {
    // Initialize el from this.containerEl.
    const el = this.containerEl;
    // Clear the contents of el.
    el.empty();
    // Add a 'h2' element to el.
    el.createEl('h2', {text: 'Markdown Quiz Generator'});
    // Add a 'p' element to el.
    el.createEl('p', {text: 'The plugin automatically connects the backend to this Obsidian vault. Generation uses Ollama or API; code runs in Docker.'});
    const plugin = this.plugin;
    const settings = plugin.settings;
    const status = el.createEl('p', {attr: {role: 'status'}});
    const run = async (operation: () => Promise<unknown>, success: string) => {
      try { const result = await operation(); status.textContent = typeof result === 'string' ? result : success; }
      catch (error) { status.textContent = error instanceof Error ? error.message : String(error); }
    };
    if (!plugin.dockerDesktop) new Setting(el).setName('Connection mode').addDropdown(dropdown =>
      dropdown.addOptions({local: 'Local Docker Desktop', server: 'Remote Docker Server'}).setValue(settings.connectionMode)
        .onChange(async value => {
          settings.connectionMode = value as Settings['connectionMode'];
          if (value === 'local') settings.backendUrl = defaults.backendUrl;
          settings.certificateAuthority = ''; settings.certificatePin = '';
          plugin.connectionChanged(); await plugin.saveSettings(); this.display();
        }));
    if (settings.connectionMode === 'server') {
      new Setting(el).setName('HTTPS server URL').addText(text => {
        text.setValue(settings.backendUrl);
        text.inputEl.onchange = async () => {
          settings.backendUrl = text.getValue().trim();
          plugin.connectionChanged(); await plugin.saveSettings();
        };
      });
    } else if (!plugin.dockerDesktop) {
      for (const [key, label] of [['autoStart', 'Start backend automatically'], ['stopOnExit', 'Stop owned backend on exit']] as const)
        new Setting(el).setName(label).addToggle(toggle => toggle.setValue(settings[key]).onChange(async value => {
          settings[key] = value; await plugin.saveSettings(); await plugin.setShutdownPreference();
        }));
      new Setting(el).setName('Local backend').addButton(b => b.setButtonText('Start').onClick(() =>
        run(() => plugin.startBackend(), 'Backend ready.'))).addButton(b => b.setButtonText('Stop').onClick(() =>
        run(() => plugin.stopBackend(), 'Backend stopped.')));
    }
    if (settings.connectionMode === 'server') {
      new Setting(el).setName('Private CA certificate (PEM)').setDesc('For the generated CA, paste ca.crt from the server.')
        .addTextArea(t => t.setValue(settings.certificateAuthority).onChange(async value => {
          settings.certificateAuthority = value.trim(); plugin.api.resetConnection(); await plugin.saveSettings();
        }));
      new Setting(el).setName('Optional SHA-256 certificate fingerprint').addText(t =>
        t.setValue(settings.certificatePin).onChange(async value => {
          settings.certificatePin = value.trim(); plugin.api.resetConnection(); await plugin.saveSettings();
        }));
      let code = '';
      new Setting(el).setName('Pairing code').addText(t => {
        t.inputEl.type = 'password'; t.onChange(value => { code = value.trim(); });
      }).addButton(b => b.setButtonText('Pair').onClick(() => run(() => plugin.credential('pair', code), 'Paired.')));
    }
    const connection = new Setting(el).setName('Connection').addButton(b => b.setButtonText('Test').onClick(async () => {
      await run(async () => {
        const h = await plugin.api.health();
        return `API v${h.api_version} connected. Ollama ${h.ollama ? 'ready' : 'offline'}, sandbox ${h.sandbox ? 'ready' : 'offline'}.`;
      }, 'Connected.');
    }));
    if (settings.connectionMode === 'server') connection.addButton(b => b.setButtonText('Renew').onClick(() => run(() => plugin.credential('renew'), 'Credential renewed.')))
      .addButton(b => b.setButtonText('Disconnect').onClick(() => run(() => plugin.credential('revoke'), 'Credential revoked.')));
    renderApiSettings(el, plugin);
    renderModelPicker(el, this.plugin, 'multiple-choice');
    // Call renderModelPicker with el.
    renderModelPicker(el, this.plugin, 'coding');
    // Add a 'small' element to el.
    const options = settings.codingOptions = {...defaults.codingOptions, ...settings.codingOptions};
    for (const [key, label] of [['rank_blanks', 'Use the coding model to rank blanks'],
      ['identifiers', 'Allow identifier randomization']] as const) {
      new Setting(el).setName(label).addToggle(toggle => toggle.setValue(options[key]).onChange(async value => {
        options[key] = value; await plugin.saveSettings();
      }));
    }
    new Setting(el).setName('Code variation intensity').addDropdown(menu => menu
      .addOptions({light: 'Light', balanced: 'Balanced', substantial: 'Substantial'}).setValue(options.intensity)
      .onChange(async value => { options.intensity = value as typeof options.intensity; await plugin.saveSettings(); }));
    for (const [key, label, low, high] of [
      ['min_blanks', 'Minimum blanks', 1, 12], ['max_blanks', 'Maximum blanks', 1, 12],
      ['pool_size', 'Maximum cached variations per example', 1, 12], ['retry_limit', 'Generation retries', 0, 5]
    ] as const) {
      const values = Object.fromEntries(Array.from({length: high - low + 1}, (_, i) => [i + low, String(i + low)]));
      new Setting(el).setName(label).addDropdown(menu => menu.addOptions(values).setValue(String(options[key]))
        .onChange(async value => {
          options[key] = Number(value);
          if (key === 'min_blanks') options.max_blanks = Math.max(options.max_blanks, options.min_blanks);
          if (key === 'max_blanks') options.min_blanks = Math.min(options.max_blanks, options.min_blanks);
          await plugin.saveSettings();
          if (key === 'min_blanks' || key === 'max_blanks') this.display();
        }));
    }
    // Call new Setting(el).setName('Default quiz length').addDropdown with the callback.
    new Setting(el).setName('Default quiz length').addDropdown(dropdown => dropdown
      .addOptions({'5': '5', '10': '10', '20': '20', all: 'All matching', until: 'Until I stop'})
      .setValue(String(this.plugin.settings.length)).onChange(async value => {
        // Update this.plugin.settings.length.
        this.plugin.settings.length = (value === 'all' || value === 'until' ? value : Number(value)) as QuizLength;
        // Wait for this.plugin.saveSettings.
        await this.plugin.saveSettings();
      }));
    // Call new Setting(el).setName('Default direction').addDropdown with the callback.
    if (settings.quizType !== 'coding') new Setting(el).setName('Multiple-choice direction').addDropdown(dropdown => dropdown
      .addOptions({random: 'Random', forward: 'Term → Definition', reverse: 'Definition → Term'})
      .setValue(this.plugin.settings.direction).onChange(async value => {
        // Update this.plugin.settings.direction.
        this.plugin.settings.direction = value as Direction; await this.plugin.saveSettings();
      }));
    // Call new Setting(el).setName('Default code difficulty').addDropdown with the callback.
    new Setting(el).setName('Default code difficulty').addDropdown(dropdown => dropdown
      .addOptions({easy: 'Easy', medium: 'Medium', hard: 'Hard'}).setValue(this.plugin.settings.difficulty)
      .onChange(async value => { this.plugin.settings.difficulty = value as Difficulty; await this.plugin.saveSettings(); }));
    // Call renderLibrarySettings with el.
    renderLibrarySettings(el, this.plugin);
    // Call renderResetControls with el.
    renderResetControls(el, this.plugin);
    // Initialize toggles from the listed values.
    const toggles: [keyof Pick<Settings, 'dueOnly' | 'rememberTags' | 'inline' | 'reading' | 'livePreview' | 'autoSync'>, string][] = [
      ['dueOnly', 'Due only by default'], ['rememberTags', 'Remember selected tags'],
      ['inline', 'Show inline code practice'], ['reading', 'Reading view widgets'],
      ['livePreview', 'Live Preview widgets'], ['autoSync', 'Automatically sync modified notes']
    ];
    // Process each entry from toggles.
    for (const [key, label] of toggles) new Setting(el).setName(label).addToggle(toggle => toggle
      .setValue(this.plugin.settings[key]).onChange(async value => {
        // Update this.plugin.settings[key].
        this.plugin.settings[key] = value;
        // Wait for this.plugin.saveSettings.
        await this.plugin.saveSettings();
        // Take this branch when ['inline', 'reading', 'livePreview'].includes(key).
        if (['inline', 'reading', 'livePreview'].includes(key)) this.plugin.refreshInline();
      }));
    // Call new Setting(el).setName('Modification debounce (milliseconds)').… with the callback.
    new Setting(el).setName('Modification debounce (milliseconds)').addText(text => text
      .setValue(String(this.plugin.settings.debounceMs)).onChange(async value => {
        // Initialize number from Number(value).
        const number = Number(value);
        // Take this branch when Number.isFinite(number) && number >= 500 && number <= 30000.
        if (Number.isFinite(number) && number >= 500 && number <= 30000) {
          // Update this.plugin.settings.debounceMs.
          this.plugin.settings.debounceMs = number; await this.plugin.saveSettings();
        }
      }));
    // Call new Setting(el).setName('Backend request timeout (seconds)').set… with the callback.
    new Setting(el).setName('Backend request timeout (seconds)').setDesc('Local model generation can take several minutes.')
      .addText(text => text.setValue(String(this.plugin.settings.timeoutSeconds)).onChange(async value => {
        // Initialize number from Number(value).
        const number = Number(value);
        // Take this branch when Number.isFinite(number) && number >= 10 && number <= 3600.
        if (Number.isFinite(number) && number >= 10 && number <= 3600) {
          // Update this.plugin.settings.timeoutSeconds.
          this.plugin.settings.timeoutSeconds = number; await this.plugin.saveSettings();
        }
      }));
    // Add a 'p' element to el.
    el.createEl('p', {text: 'Widget visibility changes apply immediately in the editor. Reopen Reading view to add newly enabled widgets.'});
  }
}
