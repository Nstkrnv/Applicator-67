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
}

export type ExtensionMessage = TogglePanelMessage | GenerateCoverLetterMessage;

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
