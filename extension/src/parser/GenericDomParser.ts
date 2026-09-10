import { getElementInlineText, getElementText, isElementVisible, isInPageChrome } from '../utils/dom';
import { parseSkillsSection } from './SkillsSectionParser';

interface FieldRule {
  /** Tried in order; within a selector, the first acceptable element wins. */
  readonly selectors: readonly string[];
  readonly minLength: number;
  readonly maxLength: number;
  /** Descriptions keep their line structure; short fields are flattened. */
  readonly multiline?: boolean;
  /** Drop elements that only label a section, e.g. an `<h3>Key skills</h3>`. */
  readonly skipHeadings?: boolean;
}

/** Tags that name a section rather than hold it. */
const HEADING_TAGS = new Set(['H1', 'H2', 'H3', 'H4', 'H5', 'H6', 'DT', 'LABEL', 'LEGEND', 'TH']);

const ROLE_RULE: FieldRule = {
  selectors: [
    '[class*="job-title" i]',
    '[class*="jobtitle" i]',
    '[class*="posting-headline" i]',
    '[data-testid*="job-title" i]',
    'main h1',
    'article h1',
    'h1',
  ],
  minLength: 3,
  maxLength: 160,
};

const COMPANY_RULE: FieldRule = {
  selectors: [
    '[itemprop="hiringOrganization"]',
    '[class*="company-name" i]',
    '[class*="employer" i]',
    '[data-testid*="company" i]',
    '[class*="company" i]',
  ],
  minLength: 2,
  maxLength: 80,
};

const LOCATION_RULE: FieldRule = {
  selectors: [
    '[itemprop="jobLocation"]',
    '[class*="job-location" i]',
    '[class*="workplace" i]',
    '[data-testid*="location" i]',
    '[class*="location" i]',
  ],
  minLength: 2,
  maxLength: 120,
};

const DESCRIPTION_RULE: FieldRule = {
  selectors: [
    '[itemprop="description"]',
    '[class*="job-description" i]',
    '[class*="jobdescription" i]',
    '[class*="description" i]',
    'main article',
    'article',
    'main',
  ],
  // Long enough that a one-line summary blurb cannot win.
  minLength: 120,
  maxLength: Number.POSITIVE_INFINITY,
  multiline: true,
};

const SKILLS_RULE: FieldRule = {
  selectors: [
    '[itemprop="skills"]',
    '[class*="job-skill" i]',
    '[class*="jobskill" i]',
    '[data-testid*="skill" i]',
    '[class*="skill" i]',
    '[class*="qualification" i]',
    '[class*="requirement" i]',
  ],
  // Past a bare "Skills" label, but still short enough to keep a two-chip list.
  minLength: 12,
  // The last two selectors are loose enough to match a page-sized wrapper, and
  // a genuine skills section never runs this long.
  maxLength: 4000,
  multiline: true,
  skipHeadings: true,
};

export function parseRole(document: Document): string | null {
  return findText(document, ROLE_RULE);
}

export function parseCompany(document: Document): string | null {
  return findText(document, COMPANY_RULE);
}

export function parseLocation(document: Document): string | null {
  return findText(document, LOCATION_RULE);
}

export function parseDescription(document: Document): string | null {
  return findText(document, DESCRIPTION_RULE);
}

/**
 * Named containers first: a site that says which element holds its skills is
 * more trustworthy than a keyword match. The label walk only runs for pages
 * that name nothing, where the list is a run of siblings under a bold heading.
 */
export function parseSkills(document: Document): string | null {
  return findText(document, SKILLS_RULE) ?? parseSkillsSection(document);
}

function findText(document: Document, rule: FieldRule): string | null {
  for (const selector of rule.selectors) {
    for (const element of document.querySelectorAll(selector)) {
      if (isInPageChrome(element) || !isElementVisible(element)) {
        continue;
      }

      if (rule.skipHeadings === true && HEADING_TAGS.has(element.tagName.toUpperCase())) {
        continue;
      }

      const text = rule.multiline === true ? getElementText(element) : getElementInlineText(element);
      if (text.length >= rule.minLength && text.length <= rule.maxLength) {
        return text;
      }
    }
  }

  return null;
}
