const fs = require('node:fs');
const path = require('node:path');

const owner = Number(process.env.PUID || 1000);
const group = Number(process.env.PGID || 1000);
const vault = '/config/vault';
const obsidian = path.join(vault, '.obsidian');
const pluginId = 'markdown-quiz-generator';
const plugin = path.join(obsidian, 'plugins', pluginId);

function mkdir(folder) {
  fs.mkdirSync(folder, {recursive: true});
  fs.chownSync(folder, owner, group);
}

function save(file, value) {
  fs.writeFileSync(file, JSON.stringify(value, null, 2) + '\n', {mode: 0o600});
  fs.chownSync(file, owner, group);
}

mkdir(vault);
mkdir(obsidian);
mkdir(path.join(obsidian, 'plugins'));
mkdir(plugin);
for (const file of ['main.js', 'manifest.json', 'styles.css', 'supervisor.cjs']) {
  fs.copyFileSync(path.join('/plugin', file), path.join(plugin, file));
  fs.chownSync(path.join(plugin, file), owner, group);
}

const settingsFile = path.join(plugin, 'data.json');
if (!fs.existsSync(settingsFile)) {
  save(settingsFile, {
    connectionMode: 'server',
    backendUrl: 'https://backend:8765',
    username: 'quiz',
    autoConnect: true
  });
}

const enabledFile = path.join(obsidian, 'community-plugins.json');
const enabled = fs.existsSync(enabledFile) ? JSON.parse(fs.readFileSync(enabledFile, 'utf8')) : [];
if (!Array.isArray(enabled)) throw new Error('community-plugins.json must be a JSON array');
if (!enabled.includes(pluginId)) save(enabledFile, [...enabled, pluginId]);
