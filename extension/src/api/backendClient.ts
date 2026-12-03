/**
 * HTTP client for the FastAPI backend.
 *
 * Runs in the service worker only. Content scripts in MV3 fetch with the host
 * page's origin, so the same call from the panel would be subject to whatever
 * CSP and CORS the vacancy site happens to impose; the worker fetches under
 * the extension's own `host_permissions` instead.
 */

import {
  BACKEND_BASE_URL,
  BACKEND_TIMEOUT_MS,
  COVER_LETTER_ENDPOINT,
  COVER_LETTER_LOCALES_ENDPOINT,
  COVER_LETTER_PDF_ENDPOINT,
  LOG_APPLICATION_ENDPOINT,
  PARSER_ENDPOINT,
} from '../config/constants';
import { VACANCY_TEXT_FIELDS, type Vacancy, type VacancyTextField } from '../models/Vacancy';
import type {
  LogApplicationMessage,
  ResolveMissingFieldsMessage,
  SaveCoverLetterPdfMessage,
} from '../models/messages';

/** A failure the panel can show verbatim: every message here is user-facing. */
export class BackendError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'BackendError';
  }
}

/**
 * GET `/cover-letter/locales`: the languages a letter can be asked for.
 *
 * The backend discovers these from the prompt files in `config/`, so this is
 * the only place the extension learns that a language exists. Nothing here
 * knows what `en` or `ru` mean -- each one is passed straight back to
 * {@link requestCoverLetter}.
 *
 * @throws {BackendError} if the backend is unreachable, answers with an error
 * status, or returns anything but a non-empty list of names.
 */
export async function requestCoverLetterLocales(): Promise<string[]> {
  const response = await getJson(COVER_LETTER_LOCALES_ENDPOINT);

  if (!response.ok) {
    throw new BackendError(await describeFailure(response));
  }

  const body: unknown = await readJson(response);
  const locales = (body as { locales?: unknown })?.locales;

  if (!Array.isArray(locales) || !locales.every(isNonEmptyString)) {
    throw new BackendError('The backend returned an unusable list of cover-letter languages.');
  }

  if (locales.length === 0) {
    throw new BackendError(
      'The backend has no cover-letter prompts configured, so there is no language to write in.',
    );
  }

  return locales.map((locale) => locale.trim());
}

/**
 * POST the vacancy to `/cover-letter` and return the generated text.
 *
 * `locale` picks which prompt the backend writes from, and so which language
 * the letter comes back in. It travels as a query parameter, leaving the body
 * as exactly the vacancy: the backend serialises that body into the prompt, and
 * a locale sitting inside it would reach the model as a vacancy field.
 *
 * @throws {BackendError} if the backend is unreachable, answers with an error
 * status (an unknown locale among them), or returns a body without usable
 * cover-letter text.
 */
export async function requestCoverLetter(vacancy: Vacancy, locale: string): Promise<string> {
  const url = `${COVER_LETTER_ENDPOINT}?locale=${encodeURIComponent(locale)}`;
  const response = await postJson(url, vacancy);

  if (!response.ok) {
    throw new BackendError(await describeFailure(response));
  }

  const body: unknown = await readJson(response);
  const coverLetter = (body as { coverLetter?: unknown })?.coverLetter;

  if (typeof coverLetter !== 'string' || coverLetter.trim() === '') {
    throw new BackendError('The backend returned an empty cover letter. Try again.');
  }

  return coverLetter;
}

/**
 * POST the page and the unresolved field names to `/parser`.
 *
 * Returns only fields the backend actually answered about, already narrowed to
 * the ones that were asked for. A field the model could not support from the
 * page comes back null and is dropped here, so the caller never has to tell
 * "unknown" from "not requested".
 *
 * @throws {BackendError} if the backend is unreachable or answers with an error.
 */
export async function requestMissingFields(
  request: Omit<ResolveMissingFieldsMessage, 'type'>,
): Promise<Partial<Vacancy>> {
  const response = await postJson(PARSER_ENDPOINT, {
    url: request.url,
    pageText: request.pageText,
    parsedVacancy: request.parsedVacancy,
    missingFields: request.missingFields,
  });

  if (!response.ok) {
    throw new BackendError(await describeFailure(response));
  }

  const body: unknown = await readJson(response);
  if (typeof body !== 'object' || body === null) {
    throw new BackendError('The backend returned a parser result that was not an object.');
  }

  const answered = body as Record<string, unknown>;
  const resolved: Partial<Vacancy> = {};

  // Driven by what was asked, not by what came back: an unexpected key in the
  // response cannot reach the vacancy, and `url` is not in the loop at all.
  for (const field of request.missingFields) {
    if (!isTextField(field)) {
      continue;
    }

    const value = answered[field];
    if (typeof value === 'string' && value.trim() !== '') {
      resolved[field] = value.trim();
    }
  }

  return resolved;
}

/** What the ledger did with an application. */
export interface ApplicationLogOutcome {
  logged: boolean;
  duplicate: boolean;
  /** Where it sits in the worksheet: the row just written, or the one that already held it. */
  row: number | null;
}

/**
 * POST the application to `/log-application`.
 *
 * A duplicate is a normal answer, not a failure: it comes back with
 * `duplicate: true` and nothing written. Only an unreachable or unhappy
 * backend throws.
 *
 * @throws {BackendError} if the backend is unreachable, answers with an error
 * status, or returns a body that does not say what it did.
 */
export async function requestApplicationLog(
  request: Omit<LogApplicationMessage, 'type'>,
): Promise<ApplicationLogOutcome> {
  const response = await postJson(LOG_APPLICATION_ENDPOINT, {
    // The vacancy as the panel has it, hand-edits included.
    ...request.vacancy,
    coverLetter: request.coverLetter,
    appliedAt: request.appliedAt,
  });

  if (!response.ok) {
    throw new BackendError(await describeFailure(response));
  }

  const body: unknown = await readJson(response);
  const answer = body as { logged?: unknown; duplicate?: unknown; row?: unknown };

  // Both flags have to be there. Guessing at a missing one would mean telling
  // the user an application was logged on the strength of a silent response.
  if (typeof answer?.logged !== 'boolean' || typeof answer?.duplicate !== 'boolean') {
    throw new BackendError('The backend did not say whether the application was logged.');
  }

  return {
    logged: answer.logged,
    duplicate: answer.duplicate,
    row: typeof answer.row === 'number' ? answer.row : null,
  };
}

/**
 * POST the rendered PDF to `/cover-letter/pdf`, which saves it into the
 * backend's letters folder and answers with the path it chose.
 *
 * @throws {BackendError} if the backend is unreachable, answers with an error
 * status, or does not say where the file went.
 */
export async function requestCoverLetterPdfSave(
  request: Omit<SaveCoverLetterPdfMessage, 'type'>,
): Promise<{ path: string; fileName: string }> {
  const response = await postJson(COVER_LETTER_PDF_ENDPOINT, {
    role: request.role,
    pdfBase64: request.pdfBase64,
  });

  if (!response.ok) {
    throw new BackendError(await describeFailure(response));
  }

  const body: unknown = await readJson(response);
  const answer = body as { path?: unknown; fileName?: unknown };

  if (!isNonEmptyString(answer?.path) || !isNonEmptyString(answer?.fileName)) {
    throw new BackendError('The backend did not say where the cover-letter PDF was saved.');
  }

  return { path: answer.path, fileName: answer.fileName };
}

function isTextField(field: string): field is VacancyTextField {
  return (VACANCY_TEXT_FIELDS as readonly string[]).includes(field);
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === 'string' && value.trim() !== '';
}

function postJson(url: string, payload: unknown): Promise<Response> {
  return send(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

function getJson(url: string): Promise<Response> {
  return send(url, { method: 'GET', headers: { Accept: 'application/json' } });
}

async function send(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, { ...init, signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS) });
  } catch (error) {
    // fetch rejects only for transport-level problems -- a wrong status is a
    // resolved response. So this is always "the backend is not there".
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new BackendError(
        `The backend did not answer within ${Math.round(BACKEND_TIMEOUT_MS / 1000)}s.`,
      );
    }

    throw new BackendError(
      `Could not reach the backend at ${BACKEND_BASE_URL}. Start it and try again.`,
    );
  }
}

/**
 * FastAPI reports both its own errors and ours as `{"detail": "..."}`, and the
 * backend writes those details for a human -- a missing config file names the
 * path to fix. Pass them through rather than replacing them with a status code.
 */
async function describeFailure(response: Response): Promise<string> {
  const body: unknown = await readJson(response).catch(() => null);
  const detail = (body as { detail?: unknown })?.detail;

  if (typeof detail === 'string' && detail.trim() !== '') {
    return detail;
  }

  return `The backend answered ${response.status} ${response.statusText}.`;
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    throw new BackendError('The backend returned a response that was not JSON.');
  }
}
