// Import dependencies from @codemirror/state.
import { StateField } from '@codemirror/state';
// Initialize editorInfoField from StateField.define(…).
export const editorInfoField = StateField.define({create: () => ({file: {path: 'note.md'}}), update: value => value});
// Initialize editorLivePreviewField from StateField.define({create: () => true, update: value => value}).
export const editorLivePreviewField = StateField.define({create: () => true, update: value => value});
// Define the tfile implementation.
export class TFile {}
// Define the tabstract file implementation.
export class TAbstractFile {}
// Define the tfolder implementation.
export class TFolder {}
// Define the file system adapter implementation.
export class FileSystemAdapter {}
// Define the markdown view implementation.
export class MarkdownView {}
// Define the plugin implementation.
export class Plugin {}
// Define the plugin setting tab implementation.
export class PluginSettingTab {}
// Define the setting implementation.
export class Setting {}
// Define the notice implementation.
export class Notice { constructor(public message: string) {} }
// Define the markdown render child implementation.
export class MarkdownRenderChild { constructor(public containerEl: HTMLElement) {} }
// Request url.
export function requestUrl(options: unknown): unknown {
  // Initialize handler from (globalThis as any).__quizRequest.
  const handler = (globalThis as any).__quizRequest;
  // Take this branch when handler.
  if (handler) return handler(options);
  // Report the failure to the caller.
  throw new Error('HTTP is mocked in UI tests');
}

// Load prism.
export async function loadPrism() { return {languages: {python: {}}, tokenize: (text: string) => [{type: 'keyword', content: text}]}; }
// Define the item view implementation.
export class ItemView {
  // Track content el.
  contentEl = document.createElement('div'); app: any;
  // Initialize this instance from the supplied arguments.
  constructor(public leaf: any) { this.app = leaf.app; }
  // Register dom event.
  registerDomEvent(el: HTMLElement, type: string, callback: EventListener) { el.addEventListener(type, callback); }
}
