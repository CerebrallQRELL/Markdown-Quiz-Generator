// Import dependencies from ./serviceSettings.
import { renderApiSettings, renderResetControls } from './serviceSettings';
// Import dependencies from ./librarySettings.
import { renderLibrarySettings } from './librarySettings';
// Import dependencies from ./modelPicker.
import { renderModelPicker } from './modelPicker';
// Import dependencies from obsidian.
import { App, type ButtonComponent, PluginSettingTab, Setting } from 'obsidian';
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
  autoConnect: true, connectionMode: 'local', vaultKey: '', quizType: 'multiple-choice', collapsed: {}, sessionIds: {}, dateFrom: '', dateTo: '', currentOnly: false,
  // Supply python imports for the enclosing object.
  pythonImports: '', quizModels: {'multiple-choice': 'qwen2.5:3b'}, autoStart: false, stopOnExit: false, username: 'quiz', ollamaModel: 'qwen2.5-coder:7b', excludeTags: [], tagHistory: {},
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

/** Keep saved vault keys for the one-time migration of existing server data. */
export function dockerConnectionSettings(settings: Settings): Settings {
  const cleaned = {...settings};
  for (const key of ['pythonPath', 'certificatePin', 'certificateAuthority'] as const) {
    delete (cleaned as Settings & Partial<Record<typeof key, string>>)[key];
  }
  if (settings.connectionProfiles) {
    cleaned.connectionProfiles = {};
    for (const mode of ['local', 'server'] as const) {
      const profile = settings.connectionProfiles[mode];
      if (profile) cleaned.connectionProfiles[mode] = {
        backendUrl: profile.backendUrl, vaultKey: profile.vaultKey, username: profile.username ?? defaults.username
      };
    }
  }
  if (cleaned.connectionMode !== 'server') {
    cleaned.connectionMode = 'local';
    cleaned.backendUrl = defaults.backendUrl;
  }
  return cleaned;
}

export function switchConnectionMode(settings: Settings, mode: Settings['connectionMode']) {
  if (settings.connectionMode === mode) return;
  const profiles = settings.connectionProfiles ??= {};
  const {backendUrl, username, vaultKey} = settings;
  profiles[settings.connectionMode] = {backendUrl, username, vaultKey};
  Object.assign(settings, profiles[mode] ?? {
    backendUrl: mode === 'local' ? defaults.backendUrl : '', username: defaults.username, vaultKey
  }, {connectionMode: mode});
}

export class QuizSettingsTab extends PluginSettingTab {
  // Initialize this instance from the supplied arguments.
  constructor(app: App, private plugin: QuizPlugin) { super(app, plugin); }
  // Build the settings controls.
  private monitor?: number;
  hide() {
    window.clearInterval(this.monitor);
    this.monitor = undefined;
  }
  display(): void {
    this.hide();
    // Initialize el from this.containerEl.
    const el = this.containerEl;
    // Clear the contents of el.
    el.empty();
    // Add a 'h2' element to el.
    el.createEl('h2', {text: 'Markdown Quiz Generator'});
    // Add a 'p' element to el.
    const plugin = this.plugin;
    const settings = plugin.settings;
    el.createEl('h3', {text: 'Backend connection'});
    const status = el.createEl('p', {text: plugin.connectionStatus, attr: {role: 'status'}});
    const run = async (operation: () => Promise<unknown>) => {
      try { await operation(); }
      catch (error) { if (!status.isConnected) return; plugin.connectionStatus = error instanceof Error ? error.message : String(error); }
      status.textContent = plugin.connectionStatus;
    };
    let polling = false;
    let initializeButton: ButtonComponent | undefined;
    this.monitor = window.setInterval(async () => {
      if (plugin.connected && !polling) {
        polling = true;
        try { await plugin.testConnection(); } finally { polling = false; }
      }
      status.textContent = plugin.connectionStatus;
      initializeButton?.setDisabled(plugin.initializingLocalBackend);
    }, 5000);
    new Setting(el).setName('Connection mode').addDropdown(dropdown =>
      dropdown.addOptions({local: 'Local Docker', server: 'Remote Docker Server'}).setValue(settings.connectionMode)
        .onChange(async value => {
          plugin.disconnectBackend(true);
          switchConnectionMode(settings, value as Settings['connectionMode']);
          await plugin.saveSettings(); this.display();
        }));
    new Setting(el).setName('Connect when Obsidian opens').addToggle(toggle => toggle.setValue(settings.autoConnect)
      .onChange(async enabled => { settings.autoConnect = enabled; await plugin.saveSettings(); }));
    if (settings.connectionMode === 'server') {
      const change = async (key: 'backendUrl' | 'username', value: string) => {
        if (settings[key] === value.trim()) return;
        plugin.disconnectBackend(true);
        settings[key] = value.trim();
        status.textContent = plugin.connectionStatus;
        passwordInput.value = plugin.serverPassword;
        await plugin.saveSettings();
      };
      new Setting(el).setName('Server URL').setDesc('Use the HTTPS quiz API address, usually on port 8765.')
        .addText(t => { t.setPlaceholder('https://nas.example.org:8765').setValue(settings.backendUrl);
          t.inputEl.onchange = () => void change('backendUrl', t.getValue()); });
      new Setting(el).setName('Username').addText(t => { t.setValue(settings.username);
        t.inputEl.onchange = () => void change('username', t.getValue()); });
      let passwordInput: HTMLInputElement;
      new Setting(el).setName('Password').addText(t => {
        passwordInput = t.inputEl;
        passwordInput.type = 'password';
        t.setValue(plugin.serverPassword);
        passwordInput.onchange = () => {
          plugin.disconnectBackend();
          plugin.serverPassword = t.getValue();
          status.textContent = plugin.connectionStatus;
        };
      });
    } else if (!plugin.dockerDesktop) {
      new Setting(el).setName('Initialize local Docker')
        .setDesc('Run the installer and connect this vault. The first run may ask for administrator access and download several GB of models.')
        .addButton(button => {
          initializeButton = button;
          button.setButtonText('Initialize').setDisabled(plugin.initializingLocalBackend).onClick(async () => {
            button.setDisabled(true);
            const setup = plugin.initializeLocalBackend();
            status.textContent = plugin.connectionStatus;
            await run(() => setup);
            if (status.isConnected) this.display();
          });
        });
      for (const [key, label] of [['autoStart', 'Start local backend on connect'], ['stopOnExit', 'Stop owned backend on exit']] as const)
        new Setting(el).setName(label).addToggle(toggle => toggle.setValue(settings[key]).onChange(async value => {
          settings[key] = value; await plugin.saveSettings(); await plugin.setShutdownPreference();
        }));
      new Setting(el).setName('Local Docker service').addButton(b => b.setButtonText('Start').onClick(() =>
        run(() => plugin.startBackend())))
        .addButton(b => b.setButtonText('Stop').onClick(() => run(async () => {
          await plugin.stopBackend(); plugin.disconnectBackend();
        })));
    }
    new Setting(el).setName('Connection').addButton(b => b.setButtonText('Connect').onClick(() => run(async () => {
      status.textContent = 'Connecting…';
      await plugin.connectBackend();
      this.display();
    }))).addButton(b => b.setButtonText('Disconnect').onClick(() => {
      plugin.disconnectBackend(); status.textContent = plugin.connectionStatus;
    })).addButton(b => b.setButtonText('Test Connection').onClick(() => run(() => plugin.testConnection())));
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
