/**
 * The panel's side of the messaging layer: one call per backend round trip,
 * with every failure mode already flattened into a result the UI can render.
 */

import {
  GENERATE_COVER_LETTER,
  LIST_COVER_LETTER_LOCALES,
  LOG_APPLICATION,
  RESOLVE_MISSING_FIELDS,
  SAVE_COVER_LETTER_PDF,
  type CoverLetterLocalesResult,
  type CoverLetterResult,
  type GenerateCoverLetterMessage,
  type ListCoverLetterLocalesMessage,
  type LogApplicationMessage,
  type LogApplicationResult,
  type MissingFieldsResult,
  type ResolveMissingFieldsMessage,
  type SaveCoverLetterPdfMessage,
  type SaveCoverLetterPdfResult,
} from '../models/messages';
import type { Vacancy } from '../models/Vacancy';

export async function requestCoverLetterFromBackground(
  vacancy: Vacancy,
  locale: string,
): Promise<CoverLetterResult> {
  const message: GenerateCoverLetterMessage = { type: GENERATE_COVER_LETTER, vacancy, locale };
  const result = await send(message);

  if (result.failure !== null) {
    return { ok: false, error: result.failure };
  }

  return isCoverLetterResult(result.reply)
    ? result.reply
    : { ok: false, error: UNEXPECTED_REPLY };
}

/** The languages the backend currently holds a cover-letter prompt for. */
export async function requestCoverLetterLocalesFromBackground(): Promise<CoverLetterLocalesResult> {
  const message: ListCoverLetterLocalesMessage = { type: LIST_COVER_LETTER_LOCALES };
  const result = await send(message);

  if (result.failure !== null) {
    return { ok: false, error: result.failure };
  }

  return isCoverLetterLocalesResult(result.reply)
    ? result.reply
    : { ok: false, error: UNEXPECTED_REPLY };
}

export async function requestMissingFieldsFromBackground(
  request: Omit<ResolveMissingFieldsMessage, 'type'>,
): Promise<MissingFieldsResult> {
  const message: ResolveMissingFieldsMessage = { type: RESOLVE_MISSING_FIELDS, ...request };
  const result = await send(message);

  if (result.failure !== null) {
    return { ok: false, error: result.failure };
  }

  return isMissingFieldsResult(result.reply)
    ? result.reply
    : { ok: false, error: UNEXPECTED_REPLY };
}

export async function requestApplicationLogFromBackground(
  request: Omit<LogApplicationMessage, 'type'>,
): Promise<LogApplicationResult> {
  const message: LogApplicationMessage = { type: LOG_APPLICATION, ...request };
  const result = await send(message);

  if (result.failure !== null) {
    return { ok: false, error: result.failure };
  }

  return isLogApplicationResult(result.reply)
    ? result.reply
    : { ok: false, error: UNEXPECTED_REPLY };
}

/** Hand the rendered PDF to the backend, which saves it into its letters folder. */
export async function saveCoverLetterPdfInBackground(
  request: Omit<SaveCoverLetterPdfMessage, 'type'>,
): Promise<SaveCoverLetterPdfResult> {
  const message: SaveCoverLetterPdfMessage = { type: SAVE_COVER_LETTER_PDF, ...request };
  const result = await send(message);

  if (result.failure !== null) {
    return { ok: false, error: result.failure };
  }

  return isSaveCoverLetterPdfResult(result.reply)
    ? result.reply
    : { ok: false, error: UNEXPECTED_REPLY };
}

const WORKER_SILENT =
  'The extension background worker did not respond. Reload the page and try again.';
const UNEXPECTED_REPLY = 'The extension background worker sent an unexpected reply.';

async function send(
  message: ExtensionRequest,
): Promise<{ reply: unknown; failure: string | null }> {
  try {
    return { reply: await chrome.runtime.sendMessage(message), failure: null };
  } catch {
    // The worker died mid-request, or the extension was reloaded while this
    // page kept an orphaned content script.
    return { reply: null, failure: WORKER_SILENT };
  }
}

type ExtensionRequest =
  | GenerateCoverLetterMessage
  | ListCoverLetterLocalesMessage
  | ResolveMissingFieldsMessage
  | LogApplicationMessage
  | SaveCoverLetterPdfMessage;

function isOkFlagged(value: unknown): value is { ok: boolean } {
  return typeof value === 'object' && value !== null && 'ok' in value;
}

function isCoverLetterResult(value: unknown): value is CoverLetterResult {
  if (!isOkFlagged(value)) {
    return false;
  }

  return value.ok
    ? typeof (value as { coverLetter?: unknown }).coverLetter === 'string'
    : typeof (value as { error?: unknown }).error === 'string';
}

function isCoverLetterLocalesResult(value: unknown): value is CoverLetterLocalesResult {
  if (!isOkFlagged(value)) {
    return false;
  }

  if (!value.ok) {
    return typeof (value as { error?: unknown }).error === 'string';
  }

  const locales = (value as { locales?: unknown }).locales;
  return Array.isArray(locales) && locales.every((locale) => typeof locale === 'string');
}

function isLogApplicationResult(value: unknown): value is LogApplicationResult {
  if (!isOkFlagged(value)) {
    return false;
  }

  if (!value.ok) {
    return typeof (value as { error?: unknown }).error === 'string';
  }

  const outcome = value as { logged?: unknown; duplicate?: unknown };
  return typeof outcome.logged === 'boolean' && typeof outcome.duplicate === 'boolean';
}

function isSaveCoverLetterPdfResult(value: unknown): value is SaveCoverLetterPdfResult {
  if (!isOkFlagged(value)) {
    return false;
  }

  if (!value.ok) {
    return typeof (value as { error?: unknown }).error === 'string';
  }

  const saved = value as { path?: unknown; fileName?: unknown };
  return typeof saved.path === 'string' && typeof saved.fileName === 'string';
}

function isMissingFieldsResult(value: unknown): value is MissingFieldsResult {
  if (!isOkFlagged(value)) {
    return false;
  }

  if (!value.ok) {
    return typeof (value as { error?: unknown }).error === 'string';
  }

  const fields = (value as { fields?: unknown }).fields;
  return typeof fields === 'object' && fields !== null;
}
