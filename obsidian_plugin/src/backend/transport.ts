import { createHmac, timingSafeEqual } from 'node:crypto';
import { request } from 'node:https';

interface JsonRequest {
  url: string;
  method: string;
  body?: string;
  headers: Record<string, string>;
  timeout: number;
  signal?: AbortSignal;
}

function exchange(options: JsonRequest, tls: {ca?: string, rejectUnauthorized: boolean}, limit?: number):
    Promise<{status: number; text: string}> {
  return new Promise((resolve, reject) => {
    const req = request(options.url, {
      ...tls, minVersion: 'TLSv1.2', agent: false, signal: options.signal, method: options.method,
      headers: {'Content-Type': 'application/json', ...options.headers}
    }, response => {
      const chunks: Buffer[] = [];
      let size = 0;
      response.on('data', chunk => {
        size += chunk.length;
        if (limit && size > limit) req.destroy(new Error('Invalid server authority response.'));
        else chunks.push(chunk);
      });
      response.on('error', reject);
      response.on('end', () => resolve({status: response.statusCode || 500, text: Buffer.concat(chunks).toString()}));
    });
    req.on('error', reject);
    req.setTimeout(options.timeout, () => req.destroy(new Error('HTTPS request timed out.')));
    req.end(options.body);
  });
}

/** One instance per connection scope. Credentials and notes always use verified TLS. */
export class ServerTransport {
  private authority?: Promise<string>;

  async send(options: JsonRequest & {base: string, password: string}) {
    if (!this.authority) {
      try { return await exchange(options, {rejectUnauthorized: true}); }
      catch (error) {
        const code = (error as NodeJS.ErrnoException).code || '';
        if (!options.password || !['UNABLE_TO_VERIFY_LEAF_SIGNATURE', 'SELF_SIGNED_CERT_IN_CHAIN',
          'UNABLE_TO_GET_ISSUER_CERT_LOCALLY', 'DEPTH_ZERO_SELF_SIGNED_CERT'].includes(code)) throw error;
      }
      this.authority ??= this.readAuthority(options).catch(error => { this.authority = undefined; throw error; });
    }
    return exchange(options, {ca: await this.authority, rejectUnauthorized: true});
  }

  private async readAuthority(options: JsonRequest & {base: string, password: string}) {
    // This public lookup carries no headers, credentials, or vault data. Authenticate its
    // result with the server-generated random password before using it as a trust anchor.
    const reply = await exchange({url: options.base + '/api/v1/auth/authority', headers: {}, method: 'GET',
      signal: options.signal, timeout: options.timeout}, {rejectUnauthorized: false}, 16384);
    if (reply.status !== 200) throw new Error('Update the backend and check the quiz API URL.');
    const {ca, signature} = JSON.parse(reply.text);
    if (typeof ca !== 'string' || typeof signature !== 'string' || !/^[a-f0-9]{64}$/.test(signature) ||
        !timingSafeEqual(createHmac('sha256', options.password).update(ca).digest(), Buffer.from(signature, 'hex'))) {
      throw new Error('Could not verify this server. Check the URL and server password.');
    }
    return ca as string;
  }
}
