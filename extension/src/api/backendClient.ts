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
  LOG_APPLICATION_ENDPOINT,
  PARSER_ENDPOINT,
} from '../config/constants';
import { VACANCY_TEXT_FIELDS, type Vacancy, type VacancyTextField } from '../models/Vacancy';
import type { LogApplicationMessage, ResolveMissingFieldsMessage } from '../models/messages';

/** A failure the panel can show verbatim: every message here is user-facing. */
export class BackendError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'BackendError';
  }
}

/**
 * POST the vacancy to `/cover-letter` and return the generated text.
 *
 * @throws {BackendError} if the backend is unreachable, answers with an error
 * status, or returns a body without usable cover-letter text.
 */
export async function requestCoverLetter(vacancy: Vacancy): Promise<string> {
  const response = await postJson(COVER_LETTER_ENDPOINT, vacancy);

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

function isTextField(field: string): field is VacancyTextField {
  return (VACANCY_TEXT_FIELDS as readonly string[]).includes(field);
}

async function postJson(url: string, payload: unknown): Promise<Response> {
  try {
    return await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(BACKEND_TIMEOUT_MS),
    });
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
