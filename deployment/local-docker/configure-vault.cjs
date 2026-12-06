const fs = require('node:fs');
const path = require('node:path');
const {randomUUID} = require('node:crypto');

const pluginId = 'markdown-quiz-generator';
const config = '/vault';
const target = path.join(config, 'plugins', pluginId);
const settingsPath = path.join(target, 'data.json');
const enabledPath = path.join(config, 'community-plugins.json');

function readJson(file, fallback) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8').replace(/^\uFEFF/, ''));
  } catch (error) {
    if (error.code === 'ENOENT') return fallback;
    throw new Error(`Could not read ${path.basename(file)}. Check that it contains valid JSON.`);
  }
}

function saveJson(file, value) {
  const temp = `${file}.${randomUUID()}.tmp`;
  try {
    const mode = fs.existsSync(file) ? fs.statSync(file).mode & 0o777 : 0o600;
    fs.writeFileSync(temp, JSON.stringify(value, null, 2) + '\n', {mode, flag: 'wx'});
    fs.renameSync(temp, file);
  } finally {
    fs.rmSync(temp, {force: true});
  }
}

try {
  const settings = readJson(settingsPath, {});
  const enabled = readJson(enabledPath, []);
  if (!settings || typeof settings !== 'object' || Array.isArray(settings)) {
    throw new Error('Expected an object in the plugin settings.');
  }
  if (!Array.isArray(enabled) || enabled.some(id => typeof id !== 'string')) {
    throw new Error('Expected a list of plugin IDs in community-plugins.json.');
  }
  if (settings.connectionMode === 'server') {
    settings.connectionProfiles ??= {};
    settings.connectionProfiles.server = {
      backendUrl: settings.backendUrl, username: settings.username, vaultKey: settings.vaultKey
    };
    settings.vaultKey = settings.connectionProfiles.local?.vaultKey ?? '';
  }
  Object.assign(settings, {
    connectionMode: 'local', backendUrl: 'https://127.0.0.1:8765', autoConnect: true
  });

  fs.mkdirSync(target, {recursive: true});
  for (const file of ['main.js', 'manifest.json', 'styles.css', 'supervisor.cjs']) {
    fs.copyFileSync(path.join(__dirname, file), path.join(target, file));
  }
  saveJson(settingsPath, settings);
  if (!enabled.includes(pluginId)) saveJson(enabledPath, [...enabled, pluginId]);
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
