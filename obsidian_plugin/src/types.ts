/** Shared plugin settings and HTTP request/response shapes. */
export type Direction = 'random' | 'forward' | 'reverse' | 'source';
// Define the difficulty type.
export interface CodingOptions {
  rank_blanks: boolean;
  identifiers: boolean;
  intensity: 'light' | 'balanced' | 'substantial';
  min_blanks: number;
  max_blanks: number;
  pool_size: number;
  retry_limit: number;
}
export type Difficulty = 'easy' | 'medium' | 'hard';
// Define the quiz length type.
export type QuizLength = number | 'all' | 'until';

// Define the settings type.
export interface Settings {
  // Track coding model variations.
  codingModelVariations: boolean;
  codingOptions: CodingOptions;
  // Track generation provider.
  generationProvider: 'ollama' | 'api';
  // Track api url.
  apiUrl: string;
  // Track api model.
  apiModel: string;
  apiModels: string[];
  codingApiModel?: string;
  // Track disabled libraries.
  disabledLibraries: string[];
  // Track quiz type.
  quizType: QuizType;
  // Track collapsed.
  collapsed: Record<string, boolean>;
  // Track session ids.
  sessionIds: Record<string, string>;
  // Track date from.
  dateFrom: string;
  // Track date to.
  dateTo: string;
  // Track current only.
  currentOnly: boolean;
  // Track connection mode.
  connectionMode: 'local' | 'server';
  // Track vault key.
  vaultKey: string;
  // Track backend url.
  backendUrl: string;
  // Track python path.
  autoConnect: boolean;
  connectionProfiles?: Partial<Record<'local' | 'server', Pick<Settings, 'backendUrl' | 'username' | 'vaultKey'>>>;
  autoStart: boolean;
  stopOnExit: boolean;
  username: string;
  // Track python imports.
  pythonImports: string;
  // Track ollama model.
  ollamaModel: string; // Legacy setting retained for migration.
  // Track quiz models.
  quizModels: Partial<Record<QuizType, string>>;
  // Track exclude tags.
  excludeTags: string[];
  // Track tag history.
  tagHistory: Record<string, {count: number; last: number}>;
  // Track length.
  length: QuizLength;
  // Track direction.
  direction: Direction;
  // Track difficulty.
  difficulty: Difficulty;
  // Track due only.
  dueOnly: boolean;
  // Track remember tags.
  rememberTags: boolean;
  // Track tags.
  tags: string[];
  // Track inline.
  inline: boolean;
  // Track reading.
  reading: boolean;
  // Track live preview.
  livePreview: boolean;
  // Track auto sync.
  autoSync: boolean;
  // Track debounce ms.
  debounceMs: number;
  // Track timeout seconds.
  timeoutSeconds: number;
  // Track initialized.
  initialized: boolean;
}
// Define the health type.
export interface Health {
  // Track status.
  status: string; version: string; api_version: number; ollama: boolean; sandbox: boolean;
  ollama_status?: 'ready' | 'offline' | 'model_missing';
  ollama_model?: string;
  // Track service.
  service?: string; capabilities?: string[];
}
// Define the vault connection type.
export interface VaultConnection { vault_id: string; vault_path: string }
// Define the models response type.
export interface ModelsResponse { models: string[] }
// Define the model download type.
export interface ModelDownload {
  // Track download id.
  download_id: string;
  // Track model.
  model: string;
  // Track status.
  status: 'downloading' | 'complete' | 'error';
  // Track message.
  message: string;
  // Track completed.
  completed: number;
  // Track total.
  total: number;
  // Track error.
  error?: string;
}
// Define the libraries response type.
export interface LibrariesResponse { packages: string }
// Define the reset response type.
export interface ResetResponse { ok: boolean; message: string }
// Define the regeneration status type.
export interface RegenerationStatus { pending: number; failed: number; ready: number; waiting?: number }
// Define the stats type.
export interface Stats { due: number; mastered: number; learning: number; new: number; correct: number; incorrect: number; total: number }
// Define the summary type.
export interface Summary { answered: number; correct: number; incorrect: number; percent: number; improved: number; missed: string[] }
// Define the code block type.
export interface CodeBlock { code: string; occurrence: number; from: number; to: number; startLine: number; endLine: number }

// Define the quiz type type.
export type QuizType = 'multiple-choice' | 'coding';
// Define the quiz action type.
export type QuizAction = 'start' | 'resume' | 'answer' | 'draft' | 'terminal' | 'fill' | 'abandon'
  | 'skip' | 'next' | 'input' | 'difficulty' | 'retry' | 'regenerate';
// Define the answer payload type.
export type AnswerPayload = {answer_id: string} | {answers: Record<string, string>};
// Define the question base type.
export interface QuestionBase {
  // Track question id.
  question_id: string; source_id: string; type: QuizType; source_file: string;
  // Track source line.
  source_line: number; tags: string[]; mastery: number; next_review?: string;
  // Track completed.
  completed: boolean; attempts: AttemptResult[]; result: AttemptResult | null;
  // Track draft.
  draft: Record<string, string>;
}
// Define the multiple choice question type.
export interface MultipleChoiceQuestion extends QuestionBase {
  // Track type.
  type: 'multiple-choice'; prompt: string; answers: {id: string; text: string}[];
  // Track direction.
  direction: Direction;
}
// Define the coding question type.
export interface CodingQuestion extends QuestionBase {
  // Track type.
  examples?: {call: string; output: string}[];
  variation_status?: 'new' | 'cached' | 'fallback'; description?: string;
  type: 'coding'; language: string; difficulty: Difficulty; blank_code: string;
  // Track stdin text.
  terminal?: {text: string; waiting: boolean; sequence: number; error?: string};
  stdin_text?: string; needs_input?: boolean; input_draft?: string;
  // Track blanks.
  blanks: {id: string; marker: string; multiline: boolean}[]; expected_output: string;
}
// Define the quiz question type.
export type QuizQuestion = MultipleChoiceQuestion | CodingQuestion;
// Define the attempt result type.
export interface AttemptResult {
  // Track question id.
  question_id: string; source_id: string; question_type: QuizType;
  // Track correct.
  correct: boolean; completed: boolean; attempts: number; response_time_ms: number;
  // Track timestamp.
  timestamp: string; status: string; first_attempt_correct: boolean;
  // Track mastery.
  mastery: number; next_review?: string; selected_answer_id?: string;
  // Track correct answer id.
  correct_answer_id?: string; explanation?: string; stdout?: string; stderr?: string;
  // Track expected output.
  expected_output?: string; run_count?: number;
}
// Define the quiz session type.
export interface QuizSession {
  // Track preparation error.
  preparation_error?: string;
  // Track notice.
  notice?: string; difficulty?: Difficulty;
  // Track session id.
  session_id: string; quiz_type: QuizType; question: QuizQuestion | null;
  // Track complete.
  complete: boolean; index: number; total: number | null;
  // Track progress.
  progress: Summary & {first_correct: number; retry_correct: number; failed_runs: number; skipped: number};
  // Track result.
  result: AttemptResult | null;
}
// Define the selection type.
export interface Selection {
  // Track quiz type.
  quiz_type: QuizType; tags: string[]; exclude_tags: string[]; date_from: string; date_to: string;
  // Track due only.
  due_only: boolean; source_file?: string; difficulty: Difficulty; direction: Direction;
  // Track python imports.
  python_imports?: string;
  // Track length.
  length: QuizLength; question_ids?: string[]; code_hash?: string; occurrence?: number; regenerate_code?: boolean;
}
// Define the catalog type.
export interface Catalog {
  // Track count.
  count: number;
  // Track tags.
  tags: string[];
  // Track stats.
  stats: Stats;
  // Track selection.
  selection?: Pick<Selection, 'tags' | 'exclude_tags'>;
}
