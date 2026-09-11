/**
 * Routes runtime messages that reach the service worker.
 *
 * The panel cannot call the backend itself (see `api/backendClient.ts`), so
 * every backend round trip arrives here as a message and leaves as a result.
 */

import { requestCoverLetter, requestMissingFields } from '../api/backendClient';
import { LOG_PREFIX } from '../config/constants';
import type { Vacancy } from '../models/Vacancy';
import {
  GENERATE_COVER_LETTER,
  RESOLVE_MISSING_FIELDS,
  type CoverLetterResult,
  type ExtensionMessage,
  type MissingFieldsResult,
  type ResolveMissingFieldsMessage,
} from '../models/messages';

export function registerMessageRouter(): void {
  chrome.runtime.onMessage.addListener((message: ExtensionMessage, _sender, sendResponse) => {
    switch (message?.type) {
      case GENERATE_COVER_LETTER:
        void generateCoverLetter(message.vacancy).then(sendResponse);
        // The reply is async, so the channel has to be held open synchronously.
        return true;

      case RESOLVE_MISSING_FIELDS:
        void resolveMissingFields(message).then(sendResponse);
        return true;

      default:
        // Not ours. Returning a falsy value releases the channel for any other
        // listener -- claiming it would strand the sender.
        return false;
    }
  });
}

async function generateCoverLetter(vacancy: Vacancy): Promise<CoverLetterResult> {
  try {
    return { ok: true, coverLetter: await requestCoverLetter(vacancy) };
  } catch (error) {
    console.warn(`${LOG_PREFIX} cover letter request failed:`, error);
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

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
