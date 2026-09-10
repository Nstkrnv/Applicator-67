/**
 * Routes runtime messages that reach the service worker.
 *
 * The panel cannot call the backend itself (see `api/backendClient.ts`), so
 * every backend round trip arrives here as a message and leaves as a result.
 */

import { requestCoverLetter } from '../api/backendClient';
import { LOG_PREFIX } from '../config/constants';
import type { Vacancy } from '../models/Vacancy';
import {
  GENERATE_COVER_LETTER,
  type CoverLetterResult,
  type ExtensionMessage,
} from '../models/messages';

export function registerMessageRouter(): void {
  chrome.runtime.onMessage.addListener((message: ExtensionMessage, _sender, sendResponse) => {
    if (message?.type !== GENERATE_COVER_LETTER) {
      // Not ours. Returning a falsy value releases the channel for any other
      // listener -- claiming it would strand the sender.
      return false;
    }

    void generateCoverLetter(message.vacancy).then(sendResponse);

    // The reply is async, so the channel has to be held open synchronously.
    return true;
  });
}

async function generateCoverLetter(vacancy: Vacancy): Promise<CoverLetterResult> {
  try {
    return { ok: true, coverLetter: await requestCoverLetter(vacancy) };
  } catch (error) {
    const description = error instanceof Error ? error.message : String(error);
    console.warn(`${LOG_PREFIX} cover letter request failed:`, error);
    return { ok: false, error: description };
  }
}
