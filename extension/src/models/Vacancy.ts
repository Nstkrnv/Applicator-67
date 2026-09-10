export interface Vacancy {
  company: string | null;
  role: string | null;
  location: string | null;
  description: string | null;
  skills: string | null;
  url: string;
}

/**
 * Every field a parser can contribute. `url` is deliberately excluded: it comes
 * from the browser, never from parsing.
 */
export const VACANCY_TEXT_FIELDS = [
  'company',
  'role',
  'location',
  'description',
  'skills',
] as const;

export type VacancyTextField = (typeof VACANCY_TEXT_FIELDS)[number];
