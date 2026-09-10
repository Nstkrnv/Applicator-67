/**
 * The panel's side of the messaging layer: one call per backend round trip,
 * with every failure mode already flattened into a result the UI can render.
 */

import {
  GENERATE_COVER_LETTER,
  type CoverLetterResult,
  type GenerateCoverLetterMessage,
} from '../models/messages';
import type { Vacancy } from '../models/Vacancy';

export async function requestCoverLetterFromBackground(
  vacancy: Vacancy,
): Promise<CoverLetterResult> {
  const message: GenerateCoverLetterMessage = { type: GENERATE_COVER_LETTER, vacancy };

  let result: unknown;
  try {
    result = await chrome.runtime.sendMessage(message);
  } catch {
    // The worker died mid-request, or the extension was reloaded while this
    // page kept an orphaned content script.
    return {
      ok: false,
      error: 'The extension background worker did not respond. Reload the page and try again.',
    };
  }

  if (!isCoverLetterResult(result)) {
    return { ok: false, error: 'The extension background worker sent an unexpected reply.' };
  }

  return result;
}

function isCoverLetterResult(value: unknown): value is CoverLetterResult {
  if (typeof value !== 'object' || value === null || !('ok' in value)) {
    return false;
  }

  const result = value as Partial<CoverLetterResult>;
  return result.ok === true
    ? typeof (result as { coverLetter?: unknown }).coverLetter === 'string'
    : typeof (result as { error?: unknown }).error === 'string';
}
