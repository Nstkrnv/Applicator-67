import { VACANCY_TEXT_FIELDS, type Vacancy } from '../models/Vacancy';
import { isNonEmptyText } from '../utils/text';

/**
 * Fill empty fields from the model's answer, and only empty ones.
 *
 * The fallback is additive: a value the deterministic parsers found, or one the
 * user typed by hand, always wins over whatever the model returned. `url` is not
 * merged at all -- it is not in `VACANCY_TEXT_FIELDS`, so it comes through from
 * `vacancy` untouched.
 */
export function mergeLlmFallback(vacancy: Vacancy, fallback: Partial<Vacancy>): Vacancy {
  const merged: Vacancy = { ...vacancy };

  for (const field of VACANCY_TEXT_FIELDS) {
    if (isNonEmptyText(merged[field])) {
      continue;
    }

    const candidate = fallback[field];
    if (isNonEmptyText(candidate)) {
      merged[field] = candidate.trim();
    }
  }

  return merged;
}
