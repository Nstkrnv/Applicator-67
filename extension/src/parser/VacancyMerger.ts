import { VACANCY_TEXT_FIELDS, type Vacancy } from '../models/Vacancy';
import { isNonEmptyText } from '../utils/text';

/**
 * Combines parser results into one Vacancy, field by field: for each field the
 * first source that produced a non-empty value wins, so callers express
 * confidence purely through argument order.
 *
 * Sources cannot influence `url` -- it is supplied by the caller from the
 * browser and copied through untouched.
 */
export function mergeVacancySources(url: string, ...sources: Partial<Vacancy>[]): Vacancy {
  const merged: Vacancy = {
    company: null,
    role: null,
    location: null,
    description: null,
    skills: null,
    url,
  };

  for (const field of VACANCY_TEXT_FIELDS) {
    for (const source of sources) {
      const value = source[field];
      if (isNonEmptyText(value)) {
        merged[field] = value;
        break;
      }
    }
  }

  return merged;
}
