// Import dependencies from obsidian.
import { loadPrism } from 'obsidian';
// Import types from ../types.
import type { CodingQuestion } from '../types';

/** Only blank values are mutable. Protected code is never an editable document. */
class BlankModel {
  // Track template.
  readonly template: string;
  // Track blanks.
  readonly blanks: ReadonlyArray<Readonly<{id: string; marker: string}>>;
  // Track values.
  private values: Record<string, string>;
  // Initialize this instance from the supplied arguments.
  constructor(question: CodingQuestion) {
    // Update this.template.
    this.template = question.blank_code;
    // Update this.blanks.
    this.blanks = Object.freeze(question.blanks.map(b => Object.freeze({id: b.id, marker: b.marker})));
    // Update this.values.
    this.values = Object.fromEntries(this.blanks.map(b => [b.id, question.draft[b.id] ?? '']));
    // Call Object.defineProperty with this.
    Object.defineProperty(this, 'template', {writable: false});
  }
  // Set.
  set(id: string, value: string) { if (!this.blanks.some(b => b.id === id)) throw new Error('Protected code cannot be edited.'); this.values[id] = value; }
  // Answers.
  answers() { return {...this.values}; }
}

// Render Prism tokens with text nodes, never untrusted HTML.
function tokens(parent: HTMLElement, values: any) {
  // Take this branch when typeof values === 'string'.
  if (typeof values === 'string') { parent.append(document.createTextNode(values)); return; }
  // Take this branch when Array.isArray(values).
  if (Array.isArray(values)) { for (const token of values) tokens(parent, token); return; }
  // Initialize span from parent.createSpan({cls: `token ${values.type}`}).
  const span = parent.createSpan({cls: `token ${values.type}`}); tokens(span, values.content);
}

// Mount blank editor.
export function mountBlankEditor(host: HTMLElement, question: CodingQuestion, change: (answers: Record<string, string>) => void,
  run: () => void, disabled = false) {
  // Initialize model from new BlankModel(question).
  const model = new BlankModel(question);
  // Initialize code from host.createEl(…).
  const code = host.createEl('div', {cls: 'mq-code-editor', attr: {role: 'group', 'aria-label': 'Python code with editable blanks'}});
  // Initialize inputs from [].
  const inputs: HTMLTextAreaElement[] = [];
  // Initialize disposed from false.
  let disposed = false;
  // Define the highlight callback.
  const highlight = (element: HTMLElement, text: string) => {
    // Update element.textContent.
    element.textContent = text;
    void loadPrism().then(prism => {
      // Take this branch when disposed || element.textContent !== text || !prism.languages.python.
      if (disposed || element.textContent !== text || !prism.languages.python) return;
      // Clear the contents of element.
      element.empty(); tokens(element, prism.tokenize(text, prism.languages.python));
    });
  };
  // Initialize markerPattern from /<BLANK_\d+>/g.
  const markerPattern = /<BLANK_\d+>/g;
  // Initialize cursor from 0.
  let cursor = 0;
  // Process each entry from question.blank_code.matchAll(markerPattern).
  for (const match of question.blank_code.matchAll(markerPattern)) {
    // Initialize blank from question.blanks.find(b => b.marker === match[0]).
    const blank = question.blanks.find(b => b.marker === match[0]);
    // Take this branch when !blank.
    if (!blank) continue;
    // Initialize protectedPart from code.createSpan({cls: 'mq-protected'}).
    const protectedPart = code.createSpan({cls: 'mq-protected'});
    // Call highlight with protectedPart.
    highlight(protectedPart, question.blank_code.slice(cursor, match.index));
    // Initialize wrap from code.createSpan({cls: 'mq-code-blank'}).
    const wrap = code.createSpan({cls: 'mq-code-blank'});
    // Initialize paint from wrap.createSpan(…).
    const paint = wrap.createSpan({cls: 'mq-blank-highlight', attr: {'aria-hidden': 'true'}});
    // Initialize input from wrap.createEl(…).
    const input = wrap.createEl('textarea', {attr: {rows: '1', spellcheck: 'false', 'aria-label': `Editable ${blank.id.replace('_', ' ')}`}});
    // Update input.value.
    input.value = model.answers()[blank.id]; input.disabled = disabled; input.wrap = 'off';
    // Define the resize callback.
    const resize = () => {
      // Initialize lines from input.value.split('\n').
      const lines = input.value.split('\n');
      // Update wrap.style.width.
      wrap.style.width = `${Math.max(6, ...lines.map(line => line.length + 1))}ch`;
      // Update wrap.style.height.
      wrap.style.height = `${Math.max(1, lines.length) * 1.6}em`;
      // Call highlight with paint.
      highlight(paint, input.value || ' ');
    };
    // Handle 'input' events on input.
    input.addEventListener('input', () => { model.set(blank.id, input.value); wrap.classList.remove('mq-wrong', 'mq-correct'); resize(); change(model.answers()); });
    // Handle 'keydown' events on input.
    input.addEventListener('keydown', event => {
      // Take this branch when event.key === 'Tab'.
      if (event.key === 'Tab') {
        // Call event.preventDefault.
        event.preventDefault(); event.stopPropagation();
        // Initialize index from inputs.indexOf(input).
        const index = inputs.indexOf(input);
        // Call inputs[(index + (event.shiftKey ? -1 : 1) + inputs.length) % inp….
        inputs[(index + (event.shiftKey ? -1 : 1) + inputs.length) % inputs.length]?.focus();
      } else if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
        // Call event.preventDefault.
        event.preventDefault(); event.stopPropagation(); run();
      } else if (event.key === 'Enter') {
        // Call event.preventDefault.
        event.preventDefault();
        // Initialize line from input.value.slice(0, input.selectionStart).split('\n').pop() ?? ''.
        const line = input.value.slice(0, input.selectionStart).split('\n').pop() ?? '';
        // Initialize indent from /^\s*/.exec(line)?.[0] ?? ''.
        const indent = /^\s*/.exec(line)?.[0] ?? '';
        // Call input.setRangeText with '\n' + indent + (line.trimEnd().endsWith(':') ? ' ' : '').
        input.setRangeText('\n' + indent + (line.trimEnd().endsWith(':') ? '    ' : ''), input.selectionStart, input.selectionEnd, 'end');
        // Call input.dispatchEvent with new Event('input').
        input.dispatchEvent(new Event('input'));
      }
    });
    // Each blank is a separate native editing surface. Selection, paste, delete,
    // backspace and undo cannot cross into protected text or another blank.
    if (question.result && question.result.status !== 'sandbox_failure') wrap.classList.add(question.result.correct ? 'mq-correct' : 'mq-wrong');
    // Append input to inputs.
    inputs.push(input); resize(); cursor = match.index! + match[0].length;
  }
  // Call highlight with code.createSpan({cls: 'mq-protected'}).
  highlight(code.createSpan({cls: 'mq-protected'}), question.blank_code.slice(cursor));
  // Return {model, inputs, dispose: () => { disposed = true; code.remove(); }}.
  return {model, inputs, dispose: () => { disposed = true; code.remove(); }};
}
