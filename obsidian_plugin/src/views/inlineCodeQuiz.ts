/** Reading-view and Live Preview placement of shared coding practice controls. */
import { modelFor, renderRegeneration } from '../settings/modelPicker';
// Import dependencies from obsidian.
import { MarkdownRenderChild, TFile, editorInfoField, editorLivePreviewField } from 'obsidian';
// Import dependencies from @codemirror/state.
import { StateEffect, StateField, type EditorState, type Extension } from '@codemirror/state';
// Import dependencies from @codemirror/view.
import { Decoration, type DecorationSet, EditorView, WidgetType } from '@codemirror/view';
// Import types from ../main.
import type QuizPlugin from '../main';
// Import dependencies from ../backend/api.
import { errorMessage } from '../backend/api';
// Import dependencies from ./blocks.
import { codeHash, findBlocks, normalizeCode } from './blocks';
// Import types from ../types.
import type { CodeBlock, Difficulty, ModelsResponse } from '../types';
// Import types from ../quiz/session.
import type { SessionController } from '../quiz/session';
// Import dependencies from ./questionRenderers.
import { renderCoding, renderSessionError } from './questionRenderers';
// Import dependencies from ../quiz/filters.

// Initialize refreshWidgets from StateEffect.define<null>().
export const refreshWidgets = StateEffect.define<null>();
// Initialize disposers from new WeakMap<HTMLElement, () => void>().
const disposers = new WeakMap<HTMLElement, () => void>();

// Mount practice.
export function mountPractice(plugin: QuizPlugin, host: HTMLElement, source: string, block: CodeBlock): () => void {
  // Call host.addClass with 'mq-inline'.
  host.addClass('mq-inline');
  // Initialize disposed from false.
  let disposed = false;
  // Reserve controller for the result.
  let controller: SessionController | undefined;
  // Reserve unsubscribe for the result.
  let unsubscribe: (() => void) | undefined;
  // Reserve editorDispose for the result.
  let editorDispose: (() => void) | undefined;
  // Initialize difficulty from plugin.settings.difficulty.
  let difficulty = plugin.settings.difficulty;
  // Initialize localError from ''.
  let localError = '';
  // Initialize details from host.createEl('details').
  const details = host.createEl('details');
  // Add a 'summary' element to details.
  details.createEl('summary', {text: 'Practice this code'});
  // Initialize body from details.createDiv({cls: 'mq-practice'}).
  const body = details.createDiv({cls: 'mq-practice'});
  // Initialize ready from codeHash(block.code).then(…).
  const ready = codeHash(block.code).then(hash => {
    // Update controller.
    controller = plugin.session(`inline-source:${source}:${block.occurrence}:${hash}`);
    // Take this branch when !disposed.
    if (!disposed) { unsubscribe = controller.subscribe(render); render(); }
    // Return {controller, hash}.
    return {controller, hash};
  });
  // Define the start callback.
  const start = async (regenerate = false) => {
    // Initialize {controller, hash} from await ready.
    const {controller, hash} = await ready;
    // Wait for controller.start with the configured fields.
    localError = '';
    if (plugin.settings.codingModelVariations && !plugin.settings.codingApiModel) {
      try {
        const model = modelFor(plugin.settings, 'coding');
        const {models} = await plugin.api.call<ModelsResponse>('/models');
        if (!model || !models.some(name => name === model || name === `${model}:latest`)) {
          localError = model ? `Coding model ${model} is not installed. Download it in plugin settings before starting practice.`
            : 'No coding model is selected. Choose or download one in plugin settings before starting practice.';
        }
      } catch (error) {
        localError = `Could not check installed coding models: ${errorMessage(error)}`;
      }
      if (localError) { render(); return; }
    }
    await controller.start({quiz_type: 'coding', source_file: source, code_hash: hash, regenerate_code: regenerate,
      // Supply occurrence for the enclosing object.
      occurrence: block.occurrence, tags: [], exclude_tags: [], date_from: '', date_to: '', due_only: false,
      // Supply direction for the enclosing object.
      direction: 'random', length: 1, difficulty});
  };
  // Handle 'toggle' events on details.
  details.addEventListener('toggle', () => {
    // Take this branch when details.open.
    if (details.open) void ready.then(({controller}) => controller.restore());
  });
  // Refresh the view from the current state.
  function render() {
    // Take this branch when disposed.
    if (disposed) return;
    // Call editorDispose.
    editorDispose?.(); body.empty();
    // Take this branch when controller?.state?.notice.
    if (controller?.state?.notice) body.createEl('p', {text: controller.state.notice, attr: {role: 'status'}});
    // Define the button callback.
    const button = (text: string, action: () => void) => {
      // Initialize element from body.createEl('button', {text}).
      const element = body.createEl('button', {text}); element.disabled = !!controller?.busy;
      // Handle 'click' events on element.
      element.addEventListener('click', action); return element;
    };
    // Take this branch when controller?.busy.
    if (controller?.busy) body.createEl('p', {text: 'Working…', attr: {role: 'status'}});
    // Initialize error from controller ? renderSessionError(body, controller, localError) : ….
    const error = controller ? renderSessionError(body, controller, localError) : localError;
    // Take this branch when error.
    if (error) {
      // Take this branch when error.includes('not available').
      if (error.includes('not available')) button('Start backend', () => void plugin.startBackend()
        .then(() => { localError = ''; render(); }).catch(error => { localError = errorMessage(error); render(); }));
    }
    // Take this branch when controller?.state?.question?.type === 'coding'.
    if (controller?.state?.question?.type === 'coding') {
      // Update editorDispose.
      editorDispose = renderCoding(body, controller);
      // Take this branch when !error && !controller.state.question.completed.
      if (!error && !controller.state.question.completed) button('Skip question', () => void controller!.perform('skip'));
      // Call renderRegeneration with body.
      renderRegeneration(body, controller);
      // Call button with 'Start over'.
      button('Start over', () => controller!.reset());
      // Finish this operation early.
      return;
    }
    // Take this branch when controller?.state?.preparation_error.
    // Initialize label from body.createEl('label', {cls: 'mq-field'}).
    const label = body.createEl('label', {cls: 'mq-field'}); label.createSpan({text: 'Difficulty'});
    // Initialize select from label.createEl('select').
    const select = label.createEl('select');
    // Process each entry from ['easy', 'medium', 'hard'].
    for (const value of ['easy', 'medium', 'hard']) select.createEl('option', {value, text: value});
    // Update select.value.
    select.value = difficulty; select.disabled = !!controller?.busy;
    // Handle 'change' events on select.
    select.addEventListener('change', () => { difficulty = select.value as Difficulty; });
    // Call button with 'Start practice'.
    button('Start practice', () => void start());
    if (error) button('Regenerate code', () => void start(true));
  }
  // Call render.
  render();
  // Define the dispose callback.
  const dispose = () => { disposed = true; unsubscribe?.(); editorDispose?.(); host.remove(); plugin.inlineDisposers.delete(dispose); };
  // Call plugin.inlineDisposers.add with dispose.
  plugin.inlineDisposers.add(dispose);
  // Return dispose.
  return dispose;
}


// Define the reading practice implementation.
class ReadingPractice extends MarkdownRenderChild {
  // Track dispose.
  private dispose?: () => void;
  // Initialize this instance from the supplied arguments.
  constructor(container: HTMLElement, private plugin: QuizPlugin, private source: string, private block: CodeBlock) { super(container); }
  // Register the plugin commands, views and vault listeners.
  onload() { this.dispose = mountPractice(this.plugin, this.containerEl, this.source, this.block); }
  // Release plugin resources and subscriptions.
  onunload() { this.dispose?.(); }
}

// Register reading widgets.
export function registerReadingWidgets(plugin: QuizPlugin) {
  // Call plugin.registerMarkdownPostProcessor with the callback.
  plugin.registerMarkdownPostProcessor(async (element, context) => {
    // Take this branch when !plugin.settings.inline || !plugin.settings.reading || !plugin.active.
    if (!plugin.settings.inline || !plugin.settings.reading || !plugin.active) return;
    // Initialize codes from the listed values.
    const codes = [...element.querySelectorAll<HTMLElement>('pre > code.language-python, pre > code.language-py')];
    // Take this branch when !codes.length.
    if (!codes.length) return;
    // Initialize file from plugin.app.vault.getAbstractFileByPath(context.sourcePath).
    const file = plugin.app.vault.getAbstractFileByPath(context.sourcePath);
    // Take this branch when !(file instanceof TFile).
    if (!(file instanceof TFile)) return;
    // Initialize blocks from await plugin.blocksFor(file).
    const blocks = await plugin.blocksFor(file);
    // Take this branch when !plugin.active || !plugin.settings.inline || !plugin.settings.reading.
    if (!plugin.active || !plugin.settings.inline || !plugin.settings.reading) return;
    // Process each entry from codes.
    for (const code of codes) {
      // Initialize pre from code.parentElement.
      const pre = code.parentElement;
      // Take this branch when !pre || pre.closest('.mq-inline, .markdown-source-view') || pre.….
      if (!pre || pre.closest('.mq-inline, .markdown-source-view') || pre.nextElementSibling?.classList.contains('mq-inline')) continue;
      // Initialize section from context.getSectionInfo(pre).
      const section = context.getSectionInfo(pre);
      // Initialize matching from blocks.filter(…).
      const matching = blocks.filter(block => normalizeCode(code.textContent ?? '') === block.code
        && (!section || (block.startLine >= section.lineStart && block.endLine <= section.lineEnd)));
      // Never guess which duplicate block to use when the renderer provides no location.
      const already = new Set<number>();
      // Process each entry from element.querySelectorAll<HTMLElement>('.mq-inline').
      for (const sibling of element.querySelectorAll<HTMLElement>('.mq-inline')) {
        // Initialize line from sibling.dataset.sourceLine.
        const line = sibling.dataset.sourceLine; if (line !== undefined) already.add(Number(line));
      }
      // Initialize block from matching.find(item => !already.has(item.startLine)).
      const block = matching.find(item => !already.has(item.startLine));
      // Take this branch when !block || (!section && matching.length > 1).
      if (!block || (!section && matching.length > 1)) continue;
      // Initialize host from pre.ownerDocument.createElement('div').
      const host = pre.ownerDocument.createElement('div');
      // Update host.dataset.sourceLine.
      host.dataset.sourceLine = String(block.startLine);
      // Call pre.after with host.
      pre.after(host);
      // Call context.addChild with new ReadingPractice(host, plugin, context.sourcePath, block).
      context.addChild(new ReadingPractice(host, plugin, context.sourcePath, block));
    }
  });
}

// Define the practice widget implementation.
class PracticeWidget extends WidgetType {
  // Initialize this instance from the supplied arguments.
  constructor(private plugin: QuizPlugin, private source: string, private block: CodeBlock, private revision: number) { super(); }
  // Eq.
  eq(other: PracticeWidget) {
    // Return other.source === this.source && other.block.code === this.block.….
    return other.source === this.source && other.block.code === this.block.code
      && other.block.occurrence === this.block.occurrence && other.revision === this.revision;
  }
  // To dom.
  toDOM(view: EditorView) {
    // Initialize host from view.dom.ownerDocument.createElement('div').
    const host = view.dom.ownerDocument.createElement('div');
    // Initialize dispose from mountPractice(this.plugin, host, this.source, this.block).
    const dispose = mountPractice(this.plugin, host, this.source, this.block);
    // Initialize observer from new ResizeObserver(() => view.requestMeasure()).
    const observer = new ResizeObserver(() => view.requestMeasure());
    // Call observer.observe with host.
    observer.observe(host);
    // Call disposers.set with host.
    disposers.set(host, () => { observer.disconnect(); dispose(); });
    // Return host.
    return host;
  }
  // Destroy.
  destroy(dom: HTMLElement) { disposers.get(dom)?.(); disposers.delete(dom); }
  // Ignore event.
  ignoreEvent() { return true; }
}

// Live preview extension.
export function livePreviewExtension(plugin: QuizPlugin): Extension {
  // Define the build callback.
  const build = (state: EditorState): DecorationSet => {
    // Take this branch when !plugin.active || !plugin.settings.inline || !plugin.settings.li….
    if (!plugin.active || !plugin.settings.inline || !plugin.settings.livePreview || !state.field(editorLivePreviewField, false)) return Decoration.none;
    // Initialize source from state.field(editorInfoField, false)?.file?.path.
    const source = state.field(editorInfoField, false)?.file?.path;
    // Take this branch when !source.
    if (!source) return Decoration.none;
    // Initialize blocks from findBlocks(state.doc.toString()).
    const blocks = findBlocks(state.doc.toString());
    // Return Decoration.set(…).
    return Decoration.set(blocks.map(block => Decoration.widget({widget: new PracticeWidget(plugin, source, block, plugin.widgetRevision),
      // Supply side for the enclosing object.
      side: 1, block: true}).range(block.to)), true);
  };
  // Return StateField.define(…).
  return StateField.define<DecorationSet>({
    // Supply create for the enclosing object.
    create: build,
    // Update.
    update(value, transaction) {
      // Initialize before from transaction.startState.field(editorInfoField, false)?.file?.path.
      const before = transaction.startState.field(editorInfoField, false)?.file?.path;
      // Initialize after from transaction.state.field(editorInfoField, false)?.file?.path.
      const after = transaction.state.field(editorInfoField, false)?.file?.path;
      // Take this branch when transaction.docChanged || before !== after || transaction.effect….
      if (transaction.docChanged || before !== after || transaction.effects.some(effect => effect.is(refreshWidgets))
          || transaction.startState.field(editorLivePreviewField, false) !== transaction.state.field(editorLivePreviewField, false)) return build(transaction.state);
      // Return value.
      return value;
    },
    // Supply provide for the enclosing object.
    provide: field => EditorView.decorations.from(field)
  });
}
