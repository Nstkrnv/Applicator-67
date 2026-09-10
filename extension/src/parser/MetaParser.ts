import type { Vacancy } from '../models/Vacancy';
import { toInlineText } from '../utils/text';

/** Separators sites use to append their own name to a page title. */
const TITLE_SEPARATOR = /\s+[|–—·•]\s+|\s+-\s+|\s+::\s+/;

/** "Senior Engineer at Acme" / "Senior Engineer @ Acme". */
const ROLE_AT_COMPANY = /^(.{2,160}?)\s+(?:at|@)\s+(.{2,80})$/i;

const MIN_ROLE_LENGTH = 3;
const MAX_ROLE_LENGTH = 160;

/**
 * Reads the page's generic metadata. Weaker than JSON-LD but present almost
 * everywhere, and a good fallback when a site ships no structured data.
 */
export function parseMetadata(document: Document): Partial<Vacancy> {
  const title = readMeta(document, 'og:title', 'twitter:title') ?? toInlineText(document.title);
  const { role, company } = readTitle(title);

  return {
    role,
    company,
    description: readMeta(document, 'og:description', 'twitter:description', 'description'),
    // No metadata convention carries skills, so this reads the ad-hoc names a
    // handful of boards emit and otherwise finds nothing. `keywords` is
    // deliberately not consulted: it holds SEO filler far more often than a
    // skill list, and metadata outranks the DOM heuristics -- a wrong value
    // here would suppress a right one taken from the page.
    skills: readMeta(document, 'og:skills', 'job:skills', 'skills'),
  };
}

function readMeta(document: Document, ...names: string[]): string | null {
  for (const name of names) {
    const element = document.querySelector(`meta[property="${name}"], meta[name="${name}"]`);
    const content = toInlineText(element?.getAttribute('content'));
    if (content !== null) {
      return content;
    }
  }

  return null;
}

/**
 * Page titles are only loosely structured, so this stays deliberately timid:
 * drop any trailing site-name segments, then split on "at"/"@" if present.
 * Guessing wrong here is worse than returning null, because metadata outranks
 * the generic DOM heuristics.
 */
function readTitle(title: string | null): { role: string | null; company: string | null } {
  if (title === null) {
    return { role: null, company: null };
  }

  const head = toInlineText(title.split(TITLE_SEPARATOR)[0]);
  if (head === null) {
    return { role: null, company: null };
  }

  const match = ROLE_AT_COMPANY.exec(head);
  const role = toInlineText(match?.[1] ?? head);
  const company = toInlineText(match?.[2]);

  if (role === null || role.length < MIN_ROLE_LENGTH || role.length > MAX_ROLE_LENGTH) {
    return { role: null, company };
  }

  return { role, company };
}
