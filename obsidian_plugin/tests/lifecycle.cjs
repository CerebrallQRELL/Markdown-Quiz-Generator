const {test} = require('node:test');
const assert = require('node:assert/strict');
const {manage, localClient, EngineOffline} = require('../supervisor.cjs');

test('Start wakes an offline engine and retries container discovery', async () => {
  const calls = [];
  let online = false;
  const manager = manage(async action => {
    calls.push(action);
    if (!online) throw new EngineOffline();
    if (action === 'ps') return 'a'.repeat(64);
    if (action === 'inspect') return JSON.stringify({State: {Running: true}});
    throw new Error('Unexpected action');
  }, async () => { calls.push('wake'); online = true; });
  await manager.command('client', {action: 'attach'});
  assert.deepEqual(calls, []);
  await manager.command('client', {action: 'start'});
  assert.deepEqual(calls, ['ps', 'wake', 'ps', 'inspect']);
});

function docker(initial = {}) {
  const id = 'f'.repeat(64);
  const state = {running: false, optedIn: true, started: '', stops: 0, starts: 0, ...initial};
  const manager = manage(async (action, ...args) => {
    if (state.failure) throw new Error(state.failure);
    if (action === 'ps') return id;
    assert.equal(args.at(-1), id);
    if (action === 'inspect') return JSON.stringify({Id: id, Config: {Labels: {'org.markdown-quiz.desktop': String(state.optedIn)}},
      HostConfig: {PortBindings: {'8765/tcp': [{HostIp: '127.0.0.1', HostPort: '8765'}]}},
      State: {Running: state.running, StartedAt: state.started}});
    if (action === 'start') { state.running = true; state.started = String(++state.starts); return; }
    if (action === 'stop') { state.running = false; state.stops++; return; }
    throw new Error('Unexpected Docker command');
  });
  return {manager, state, start: (client, stopOnExit) => manager.command(client, {action: 'start', stopOnExit})};
}

test('local stack starts stopped services and releases only owned containers', async () => {
  const backend = 'a'.repeat(64), runner = 'b'.repeat(64), ollama = 'c'.repeat(64);
  const running = new Set([ollama]);
  const actions = [];
  const manager = manage(async (action, ...args) => {
    const id = args.at(-1);
    if (action === 'ps') return args.includes('label=com.docker.compose.service=runner') ? runner :
      args.includes('label=com.docker.compose.service=ollama') ? ollama : backend;
    if (action === 'inspect') return JSON.stringify({State: {Running: running.has(id), StartedAt: 'time'},
      Config: {Labels: {'org.markdown-quiz.desktop': 'true'}},
      HostConfig: {PortBindings: {'8765/tcp': [{HostIp: '127.0.0.1', HostPort: '8765'}]}}});
    actions.push([action, id]);
    if (action === 'start') running.add(id); else running.delete(id);
  });
  await manager.command('vault', {action: 'start', stopOnExit: true});
  await manager.release('vault');
  assert.deepEqual(actions, [['start', runner], ['start', backend], ['stop', backend], ['stop', runner]]);
  assert.deepEqual([...running], [ollama]);
});

test('desktop credentials are obtained only from the designated loopback backend', async () => {
  const id = 'a'.repeat(64);
  let host = '0.0.0.0';
  const commands = [];
  const run = async (action, ...args) => {
    if (action === 'ps') return id;
    if (action === 'inspect') return JSON.stringify({HostConfig: {PortBindings: {
      '8765/tcp': [{HostIp: host, HostPort: '8765'}]
    }}});
    assert.equal(action, 'exec');
    assert.equal(args[0], id);
    commands.push(args.at(-1));
    return JSON.stringify({username: 'quiz', password: 'test-password'});
  };
  await assert.rejects(localClient(run), /loopback/);
  assert.deepEqual(commands, []);
  host = '127.0.0.1';
  assert.equal((await localClient(run)).password, 'test-password');
  assert.deepEqual(commands, ['--ready', '--show-login']);
});

test('owned lifetime spans all clients and an unexpected disconnect', async () => {
  const {manager, state, start} = docker();
  await start('owner', true);
  await start('second', false);
  await assert.rejects(manager.command('owner', {action: 'stop', stopOnExit: true}), /Another Obsidian/);
  await manager.release('owner');
  assert.equal(state.stops, 0);
  await manager.release('second');
  assert.equal(state.starts, 1);
  assert.equal(state.stops, 1);
});
test('existing instances, external restarts and opt-out survive disconnect', async () => {
  for (const [initial, preference] of [[{running: true}, true], [{}, false], [{}, true]]) {
    const {manager, state, start} = docker(initial);
    await start('owner', preference);
    if (state.starts && preference) {
      state.started = 'external restart';
      await assert.rejects(manager.release('owner'), /restarted/);
    } else await manager.release('owner');
    assert.equal(state.stops, 0);
  }
});
test('failed and externally managed startup cannot confer ownership', async () => {
  for (const initial of [{failure: 'spawn docker ENOENT'}, {failure: 'Docker daemon unavailable'}, {optedIn: false}]) {
    const {manager, state, start} = docker(initial);
    await assert.rejects(start('client', true));
    await manager.release('client');
    assert.equal(state.starts + state.stops, 0);
  }
});
test('manual stop targets the exact owned container', async () => {
  const {manager, state, start} = docker();
  await start('owner', false);
  await manager.command('owner', {action: 'stop', stopOnExit: false});
  assert.equal(state.stops, 1);
  await manager.release('owner');
  assert.equal(state.stops, 1);
});

test('the OS releases a lease when the client process is killed', {timeout: 10000}, async () => {
  const {spawn} = require('node:child_process');
  const {once} = require('node:events');
  const {randomUUID} = require('node:crypto');
  const {join} = require('node:path');
  const endpoint = process.platform === 'win32' ? '\\\\.\\pipe\\mq-test-' + randomUUID()
    : join(require('node:os').tmpdir(), randomUUID() + '.sock');
  const {manager, state} = docker();
  const server = require('../supervisor.cjs').serve(endpoint, manager);
  await once(server, 'listening');
  const client = spawn(process.execPath, ['-e', `
    const socket = require('node:net').connect(process.argv[1]);
    socket.on('connect', () => socket.write(JSON.stringify({action:'start', stopOnExit:true}) + '\\n'));
    socket.on('data', () => process.send('ready'));
  `, endpoint], {stdio: ['ignore', 'ignore', 'ignore', 'ipc']});
  try {
    await once(client, 'message');
    assert.equal(state.starts, 1);
    const closed = once(server, 'close');
    client.kill('SIGKILL');
    await closed;
    assert.equal(state.stops, 1);
  } finally {
    client.kill();
    if (server.listening) server.close();
  }
});
