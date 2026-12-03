/**
 * Contract for messages exchanged between the service worker and the content
 * script. Kept in one place so both sides stay in sync.
 */

import type { Vacancy } from './Vacancy';

/** Sent when the toolbar icon is clicked: show or hide the on-page panel. */
export const TOGGLE_PANEL = 'jaa/toggle-panel';

export interface TogglePanelMessage {
  type: typeof TOGGLE_PANEL;
}

/** Panel -> service worker: generate a cover letter for this vacancy. */
export const GENERATE_COVER_LETTER = 'jaa/generate-cover-letter';

export interface GenerateCoverLetterMessage {
  type: typeof GENERATE_COVER_LETTER;
  vacancy: Vacancy;
  /**
   * Which language to write in: one of the names
   * {@link ListCoverLetterLocalesMessage} came back with, passed through
   * untouched. Nothing on this side knows what any of them mean -- the backend
   * has one prompt file per locale, and that file is the language.
   */
  locale: string;
}

/**
 * Panel -> service worker: which languages can a letter be asked for?
 *
 * Asked rather than assumed, and asked of the backend rather than of a list
 * here, so that dropping a new prompt file into `config/` is the whole of
 * adding a language.
 */
export const LIST_COVER_LETTER_LOCALES = 'jaa/list-cover-letter-locales';

export interface ListCoverLetterLocalesMessage {
  type: typeof LIST_COVER_LETTER_LOCALES;
}

/**
 * Panel -> service worker: resolve the fields the deterministic parsers left
 * empty. The page goes with the question -- the model cannot open the URL, so
 * the cleaned page text is the only evidence it gets.
 */
export const RESOLVE_MISSING_FIELDS = 'jaa/resolve-missing-fields';

export interface ResolveMissingFieldsMessage {
  type: typeof RESOLVE_MISSING_FIELDS;
  url: string;
  pageText: string;
  parsedVacancy: Vacancy;
  missingFields: string[];
}

/**
 * Panel -> service worker: write this application into the ledger.
 *
 * Everything the row is built from travels here, already as the panel has it:
 * the vacancy including any hand-edits, the cover letter as last saved, and the
 * moment the button was pressed rather than the moment the backend got round
 * to it.
 */
export const LOG_APPLICATION = 'jaa/log-application';

export interface LogApplicationMessage {
  type: typeof LOG_APPLICATION;
  vacancy: Vacancy;
  /** `null` when no letter was generated; the application is still loggable. */
  coverLetter: string | null;
  /** ISO 8601, from the panel's clock. */
  appliedAt: string;
}

/**
 * Panel -> service worker: save this rendered PDF into the backend's letters
 * folder. The backend names it `Korneva_<role>.pdf`, adding `_1`, `_2`, ... when
 * that name is taken.
 */
export const SAVE_COVER_LETTER_PDF = 'jaa/save-cover-letter-pdf';

export interface SaveCoverLetterPdfMessage {
  type: typeof SAVE_COVER_LETTER_PDF;
  /** The vacancy's role, which names the file; `null` when it was not parsed. */
  role: string | null;
  /** The PDF bytes, base64-encoded so they survive the message channel. */
  pdfBase64: string;
}

export type ExtensionMessage =
  | TogglePanelMessage
  | GenerateCoverLetterMessage
  | ListCoverLetterLocalesMessage
  | ResolveMissingFieldsMessage
  | LogApplicationMessage
  | SaveCoverLetterPdfMessage;

/** Reply to {@link SaveCoverLetterPdfMessage}: where the file was written. */
export type SaveCoverLetterPdfResult =
  | { ok: true; path: string; fileName: string }
  | { ok: false; error: string };

/**
 * Reply to {@link GenerateCoverLetterMessage}.
 *
 * A result rather than a thrown error: an `Error` does not survive
 * `chrome.runtime.sendMessage`, which structured-clones its payload and would
 * hand the panel an empty object.
 */
export type CoverLetterResult =
  | { ok: true; coverLetter: string }
  | { ok: false; error: string };

/**
 * Reply to {@link ListCoverLetterLocalesMessage}: the locale names as the
 * backend spells them, in the order it listed them. The panel renders one
 * button per entry and sends the entry back as it came.
 */
export type CoverLetterLocalesResult =
  | { ok: true; locales: string[] }
  | { ok: false; error: string };

/**
 * Reply to {@link ResolveMissingFieldsMessage}: only the requested fields, and
 * only the ones the model could support from the page. `url` never appears.
 */
export type MissingFieldsResult =
  | { ok: true; fields: Partial<Vacancy> }
  | { ok: false; error: string };

/**
 * Reply to {@link LogApplicationMessage}.
 *
 * `ok` is whether the backend answered at all; `logged` and `duplicate` are
 * what it answered. A duplicate is `ok: true, logged: false` -- the ledger was
 * reached and it declined to write a second row, which is not a failure.
 */
export type LogApplicationResult =
  | { ok: true; logged: boolean; duplicate: boolean; row: number | null }
  | { ok: false; error: string };
