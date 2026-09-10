/** Collapses every run of whitespace, including newlines, into single spaces. */
export function normalizeInlineText(value: string): string {
  return value.replace(/\s+/g, ' ').trim();
}

/**
 * Collapses horizontal whitespace but keeps line structure, so multi-paragraph
 * job descriptions stay readable. Blank runs are capped at one empty line.
 */
export function normalizeBlockText(value: string): string {
  return value
    .replace(/\r\n?/g, '\n')
    .replace(/[^\S\n]+/g, ' ')
    .split('\n')
    .map((line) => line.trim())
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

export function isNonEmptyText(value: unknown): value is string {
  return typeof value === 'string' && value.trim() !== '';
}

/** Normalizes a candidate single-line field value, or null if there is nothing left. */
export function toInlineText(value: unknown): string | null {
  if (typeof value !== 'string') {
    return null;
  }
  const normalized = normalizeInlineText(value);
  return normalized === '' ? null : normalized;
}

/** Normalizes a candidate multi-line field value, or null if there is nothing left. */
export function toBlockText(value: unknown): string | null {
  if (typeof value !== 'string') {
    return null;
  }
  const normalized = normalizeBlockText(value);
  return normalized === '' ? null : normalized;
}

/**
 * JSON-LD descriptions routinely carry escaped HTML markup. Parsing it with
 * DOMParser is inert (no scripts run, no resources load) and gives far better
 * results than a tag-stripping regex.
 */
export function stripHtmlToText(html: string): string {
  if (!html.includes('<')) {
    return normalizeBlockText(html);
  }

  // textContent would run the markup's block boundaries together.
  const withBreaks = html
    .replace(/<\s*br\s*\/?\s*>/gi, '\n')
    .replace(/<\/\s*(?:p|div|li|ul|ol|h[1-6]|tr|section|article|blockquote)\s*>/gi, '\n');

  const parsed = new DOMParser().parseFromString(withBreaks, 'text/html');
  return normalizeBlockText(parsed.body.textContent ?? '');
}
