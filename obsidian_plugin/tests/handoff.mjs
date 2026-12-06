import assert from 'node:assert/strict';
import {execFileSync, spawn} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {once} from 'node:events';
import {mkdtemp, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {createInterface} from 'node:readline';
import {test} from 'node:test';
import {build} from 'esbuild';

const startServer = `
import json, os, sys
from pathlib import Path
from unittest.mock import patch
from deployment.images.bootstrap_server import prepare_security
from quiz_backend.api import main
from quiz_backend.credentials import Credentials

root = Path(sys.argv[1])
prepare_security(root)
print(json.dumps(Credentials(root).login()), flush=True)
os.environ['DATA_PATH'] = str(root / 'data')
with patch('quiz_backend.quiz.term_quiz.request_json', return_value={'verdict': 'pass', 'wrong_answers': ['Stone', 'Brick', 'Sand']}):
    main(['--port', sys.argv[2], '--tls-cert', str(root / 'server.crt'), '--tls-key', str(root / 'server.key')])
`;

test('two installations use the same login and recover their own data on handoff and restart', {timeout: 45000}, async t => {
  for (const executable of ['openssl', 'python']) {
    try { execFileSync(executable, [executable === 'python' ? '--version' : 'version'], {stdio: 'ignore'}); }
    catch { t.skip(executable + ' is required for the HTTPS integration test'); return; }
  }
  const folder = await mkdtemp(join(tmpdir(), 'mq-handoff-'));
  let server;
  let port = 0;
  async function start() {
    server = spawn('python', ['-u', '-c', startServer, folder, String(port)], {
      cwd: resolve('..'), stdio: ['ignore', 'pipe', 'inherit'], env: {...process.env, QUIZ_HOSTNAME: 'localhost'}
    });
    const lines = createInterface({input: server.stdout});
    let login;
    for await (const line of lines) {
      if (!login) login = JSON.parse(line);
      const ready = /ready on HTTPS port (\d+)/.exec(line);
      if (ready) { port = Number(ready[1]); return login; }
    }
    throw new Error('Test server exited before readiness');
  }
  async function stop() {
    if (server && server.exitCode === null && server.signalCode === null) {
      const closed = once(server, 'close');
      server.kill();
      await closed;
    }
  }
  t.after(async () => { await stop(); await rm(folder, {recursive: true, force: true}); });
  const {username, password} = await start();
  const result = await build({entryPoints: ['src/backend/api.ts'], bundle: true, platform: 'node', format: 'esm', write: false});
  const {QuizClient} = await import('data:text/javascript;base64,' + Buffer.from(result.outputFiles[0].contents).toString('base64'));
  globalThis.window = globalThis;
  const settings = {username, backendUrl: 'https://127.0.0.1:' + port, vaultKey: 'copied-plugin-settings',
    connectionMode: 'server', timeoutSeconds: 8};
  const install = () => {
    const device = randomUUID();
    return new QuizClient(() => settings, () => password, () => device);
  };
  const gui = install(), laptop = install();
  const upload = (client, tag) => client.call('/sync/file', {source_file: 'same.md',
    content: '#quiz #' + tag + '\nOak:: A tree\nRose:: A flower\nLime:: A fruit\nBeet:: A root'});
  await upload(gui, 'Desktop');
  const state = await gui.quiz('start', {quiz_type: 'multiple-choice', direction: 'reverse', length: 1});
  const answered = await gui.quiz('answer', {session_id: state.session_id, question_id: state.question.question_id,
    request_id: 'one-answer', answer_id: state.question.answers[0].id});
  await upload(laptop, 'Laptop');
  await assert.rejects(laptop.quiz('resume', {session_id: state.session_id}), /Session not found/);
  const stats = await laptop.call('/stats');
  assert.equal(stats.correct + stats.incorrect, 0);
  for (let round = 0; round < 3; round++) {
    const [a, b] = await Promise.all([gui.tags(), laptop.tags()]);
    assert.ok(a.tags.includes('Desktop') && !a.tags.includes('Laptop'));
    assert.ok(b.tags.includes('Laptop') && !b.tags.includes('Desktop'));
  }
  await laptop.call('/sync/manifest', {files: []});
  await stop();
  const restarted = await start();
  assert.ok(restarted.username === username && restarted.password === password);
  await assert.rejects(laptop.call('/sync/status', undefined, true), /Vault connection expired/);
  assert.deepEqual((await gui.quiz('resume', {session_id: state.session_id})).question, answered.question);
  assert.ok((await gui.tags()).tags.includes('Desktop'));
  assert.equal((await laptop.call('/stats')).total, 0);
});
