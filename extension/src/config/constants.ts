/** Id of the host element the content script appends to the page. */
export const CONTENT_ROOT_ID = 'job-application-assistant-root';

/** Prefix for every log line the extension writes, to keep page consoles readable. */
export const LOG_PREFIX = '[job-application-assistant]';

/**
 * Where the FastAPI backend listens. Only the service worker calls it -- a
 * content script's fetch carries the host page's origin, so it would be at the
 * mercy of that page's CSP and of CORS. Keep this in step with
 * `host_permissions` in manifest.json.
 */
export const BACKEND_BASE_URL = 'http://127.0.0.1:8000';

export const COVER_LETTER_ENDPOINT = `${BACKEND_BASE_URL}/cover-letter`;

/**
 * The languages a cover letter can be asked for. Fetched rather than listed:
 * the backend answers with whatever prompt files `config/` holds, so adding a
 * language never touches the extension.
 */
export const COVER_LETTER_LOCALES_ENDPOINT = `${BACKEND_BASE_URL}/cover-letter/locales`;

/**
 * Saves a rendered cover-letter PDF into the folder `COVER_LETTERS_DIR` names in
 * the backend's `config/.env`. The browser can only download into its own
 * Downloads folder, so the file is written by the backend instead.
 */
export const COVER_LETTER_PDF_ENDPOINT = `${BACKEND_BASE_URL}/cover-letter/pdf`;

export const PARSER_ENDPOINT = `${BACKEND_BASE_URL}/parser`;

export const LOG_APPLICATION_ENDPOINT = `${BACKEND_BASE_URL}/log-application`;

/**
 * Cap on the page text sent to the fallback parser. A vacancy page can carry
 * hundreds of kilobytes of navigation and boilerplate, and all of it would
 * cross the message channel before the backend ever saw it. The backend
 * truncates again, lower, when building the prompt.
 */
export const MAX_PAGE_TEXT_CHARS = 40_000;

/**
 * Comfortably longer than the backend's own OpenAI timeout, so a slow model
 * surfaces as the backend's error rather than as a bare client abort.
 */
export const BACKEND_TIMEOUT_MS = 90_000;
