import type { Vacancy } from '../models/Vacancy';
import {
  parseCompany,
  parseDescription,
  parseLocation,
  parseRole,
  parseSkills,
} from './GenericDomParser';
import { parseJsonLd } from './JsonLdParser';
import { parseMetadata } from './MetaParser';
import { isNonEmptyText } from '../utils/text';
import { mergeVacancySources } from './VacancyMerger';

/**
 * Orchestrates the deterministic parsers. No network call and no LLM: every
 * value comes from the page that is already loaded in front of the user.
 */
export function parseVacancy(document: Document): Vacancy {
  // The one field that is never inferred. The address bar is ground truth, so
  // it is read from the browser rather than from anything on the page.
  const url = window.location.href;

  const jsonLd = parseJsonLd(document);
  const metadata = parseMetadata(document);
  const genericDom: Partial<Vacancy> = {
    role: parseRole(document),
    company: parseCompany(document),
    location: parseLocation(document),
    description: parseDescription(document),
    skills: parseSkills(document),
  };

  // Description is the one field where source rank is the wrong test:
  // og:description is a truncated blurb, while the DOM fallback is usually the
  // whole posting body. Between those two, completeness wins. JSON-LD still
  // wins outright -- it carries the full description by definition.
  const description: Partial<Vacancy> = {
    description: jsonLd.description ?? preferLonger(genericDom.description, metadata.description),
  };

  // Priority order. Site-specific (ATS) parsers will slot in between JSON-LD
  // and metadata once they exist.
  return mergeVacancySources(url, description, jsonLd, metadata, genericDom);
}

function preferLonger(a: string | null | undefined, b: string | null | undefined): string | null {
  const first = isNonEmptyText(a) ? a : null;
  const second = isNonEmptyText(b) ? b : null;

  if (first === null || second === null) {
    return first ?? second;
  }

  return first.length >= second.length ? first : second;
}
