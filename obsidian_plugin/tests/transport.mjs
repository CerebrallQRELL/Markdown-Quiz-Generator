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
import {X509Certificate} from 'node:crypto';

test('HTTPS transport checks trust, hostname and SHA-256 pin before sending data', async t => {
  try { execFileSync('openssl', ['version'], {stdio: 'ignore'}); }
  catch { t.skip('OpenSSL is required for a temporary TLS certificate'); return; }
  const dir = await mkdtemp(join(tmpdir(), 'mq-cert-'));
  t.after(() => rm(dir, {recursive: true, force: true}));
  execFileSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
    '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost', '-out', 'cert.pem', '-keyout', 'key.pem'],
    {cwd: dir, stdio: 'ignore'});
  const ca = await readFile(join(dir, 'cert.pem'), 'utf8');
  const pin = new X509Certificate(ca).fingerprint256;
  let received = 0;
  const server = createServer({cert: ca, key: await readFile(join(dir, 'key.pem'))}, (_, res) => {
    received++;
    res.end('{}');
  });
  setDefaultResultOrder('ipv4first');
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise(resolve => server.close(resolve)));
  const result = await build({entryPoints: ['src/backend/transport.ts'], bundle: true, platform: 'node', format: 'esm', write: false});
  const {sendJson} = await import('data:text/javascript;base64,' + Buffer.from(result.outputFiles[0].contents).toString('base64'));
  const options = {url: 'https://localhost:' + server.address().port, ca, pin, timeout: 1000, method: 'GET', headers: {}};
  assert.equal((await sendJson(options)).status, 200);
  await assert.rejects(sendJson({...options, ca: ''}), /cert/i);
  await assert.rejects(sendJson({...options, pin: '00'.repeat(32)}), /fingerprint/);
  await assert.rejects(sendJson({...options, url: options.url.replace('localhost', '127.0.0.1')}), /altname|IP address|hostname/i);
  assert.equal(received, 1);
});
