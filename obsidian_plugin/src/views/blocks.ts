// Import types from ../types.
import type { CodeBlock } from '../types';

/** Mirror the legacy Python lookup key. Executable source comes from the backend. */
export function normalizeCode(code: string): string {
  // Initialize lines from code.split(/\r\n|[\r\n\v\f\u001c-\u001e\u0085\u2028\u2029]/u).
  const lines = code.split(/\r\n|[\r\n\v\f\u001c-\u001e\u0085\u2028\u2029]/u);
  // Initialize pythonWhitespace from /[\t-\r\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\….
  const pythonWhitespace = /[\t-\r\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+$/u;
  // Return lines.map(line => line.replace(pythonWhitespace, '')).join('\n')…(…).
  return lines.map(line => line.replace(pythonWhitespace, '')).join('\n').replace(/^\n+|\n+$/g, '');
}

// Locate fenced Python blocks and count repeated examples.
export function findBlocks(text: string): CodeBlock[] {
  // Initialize blocks from [].
  const blocks: CodeBlock[] = [];
  // Initialize lines from text.split('\n').
  const lines = text.split('\n');
  // Initialize occurrences from new Map<string, number>().
  const occurrences = new Map<string, number>();
  // Initialize fence from ''.
  let fence = '', language = '', startLine = 0, start = 0, offset = 0;
  // Initialize code from [].
  let code: string[] = [];
  // Repeat while index < lines.length.
  for (let index = 0; index < lines.length; index++) {
    // Initialize raw from lines[index].
    const raw = lines[index];
    // Initialize line from raw.trim().
    const line = raw.trim();
    // Take this branch when fence.
    if (fence) {
      // Initialize close from new RegExp(`^${fence[0]}{${fence.length},}\\s*$`).
      const close = new RegExp(`^${fence[0]}{${fence.length},}\\s*$`);
      // Take this branch when close.test(line).
      if (close.test(line)) {
        // Initialize normalized from normalizeCode(code.join('\n')).
        const normalized = normalizeCode(code.join('\n'));
        // Take this branch when ['python', 'py'].includes(language) && normalized.
        if (['python', 'py'].includes(language) && normalized) {
          // Initialize occurrence from (occurrences.get(normalized) ?? 0) + 1.
          const occurrence = (occurrences.get(normalized) ?? 0) + 1;
          // Call occurrences.set with normalized.
          occurrences.set(normalized, occurrence);
          // Append the configured fields to blocks.
          blocks.push({code: normalized, occurrence, from: start, to: offset + raw.length, startLine, endLine: index});
        }
        // Update fence.
        fence = ''; code = [];
      } else code.push(raw);
    } else {
      // Initialize match from /^(`{3,}|~{3,})\s*([^\s`]*)[^`]*$/.exec(line).
      const match = /^(`{3,}|~{3,})\s*([^\s`]*)[^`]*$/.exec(line);
      // Take this branch when match.
      if (match) { fence = match[1]; language = match[2].toLowerCase(); startLine = index; start = offset; }
    }
    // Update offset.
    offset += raw.length + 1;
  }
  // Return blocks.
  return blocks;
}

// Hash normalized source to match the backend record.
export async function codeHash(code: string): Promise<string> {
  // Initialize hash from await crypto.subtle.digest('SHA-256', new TextEncoder().encode(n….
  const hash = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(normalizeCode(code)));
  // Return [...new Uint8Array(hash)].map(value => value.toString(16).padSta…(…).
  return [...new Uint8Array(hash)].map(value => value.toString(16).padStart(2, '0')).join('');
}
