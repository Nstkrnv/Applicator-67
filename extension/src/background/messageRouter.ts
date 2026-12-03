/**
 * Routes runtime messages that reach the service worker.
 *
 * The panel cannot call the backend itself (see `api/backendClient.ts`), so
 * every backend round trip arrives here as a message and leaves as a result.
 */

import {
  requestApplicationLog,
  requestCoverLetter,
  requestCoverLetterLocales,
  requestCoverLetterPdfSave,
  requestMissingFields,
} from '../api/backendClient';
import { LOG_PREFIX } from '../config/constants';
import type { Vacancy } from '../models/Vacancy';
import {
  GENERATE_COVER_LETTER,
  LIST_COVER_LETTER_LOCALES,
  LOG_APPLICATION,
  RESOLVE_MISSING_FIELDS,
  SAVE_COVER_LETTER_PDF,
  type CoverLetterLocalesResult,
  type CoverLetterResult,
  type ExtensionMessage,
  type LogApplicationMessage,
  type LogApplicationResult,
  type MissingFieldsResult,
  type ResolveMissingFieldsMessage,
  type SaveCoverLetterPdfMessage,
  type SaveCoverLetterPdfResult,
} from '../models/messages';

export function registerMessageRouter(): void {
  chrome.runtime.onMessage.addListener((message: ExtensionMessage, _sender, sendResponse) => {
    switch (message?.type) {
      case GENERATE_COVER_LETTER:
        void generateCoverLetter(message.vacancy, message.locale).then(sendResponse);
        // The reply is async, so the channel has to be held open synchronously.
        return true;

      case LIST_COVER_LETTER_LOCALES:
        void listCoverLetterLocales().then(sendResponse);
        return true;

      case RESOLVE_MISSING_FIELDS:
        void resolveMissingFields(message).then(sendResponse);
        return true;

      case LOG_APPLICATION:
        void logApplication(message).then(sendResponse);
        return true;

      case SAVE_COVER_LETTER_PDF:
        void saveCoverLetterPdf(message).then(sendResponse);
        return true;

      default:
        // Not ours. Returning a falsy value releases the channel for any other
        // listener -- claiming it would strand the sender.
        return false;
    }
  });
}

async function generateCoverLetter(vacancy: Vacancy, locale: string): Promise<CoverLetterResult> {
  try {
    return { ok: true, coverLetter: await requestCoverLetter(vacancy, locale) };
  } catch (error) {
    console.warn(`${LOG_PREFIX} cover letter request failed:`, error);
    return { ok: false, error: describeError(error) };
  }
}

async function listCoverLetterLocales(): Promise<CoverLetterLocalesResult> {
  try {
    return { ok: true, locales: await requestCoverLetterLocales() };
  } catch (error) {
    console.warn(`${LOG_PREFIX} cover letter locales request failed:`, error);
    return { ok: false, error: describeError(error) };
  }
}

async function resolveMissingFields(
  message: ResolveMissingFieldsMessage,
): Promise<MissingFieldsResult> {
  try {
    return { ok: true, fields: await requestMissingFields(message) };
  } catch (error) {
    console.warn(`${LOG_PREFIX} parser fallback failed:`, error);
    return { ok: false, error: describeError(error) };
  }
}

async function logApplication(message: LogApplicationMessage): Promise<LogApplicationResult> {
  try {
    // A duplicate arrives here as a normal outcome, so it travels back as
    // `ok: true` and is the panel's to phrase.
    return { ok: true, ...(await requestApplicationLog(message)) };
  } catch (error) {
    console.warn(`${LOG_PREFIX} log application failed:`, error);
    return { ok: false, error: describeError(error) };
  }
}

async function saveCoverLetterPdf(
  message: SaveCoverLetterPdfMessage,
): Promise<SaveCoverLetterPdfResult> {
  try {
    return { ok: true, ...(await requestCoverLetterPdfSave(message)) };
  } catch (error) {
    console.warn(`${LOG_PREFIX} saving the cover-letter PDF failed:`, error);
    return { ok: false, error: describeError(error) };
  }
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
