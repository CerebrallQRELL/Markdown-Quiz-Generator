/** Multiple-choice, coding and recovery controls used by both quiz surfaces. */
import type { SessionController } from '../quiz/session';
// Import dependencies from ./CodeBlankEditor.
import { mountBlankEditor } from './CodeBlankEditor';

/** Shared recovery controls for sidebar and inline sessions. */
export function renderSessionError(host: HTMLElement, controller: SessionController, fallback = '', disabled = controller.busy): string {
  // Initialize message from controller.error || controller.state?.preparation_error || fallback.
  const message = controller.error || (controller.busy ? '' : controller.state?.preparation_error) || fallback;
  // Take this branch when !message.
  if (!message) return '';
  // Add a 'p' element to host.
  host.createEl('p', {text: message, cls: 'mq-error', attr: {role: 'alert'}});
  // Define the button callback.
  const button = (text: string, action: 'skip' | 'retry') => {
    // Initialize element from host.createEl('button', {text}).
    const element = host.createEl('button', {text});
    // Update element.disabled.
    element.disabled = disabled;
    // Handle 'click' events on element.
    element.addEventListener('click', () => void controller.perform(action));
  };
  // Take this branch when controller.state && !controller.state.complete.
  if (controller.state && !controller.state.complete) button('Skip question', 'skip');
  // Take this branch when controller.state?.preparation_error.
  if (controller.state?.preparation_error) button('Retry question', 'retry');
  // Return message.
  return message;
}

// Mastery text.
function masteryText(score: number, due?: string) {
  // Initialize level from score >= 4 ? 'Mastered' : score >= 2 ? 'Familiar' : score > 0 ? ….
  const level = score >= 4 ? 'Mastered' : score >= 2 ? 'Familiar' : score > 0 ? 'Learning' : 'New';
  // Take this branch when !due.
  if (!due) return `Mastery: ${level}`;
  // Initialize date from new Date(due).
  const date = new Date(due), now = new Date(), tomorrow = new Date(); tomorrow.setDate(now.getDate() + 1);
  // Initialize label from date <= now ? 'Now' : date.toDateString() === tomorrow.toDateStr….
  const label = date <= now ? 'Now' : date.toDateString() === tomorrow.toDateString() ? 'Tomorrow' : date.toLocaleDateString();
  // Return `Mastery: ${level} · Review due: ${label}`.
  return `Mastery: ${level} · Review due: ${label}`;
}

// Render coding.
export function renderCoding(host: HTMLElement, controller: SessionController) {
  // Initialize question from controller.state?.question.
  const question = controller.state?.question;
  // Take this branch when !question || question.type !== 'coding'.
  if (!question || question.type !== 'coding') return () => {};
  // Add a 'small' element to host.
  host.createEl('small', {text: masteryText(question.mastery, question.next_review)});
  // Initialize difficultyLabel from host.createEl('label', {cls: 'mq-field', text: 'Difficulty'}).
  const difficultyLabel = host.createEl('label', {cls: 'mq-field', text: 'Difficulty'});
  // Initialize difficulty from difficultyLabel.createEl(…).
  const difficulty = difficultyLabel.createEl('select', {attr: {'aria-label': 'Coding difficulty'}});
  // Process each entry from ['easy', 'medium', 'hard'].
  for (const value of ['easy', 'medium', 'hard']) difficulty.createEl('option', {value, text: value});
  // Update difficulty.value.
  difficulty.value = controller.state?.difficulty ?? question.difficulty;
  // Update difficulty.disabled.
  difficulty.disabled = controller.busy;
  // Handle 'change' events on difficulty.
  difficulty.addEventListener('change', () => void controller.perform('difficulty', {difficulty: difficulty.value}));
  // Take this branch when question.attempts.length.
  if (question.attempts.length) host.createEl('small', {text: 'Difficulty changes apply to the next question.'});
  const terminal = question.terminal;
  const waiting = !!terminal?.waiting && !question.completed;
  const interactive = !!(question.needs_input || question.stdin_text || terminal);
  // Initialize answers from {...question.draft}.
  let answers = {...question.draft};
  // Define the run callback.
  const run = () => { if (controller.busy || question.completed || waiting) return;
    if (interactive) void controller.perform('terminal', {answers});
    else void controller.answer({answers}); };
  let fill: HTMLButtonElement;
  const updateFill = () => {
    fill.disabled = waiting || controller.busy || question.completed || !Object.values(answers).includes('');
  };
  // Initialize editor from mountBlankEditor(…).
  const editor = mountBlankEditor(host, question, value => { answers = value; controller.draft(value); updateFill(); }, run, waiting || controller.busy || question.completed);
  // Update answers.
  answers = editor.model.answers();
  // Initialize button from host.createEl(…).
  const button = host.createEl('button', {text: question.result && !question.completed ? 'Try again' : 'Run answer'});
  // Update button.disabled.
  button.disabled = controller.busy || question.completed || waiting; button.addEventListener('click', run);
  fill = host.createEl('button', {text: 'Fill next blank'});
  fill.addEventListener('click', () => void controller.perform('fill', {answers}));
  updateFill();
  if (interactive) {
    const panel = host.createDiv({cls: 'mq-terminal'});
    panel.createEl('strong', {text: 'Python terminal'});
    panel.createEl('pre', {text: terminal?.text || (waiting ? '' : 'Run your answer to start.'), attr: {'aria-live': 'polite'}});
    if (terminal?.error) panel.createEl('pre', {text: terminal.error, cls: 'mq-error'});
    if (waiting && terminal) {
      const form = panel.createEl('form');
      const line = form.createEl('input', {type: 'text', attr: {'aria-label': 'Terminal input', autocomplete: 'off'}});
      const send = form.createEl('button', {text: 'Send', type: 'submit'});
      line.disabled = send.disabled = controller.busy;
      form.addEventListener('submit', event => {
        event.preventDefault();
        if (!controller.busy) void controller.perform('terminal', {line: line.value, sequence: terminal.sequence});
      });
      if (!controller.busy) line.focus();
    }
  }
  // Add a 'small' element to host.
  host.createEl('small', {text: 'Tab: next blank · Shift+Tab: previous · Ctrl+Enter: run · Enter: new line'});
  // Take this branch when question.result.
  if (question.result) {
    // Initialize result from question.result.
    const result = question.result;
    // Initialize labels from the configured fields.
    const labels: Record<string, string> = {correct: question.expected_output ? 'Correct output' : 'Correct', incorrect_blanks: 'Check the blanks against the original code', incorrect_output: 'Incorrect output', syntax_error: 'Syntax error',
      // Supply runtime error for the enclosing object.
      runtime_error: 'Runtime error', timeout: 'Time limit exceeded', output_limit: 'Output limit exceeded', sandbox_failure: 'Sandbox unavailable', skipped: 'Skipped'};
    // Add a 'p' element to host.
    host.createEl('p', {text: labels[result.status] ?? result.status, cls: result.correct ? 'mq-success' : 'mq-error', attr: {role: 'status'}});
    // Take this branch when result.stdout !== undefined.
    if (result.stdout !== undefined) { host.createEl('strong', {text: 'Received output'}); host.createEl('pre', {text: result.stdout || '(no output)'}); }
    // Take this branch when result.stderr.
    if (result.stderr) host.createEl('pre', {text: result.stderr, cls: 'mq-error'});

  }
  for (const example of question.examples ?? []) {
    host.createEl('strong', {text: 'Example call and result'});
    host.createEl('pre', {text: example.call + ' → ' + example.output.trimEnd()});
  }
  host.createEl('strong', {text: 'Expected output'});
  host.createEl('pre', {text: question.expected_output || (question.needs_input ? '' : (question.examples?.length ? 'This program runs silently.' : 'No printed output. Fill each blank with the original code.'))});
  return editor.dispose;
}

// Render multiple choice.
export function renderMultipleChoice(host: HTMLElement, controller: SessionController) {
  // Initialize q from controller.state?.question.
  const q = controller.state?.question;
  // Take this branch when !q || q.type !== 'multiple-choice'.
  if (!q || q.type !== 'multiple-choice') return;
  // Add a 'small' element to host.
  host.createEl('small', {text: masteryText(q.mastery, q.next_review)});
  // Add a 'p' element to host.
  host.createEl('p', {text: q.prompt, cls: 'mq-prompt'});
  // Initialize choices from host.createDiv({cls: 'mq-choices'}).
  const choices = host.createDiv({cls: 'mq-choices'});
  // Initialize incorrect from new Set(q.attempts.filter(a => !a.correct).map(a => a.selected_a….
  const incorrect = new Set(q.attempts.filter(a => !a.correct).map(a => a.selected_answer_id));
  // Call q.answers.forEach with the callback.
  q.answers.forEach((answer, index) => {
    const text = answer.text.replace(/^\s*\{definition\}\s*:\s*/i, '');
    const button = choices.createEl('button', {text: `${index + 1}. ${text}`});
    // Update button.disabled.
    button.disabled = controller.busy || q.completed || incorrect.has(answer.id);
    // Take this branch when incorrect.has(answer.id).
    if (incorrect.has(answer.id)) button.classList.add('mq-wrong');
    // Take this branch when q.result?.correct_answer_id === answer.id.
    if (q.result?.correct_answer_id === answer.id) button.classList.add('mq-correct');
    // Handle 'click' events on button.
    button.addEventListener('click', () => void controller.answer({answer_id: answer.id}));
  });
  // Take this branch when q.result.
  if (q.result) {
    // Add a 'p' element to host.
    host.createEl('p', {text: q.result.correct ? 'Correct' : q.completed ? 'Incorrect after two attempts' : 'Incorrect. Try one more answer.', attr: {role: 'status'}});
    // Take this branch when q.result.explanation.
    if (q.result.explanation) host.createEl('p', {text: q.result.explanation});
  }
}
