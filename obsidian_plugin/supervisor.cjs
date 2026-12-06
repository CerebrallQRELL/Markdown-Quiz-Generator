/* Local IPC only. A socket is a lease and the OS releases it on renderer exit. */
const net = require('node:net');
const readline = require('node:readline');
const {existsSync} = require('node:fs');
const {homedir} = require('node:os');
const {join} = require('node:path');
const {execFile} = require('node:child_process');
const {promisify} = require('node:util');
const exec = promisify(execFile);

function dockerCommand() {
  const candidates = process.platform === 'win32'
    ? [
        [process.env.LOCALAPPDATA, 'Programs', 'DockerDesktop'],
        [process.env.LOCALAPPDATA, 'Programs', 'Docker', 'Docker'],
        [process.env.ProgramFiles, 'Docker', 'Docker']
      ].filter(([base]) => base).map(parts => join(...parts, 'resources', 'bin', 'docker.exe'))
    : process.platform === 'darwin'
      ? [join(homedir(), '.docker', 'bin', 'docker'),
          ...['/Applications', join(homedir(), 'Applications')]
            .map(base => join(base, 'Docker.app', 'Contents', 'Resources', 'bin', 'docker'))]
      : [];
  return candidates.find(file => existsSync(file)) || 'docker';
}

class EngineOffline extends Error {
  constructor() { super('Docker Desktop’s Linux engine is offline. Click Start under Local backend.'); }
}

async function docker(...args) {
  const options = {windowsHide: true, timeout: 20000};
  const cli = dockerCommand();
  const {stdout: context} = await exec(cli, ['context', 'inspect', '--format', '{{.Endpoints.docker.Host}}'], options);
  const endpoint = context.trim();
  if (!/^(unix:\/\/\/|npipe:\/\/\/\/\.\/pipe\/)/.test(endpoint)) throw new Error('Select a local Docker Desktop context.');
  try {
    return (await exec(cli, ['--host', endpoint, ...args], options)).stdout.trim();
  } catch (error) {
    if (args[0] === 'ps' && /system cannot find the file specified|no such file or directory|connection refused|cannot connect to the docker daemon/i.test(error.stderr)) {
      throw new EngineOffline();
    }
    throw error;
  }
}

async function startDesktop() {
  try {
    await exec(dockerCommand(), ['desktop', 'start', '--timeout', '120'], {windowsHide: true, timeout: 130000});
  } catch {
    throw new Error('Docker Desktop could not start its Linux engine. Open Docker Desktop, wait for the engine to run, then click Start again.');
  }
}

async function backendId(run) {
  const id = await run('ps', '-aq', '--no-trunc',
    '--filter', 'label=com.docker.compose.project=markdown-quiz',
    '--filter', 'label=com.docker.compose.service=backend',
    '--filter', 'label=com.docker.compose.oneoff=False');
  if (!id) throw new Error('Provision one markdown-quiz backend by clicking Initialize in the plugin settings.');
  if (!/^[a-f0-9]{64}$/.test(id)) throw new Error('Expected exactly one backend in the markdown-quiz Docker Compose project.');
  return id;
}

function requireLoopback(container) {
  const bindings = container.HostConfig.PortBindings?.['8765/tcp'] || [];
  if (bindings.length !== 1 || bindings[0].HostIp !== '127.0.0.1' || bindings[0].HostPort !== '8765') {
    throw new Error('Desktop lifecycle control requires the loopback port 127.0.0.1:8765.');
  }
}

async function localClient(run = docker) {
  const id = await backendId(run);
  const container = JSON.parse(await run('inspect', '--format', '{{json .}}', id));
  requireLoopback(container);
  await run('exec', id, 'python', '/app/bootstrap_server.py', '--ready');
  try {
    return JSON.parse(await run('exec', id, 'python', '-m', 'quiz_backend.credentials', '--show-login'));
  } catch {
    throw new Error('Local credential setup failed. Rebuild the backend with docker compose -f deployment/server/docker-compose.yml -f deployment/local-docker/compose.local.yaml up -d --build.');
  }
}

function manage(run = docker, wake = startDesktop) {
  const leases = new Map();
  const owned = new Map();
  let owner;
  let stopOnExit = false;
  async function inspect(id) {
    return JSON.parse(await run('inspect', '--format', '{{json .}}', id));
  }
  async function stop() {
    if (!owned.size) throw new Error('This supervisor did not start the running backend.');
    const errors = [];
    for (const [id, started] of [...owned].reverse()) {
      try {
        const current = await inspect(id);
        if (current.State.StartedAt !== started) {
          owned.delete(id);
          throw new Error('Another process restarted the container.');
        }
        if (current.State.Running) await run('stop', id);
        owned.delete(id);
      } catch (error) { errors.push(error.message); }
    }
    if (errors.length) throw new Error(errors.join('\n'));
  }
  return {
    async command(client, {action, stopOnExit: preference}) {
      leases.set(client, preference === true);
      if (owned.size && client === owner) stopOnExit = preference === true;
      if (action === 'attach') return;
      if (action === 'stop') {
        if (leases.size > 1) throw new Error('Another Obsidian client is connected.');
        return stop();
      }
      if (action !== 'start') throw new Error('Unknown lifecycle action.');
      let id;
      try { id = await backendId(run); }
      catch (error) {
        if (!(error instanceof EngineOffline)) throw error;
        await wake();
        id = await backendId(run);
      }
      const before = await inspect(id);
      if (before.Config?.Labels?.['org.markdown-quiz.desktop'] !== 'true') {
        if (before.State.Running) return;
        throw new Error('This backend is externally managed.');
      }
      requireLoopback(before);
      const containers = new Set();
      for (const service of ['ollama', 'runner']) {
        const ids = await run('ps', '-aq', '--no-trunc', '--filter', 'label=com.docker.compose.project=markdown-quiz',
          '--filter', 'label=com.docker.compose.service=' + service, '--filter', 'label=com.docker.compose.oneoff=False');
        if (!ids.trim()) throw new Error('Missing ' + service + ' container. Provision the local Docker Compose stack again.');
        for (const companion of ids.split(/\s+/).filter(Boolean)) {
          if (!/^[a-f0-9]{64}$/.test(companion)) throw new Error('Invalid Docker container ID.');
          if (companion !== id) containers.add(companion);
        }
      }
      containers.add(id);
      for (const target of containers) {
        if ((target === id ? before : await inspect(target)).State.Running) continue;
        await run('start', target);
        if (!owned.size) { owner = client; stopOnExit = preference === true; }
        owned.set(target, (await inspect(target)).State.StartedAt);
      }
    },
    async release(client) {
      leases.delete(client);
      if (!leases.size && owned.size && stopOnExit) await stop();
    }
  };
}

function serve(endpoint, manager = manage()) {
  const clients = new Set();
  let queue = Promise.resolve();
  const server = net.createServer(socket => {
    clients.add(socket);
    socket.on('error', () => {});
    readline.createInterface({input: socket}).on('line', line => {
      queue = queue.then(async () => {
        try { await manager.command(socket, JSON.parse(line)); socket.write('{}\n'); }
        catch (error) { socket.write(JSON.stringify({error: error.message}) + '\n'); }
      });
    });
    socket.once('close', () => {
      clients.delete(socket);
      queue = queue.then(() => manager.release(socket)).catch(() => {}).then(() => {
        if (!clients.size) server.close();
      });
    });
  });
  server.on('error', () => process.exit(1)); // A concurrent launch may already own the endpoint.
  server.listen(endpoint);
  setTimeout(() => { if (!clients.size && server.listening) server.close(); }, 10000).unref();
  return server;
}
if (require.main === module) serve(process.argv[2]);
module.exports = {manage, serve, localClient, EngineOffline};
