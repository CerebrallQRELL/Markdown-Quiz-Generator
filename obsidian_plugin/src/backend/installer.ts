import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdir, mkdtemp, rename, rm, stat, writeFile } from 'node:fs/promises';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import { gunzipSync } from 'node:zlib';

declare const __LOCAL_INSTALLER__: string;

async function installerDirectory() {
  const bundle = Buffer.from(__LOCAL_INSTALLER__, 'base64');
  const parent = join(homedir(), '.markdown-quiz', 'installers');
  const target = join(parent, createHash('sha256').update(bundle).digest('hex').slice(0, 16));
  if (await stat(target).then(s => s.isDirectory(), () => false)) return target;
  await mkdir(parent, {recursive: true, mode: 0o700});
  const staging = await mkdtemp(join(parent, 'setup-'));
  try {
    const files: Record<string, string> = JSON.parse(gunzipSync(bundle).toString('utf8'));
    for (const [name, contents] of Object.entries(files)) {
      const file = join(staging, name);
      await mkdir(dirname(file), {recursive: true});
      await writeFile(file, contents);
    }
    // Another vault may have finished extracting the same bundle.
    try { await rename(staging, target); }
    catch (error) { if (!(await stat(target).catch(() => null))?.isDirectory()) throw error; }
    return target;
  } finally {
    await rm(staging, {recursive: true, force: true});
  }
}

export async function installLocalBackend(progress: (message: string) => void) {
  const cwd = await installerDirectory();
  const windows = process.platform === 'win32';
  const args = windows
    ? ['-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', 'deployment/local-docker/install-local.ps1', '-BackendOnly']
    : ['deployment/local-docker/install-local.sh', '--backend-only'];
  await new Promise<void>((resolve, reject) => {
    const child = spawn(windows ? 'powershell.exe' : '/bin/sh', args, {
      cwd, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe']
    });
    let diagnostics = '';
    let lastMessage = '';
    child.stderr.setEncoding('utf8').on('data', chunk => { diagnostics = (diagnostics + chunk).slice(-2000); });
    child.stdout.setEncoding('utf8').on('data', (chunk: string) => {
      const line = chunk.trim().split(/[\r\n]+/).pop();
      if (line) {
        lastMessage = line.slice(0, 300);
        progress(lastMessage);
      }
    });
    child.once('error', reject);
    child.once('close', code => {
      if (code === 0) resolve();
      else reject(new Error('Local Docker setup failed. ' + (diagnostics.trim() || lastMessage || 'Run Initialize again.')));
    });
  });
}
