import { VACANCY_TEXT_FIELDS, type Vacancy } from '../models/Vacancy';
import { isNonEmptyText, stripHtmlToText, toInlineText } from '../utils/text';

/** Keys that legitimately wrap a JobPosting inside another JSON-LD node. */
const NESTED_KEYS = ['@graph', 'mainEntity', 'itemListElement', 'item'] as const;

/**
 * Where a posting keeps its skills, best first. `skills` is the direct
 * schema.org field; the other two routinely carry the same content on postings
 * written before it existed or generated from an older ATS template.
 */
const SKILL_KEYS = ['skills', 'experienceRequirements', 'qualifications'] as const;

/** How many physical locations to keep when a posting lists several. */
const MAX_LOCATIONS = 3;

/**
 * Reads schema.org JobPosting data from the page's JSON-LD blocks. This is the
 * highest-quality source available, so it is tried first.
 *
 * Tolerates everything real pages throw at it: a bare object, an array, an
 * `@graph` wrapper, several blocks on one page, and blocks that are not valid
 * JSON at all.
 */
export function parseJsonLd(document: Document): Partial<Vacancy> {
  const merged: Partial<Vacancy> = {};

  for (const posting of collectJobPostings(document)) {
    const parsed = readPosting(posting);
    for (const field of VACANCY_TEXT_FIELDS) {
      if (!isNonEmptyText(merged[field]) && isNonEmptyText(parsed[field])) {
        merged[field] = parsed[field];
      }
    }
  }

  return merged;
}

function collectJobPostings(document: Document): Record<string, unknown>[] {
  const postings: Record<string, unknown>[] = [];

  for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
    const data = parseJsonSafely(script.textContent);
    if (data !== null) {
      collectPostingNodes(data, postings);
    }
  }

  return postings;
}

function collectPostingNodes(value: unknown, out: Record<string, unknown>[]): void {
  if (Array.isArray(value)) {
    for (const item of value) {
      collectPostingNodes(item, out);
    }
    return;
  }

  if (!isRecord(value)) {
    return;
  }

  if (isJobPosting(value)) {
    out.push(value);
  }

  for (const key of NESTED_KEYS) {
    if (key in value) {
      collectPostingNodes(value[key], out);
    }
  }
}

/** A malformed block must never stop the well-formed ones from being read. */
function parseJsonSafely(raw: string | null): unknown {
  if (raw === null) {
    return null;
  }

  const text = raw
    .trim()
    .replace(/^(?:\/\/)?\s*<!\[CDATA\[/, '')
    .replace(/(?:\/\/)?\s*\]\]>$/, '')
    .trim();

  if (text === '') {
    return null;
  }

  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

function isJobPosting(node: Record<string, unknown>): boolean {
  const declared = node['@type'];
  const types = Array.isArray(declared) ? declared : [declared];

  // `@type` may be a bare name or a full schema.org URL.
  return types.some(
    (type) => typeof type === 'string' && type.split('/').pop()?.toLowerCase() === 'jobposting',
  );
}

function readPosting(node: Record<string, unknown>): Partial<Vacancy> {
  return {
    role: toInlineText(node['title']),
    company: readCompany(node['hiringOrganization']),
    location: readLocation(node),
    description: readDescription(node['description']),
    skills: readSkills(node),
  };
}

function readCompany(value: unknown): string | null {
  for (const candidate of asArray(value)) {
    if (typeof candidate === 'string') {
      const name = toInlineText(candidate);
      if (name !== null) {
        return name;
      }
      continue;
    }

    if (isRecord(candidate)) {
      const name = toInlineText(candidate['name']) ?? toInlineText(candidate['legalName']);
      if (name !== null) {
        return name;
      }
    }
  }

  return null;
}

function readLocation(node: Record<string, unknown>): string | null {
  const places: string[] = [];
  for (const place of asArray(node['jobLocation'])) {
    const formatted = formatPlace(place);
    if (formatted !== null && !places.includes(formatted)) {
      places.push(formatted);
    }
  }

  const physical = places.slice(0, MAX_LOCATIONS).join(' / ');

  if (!isRemote(node['jobLocationType'])) {
    return physical === '' ? null : physical;
  }

  const where = physical !== '' ? physical : formatRegions(node['applicantLocationRequirements']);
  return where === null ? 'Remote' : `Remote (${where})`;
}

function formatPlace(value: unknown): string | null {
  if (typeof value === 'string') {
    return toInlineText(value);
  }

  if (!isRecord(value)) {
    return null;
  }

  const address = value['address'];

  if (typeof address === 'string') {
    return toInlineText(address);
  }

  if (isRecord(address)) {
    const parts = [
      toInlineText(address['addressLocality']),
      toInlineText(address['addressRegion']),
      readCountry(address['addressCountry']),
    ].filter(isNonEmptyText);

    if (parts.length > 0) {
      return parts.join(', ');
    }

    const street = toInlineText(address['streetAddress']);
    if (street !== null) {
      return street;
    }
  }

  return toInlineText(value['name']);
}

function readCountry(value: unknown): string | null {
  if (isRecord(value)) {
    return toInlineText(value['name']);
  }
  return toInlineText(value);
}

function formatRegions(value: unknown): string | null {
  const names = asArray(value)
    .map((entry) => (isRecord(entry) ? toInlineText(entry['name']) : toInlineText(entry)))
    .filter(isNonEmptyText);

  return names.length === 0 ? null : names.slice(0, MAX_LOCATIONS).join(', ');
}

function isRemote(value: unknown): boolean {
  return asArray(value).some(
    (entry) => typeof entry === 'string' && entry.trim().toUpperCase() === 'TELECOMMUTE',
  );
}

function readSkills(node: Record<string, unknown>): string | null {
  for (const key of SKILL_KEYS) {
    const entries = asArray(node[key]).map(readSkillEntry).filter(isNonEmptyText);
    if (entries.length > 0) {
      // One entry per line, so a list stays a list and a lone string is
      // returned exactly as the posting wrote it.
      return entries.join('\n');
    }
  }

  return null;
}

/** An entry is either a string -- often with markup -- or a DefinedTerm node. */
function readSkillEntry(value: unknown): string | null {
  if (typeof value === 'string') {
    const text = stripHtmlToText(value);
    return text === '' ? null : text;
  }

  if (isRecord(value)) {
    return toInlineText(value['name']) ?? toInlineText(value['description']);
  }

  return null;
}

function readDescription(value: unknown): string | null {
  if (typeof value !== 'string') {
    return null;
  }
  const text = stripHtmlToText(value);
  return text === '' ? null : text;
}

function asArray(value: unknown): unknown[] {
  if (value === undefined || value === null) {
    return [];
  }
  return Array.isArray(value) ? value : [value];
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
