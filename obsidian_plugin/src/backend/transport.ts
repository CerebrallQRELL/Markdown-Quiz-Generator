import { request } from 'node:https';
import { checkServerIdentity } from 'node:tls';

interface RequestOptions {
  url: string;
  method: string;
  body?: string;
  headers: Record<string, string>;
  ca?: string;
  pin?: string;
  timeout: number;
}

export function sendJson(options: RequestOptions): Promise<{status: number; text: string}> {
  const pin = options.pin?.replace(/:/g, '').trim().toLowerCase();
  if (pin && !/^[0-9a-f]{64}$/.test(pin)) throw new Error('Expected a SHA-256 certificate fingerprint.');
  return new Promise((resolve, reject) => {
    const req = request(options.url, {
      method: options.method, headers: {'Content-Type': 'application/json', ...options.headers},
      ca: options.ca || undefined, rejectUnauthorized: true, minVersion: 'TLSv1.2', agent: false,
      checkServerIdentity(host, cert) {
        return checkServerIdentity(host, cert) || (pin && cert.fingerprint256.replace(/:/g, '').toLowerCase() !== pin
          ? new Error('Server certificate fingerprint changed.') : undefined);
      }
    }, response => {
      const chunks: Buffer[] = [];
      response.on('data', chunk => chunks.push(chunk));
      response.on('error', reject);
      response.on('end', () => resolve({status: response.statusCode || 500, text: Buffer.concat(chunks).toString()}));
    });
    req.on('error', reject);
    req.setTimeout(options.timeout, () => req.destroy(new Error('HTTPS request timed out.')));
    req.end(options.body);
  });
}
