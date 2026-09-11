import { VACANCY_TEXT_FIELDS, type Vacancy, type VacancyTextField } from '../models/Vacancy';
import { isNonEmptyText } from '../utils/text';

/**
 * What a complete parse has to produce. Mirrors
 * `config/required-parser-fields.json`, which the backend reads under
 * `REQUIRED_PARSER_FIELDS`; the two lists are checked against each other on
 * every `/parser` call, and a field missing from the backend's copy is refused
 * there.
 */
export const REQUIRED_PARSER_FIELDS: readonly string[] = [
  'company',
  'role',
  'location',
  'description',
  'skills',
  'url',
];

/**
 * The subset the LLM may be asked to fill.
 *
 * `url` is required of a parse but can never be the model's job: it is read
 * from `window.location.href`, which is ground truth, and a model guess could
 * only make it worse.
 */
export const LLM_FALLBACK_FIELDS: readonly string[] = REQUIRED_PARSER_FIELDS.filter(
  (field) => field !== 'url',
);

/**
 * Which of `requiredFields` the deterministic parse left empty.
 *
 * Anything that is not a parseable text field -- `url` above all -- is dropped
 * rather than reported, so a stray entry in the configured list cannot put the
 * URL in front of the model.
 */
export function getMissingRequiredFields(vacancy: Vacancy, requiredFields: string[]): string[] {
  const missing = requiredFields.filter(
    (field) => isParseableField(field) && !isNonEmptyText(vacancy[field]),
  );

  return [...new Set(missing)];
}

function isParseableField(field: string): field is VacancyTextField {
  return (VACANCY_TEXT_FIELDS as readonly string[]).includes(field);
}
