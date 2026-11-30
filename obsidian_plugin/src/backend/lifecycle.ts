import { fork } from 'node:child_process';
import { connect, Socket } from 'node:net';
import { join } from 'node:path';
import { homedir } from 'node:os';
import { createHash } from 'node:crypto';
import { mkdir, stat } from 'node:fs/promises';

export class LocalDocker {
  private socket?: Socket;
  private pending?: Promise<Socket>;
  private closed = false;
  private queue = Promise.resolve();

  constructor(private helper: string) {}

  private async open() {
    const folder = join(homedir(), '.markdown-quiz');
    await mkdir(folder, {mode: 0o700, recursive: true});
    const endpoint = process.platform === 'win32'
      ? '\\\\.\\pipe\\markdown-quiz-' + createHash('sha256').update(folder).digest('hex').slice(0, 24)
      : join(folder, 'lifecycle.sock');
    const dial = () => new Promise<Socket>((resolve, reject) => {
      const socket = connect(endpoint);
      socket.once('error', reject);
      socket.once('connect', () => resolve(socket));
    });
    let socket: Socket;
    try { socket = await dial(); }
    catch {
      // Some Obsidian installers disable Electron's run-as-Node mode. An administrator
      // can provision a Node executable in the user's private lifecycle directory.
      const runtime = join(folder, process.platform === 'win32' ? 'node.exe' : 'node');
      const hasRuntime = await stat(runtime).then(info => info.isFile(), () => false);
      const child = fork(this.helper, [endpoint], {detached: true, execArgv: [],
        execPath: hasRuntime ? runtime : process.execPath,
        env: {...process.env, ELECTRON_RUN_AS_NODE: '1'}, stdio: ['ignore', 'ignore', 'ignore', 'ipc']});
      child.on('error', () => {});
      child.disconnect();
      child.unref();
      for (let i = 0; ; i++) {
        await new Promise(resolve => setTimeout(resolve, 100));
        try { socket = await dial(); break; }
        catch { if (i >= 29) throw new Error('Local Docker supervisor could not start. Check the plugin installation.'); }
      }
    }
    if (this.closed) { socket.destroy(); throw new Error('Local connection closed.'); }
    this.socket = socket;
    socket.once('close', () => { this.pending = undefined; this.socket = undefined; });
    return socket;
  }

  command(action: 'attach' | 'start' | 'stop', stopOnExit: boolean) {
    const run = this.queue.then(async () => {
      const socket = await (this.pending ??= this.open().catch(error => { this.pending = undefined; throw error; }));
      await new Promise<void>((resolve, reject) => {
        const closed = () => reject(new Error('Local Docker supervisor disconnected.'));
        socket.once('close', closed);
        let buffer = '';
        const read = (chunk: Buffer) => {
          buffer += chunk.toString();
          if (!buffer.includes('\n')) return;
          socket.off('data', read);
          socket.off('close', closed);
          const result = JSON.parse(buffer);
          if (result.error) reject(new Error(result.error)); else resolve();
        };
        socket.on('data', read);
        socket.write(JSON.stringify({action, stopOnExit}) + '\n');
      });
    });
    this.queue = run.catch(() => {});
    return run;
  }

  close() { this.closed = true; this.socket?.destroy(); }
}
