import assert from 'node:assert/strict';
import {test} from 'node:test';
import {build} from 'esbuild';
import {execFileSync} from 'node:child_process';
import {createServer} from 'node:https';
import {mkdtemp, readFile, rm} from 'node:fs/promises';
import {once} from 'node:events';
import {setDefaultResultOrder} from 'node:dns';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {createHmac} from 'node:crypto';

test('A generated password authenticates private TLS before the plugin sends login or notes', async t => {
  try { execFileSync('openssl', ['version'], {stdio: 'ignore'}); }
  catch { t.skip('OpenSSL is required for a temporary TLS certificate'); return; }
  const dir = await mkdtemp(join(tmpdir(), 'mq-cert-'));
  t.after(() => rm(dir, {recursive: true, force: true}));
  execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
    '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost', '-out', 'cert.pem', '-keyout', 'key.pem'],
    {cwd: dir, stdio: 'ignore'});
  const ca = await readFile(join(dir, 'cert.pem'), 'utf8');
  const password = 'random-test-server-password';
  let received = 0;
  let lookups = 0;
  const server = createServer({cert: ca, key: await readFile(join(dir, 'key.pem'))}, (req, res) => {
    if (req.url === '/api/v1/auth/authority') {
      assert.equal(req.method, 'GET');
      assert.equal(req.headers.authorization, undefined);
      assert.equal(req.headers['x-quiz-vault'], undefined);
      lookups++;
      res.end(JSON.stringify({ca, signature: createHmac('sha256', password).update(ca).digest('hex')}));
    } else {
      received++;
      assert.equal(req.headers.authorization, 'Basic test');
      res.end('{}');
    }
  });
  setDefaultResultOrder('ipv4first');
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise(resolve => server.close(resolve)));
  const result = await build({entryPoints: ['src/backend/transport.ts'], bundle: true, platform: 'node', format: 'esm', write: false});
  const {ServerTransport} = await import('data:text/javascript;base64,' + Buffer.from(result.outputFiles[0].contents).toString('base64'));
  const base = 'https://localhost:' + server.address().port;
  const options = {base, url: base + '/api/v1/sync/file', password, timeout: 1000, method: 'POST',
    headers: {Authorization: 'Basic test', 'X-Quiz-Vault': 'private'}, body: '{"content":"private note"}'};
  const transport = new ServerTransport();
  assert.equal((await transport.send(options)).status, 200);
  assert.equal((await transport.send(options)).status, 200);
  assert.equal(lookups, 1);
  await assert.rejects(new ServerTransport().send({...options, password: 'incorrect'}), /verify this server/);
  const wrongHost = base.replace('localhost', '127.0.0.1');
  await assert.rejects(new ServerTransport().send({...options, base: wrongHost, url: wrongHost + '/api/v1/tags'}), /altname|IP address|hostname/i);
  assert.equal(received, 2);
});
