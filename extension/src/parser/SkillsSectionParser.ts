import { getElementText, isElementVisible, isInPageChrome } from '../utils/dom';
import { normalizeBlockText, normalizeInlineText } from '../utils/text';

/**
 * Recovers a skills section from a page that marks its sections with bold text
 * instead of with named containers -- the case `GenericDomParser`'s selectors
 * cannot reach, because the list is a run of sibling text nodes rather than the
 * subtree of any element.
 *
 * Deliberately narrow. The vocabulary below is small and English-only, and
 * every step prefers returning nothing to guessing: this covers the common
 * shape, not the long tail, which is the LLM fallback's job.
 */

/** Labels a posting uses to introduce its skills or requirements. */
const SKILL_LABELS = new Set([
  'skills',
  'key skills',
  'technical skills',
  'required skills',
  'skills and experience',
  'requirements',
  'minimum requirements',
  'job requirements',
  'qualifications',
  'minimum qualifications',
  'preferred qualifications',
  'advantageous',
  'nice to have',
  "what you'll bring",
  "what we're looking for",
]);

/** Elements a posting uses to label a section. */
const LABEL_SELECTOR = 'b, strong, h1, h2, h3, h4, h5, h6';
const LABEL_TAGS = new Set(['B', 'STRONG', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6']);

/** Siblings whose text needs a line of its own. Headings are boundaries. */
const BLOCK_TAGS = new Set([
  'DIV',
  'P',
  'UL',
  'OL',
  'LI',
  'DL',
  'DD',
  'DT',
  'TABLE',
  'TR',
  'SECTION',
  'ARTICLE',
  'PRE',
  'BLOCKQUOTE',
]);

/** Characters sites bullet with when they did not mark the list up as one. */
const BULLET = /\s*[•‣▪●·]\s*/g;

/** Below this a label introduced nothing, so it was only a heading. */
const MIN_SECTION_LENGTH = 12;

/** Above this the walk ran past the section into the rest of the document. */
const MAX_SECTION_LENGTH = 2000;

export function parseSkillsSection(document: Document): string | null {
  const sections: string[] = [];

  for (const label of document.querySelectorAll(LABEL_SELECTOR)) {
    if (isInPageChrome(label) || !isElementVisible(label)) {
      continue;
    }

    const name = readLabel(label);
    if (name === null || !SKILL_LABELS.has(name.toLowerCase())) {
      continue;
    }

    const body = readSection(label);
    if (body.length >= MIN_SECTION_LENGTH && body.length <= MAX_SECTION_LENGTH) {
      // The label is kept: "Advantageous" and "Requirements" mean different
      // things, and dropping it would flatten that distinction away.
      sections.push(`${name}\n${body}`);
    }
  }

  return sections.length === 0 ? null : sections.join('\n\n');
}

/** Normalizes a label so `&nbsp;Skills&nbsp;` and `Requirements:` both match. */
function readLabel(element: Element): string | null {
  const text = normalizeInlineText(element.textContent ?? '')
    .replace(/’/g, "'")
    .replace(/[:–—-]\s*$/, '')
    .trim();

  return text === '' ? null : text;
}

/**
 * Everything between this label and the next one. The content is not inside the
 * label, it follows it, so this walks siblings rather than descending.
 */
function readSection(label: Element): string {
  const parts: string[] = [];

  for (let node = label.nextSibling; node !== null; node = node.nextSibling) {
    if (isSectionBoundary(node)) {
      break;
    }
    parts.push(readNodeText(node));
  }

  return normalizeBlockText(parts.join('').replace(BULLET, '\n• '));
}

/**
 * A sibling ends the section when it is a label or merely contains one, since
 * either way the next section starts there. Both halves are needed: sections
 * separated by bold text inside one paragraph hit the first, and a heading
 * followed by paragraphs that open with their own bold labels hits the second
 * -- without it that heading's section runs to the end of the document.
 *
 * Any label ends the section, not only one from the vocabulary: an unrecognized
 * heading such as "Analysis and Design" is still where this section stops.
 */
function isSectionBoundary(node: Node): boolean {
  if (node.nodeType !== Node.ELEMENT_NODE) {
    return false;
  }

  const element = node as Element;
  return (
    LABEL_TAGS.has(element.tagName.toUpperCase()) || element.querySelector(LABEL_SELECTOR) !== null
  );
}

function readNodeText(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) {
    return node.nodeValue ?? '';
  }

  if (node.nodeType !== Node.ELEMENT_NODE) {
    return '';
  }

  const element = node as Element;
  const tag = element.tagName.toUpperCase();

  if (tag === 'BR') {
    return '\n';
  }

  if (!isElementVisible(element)) {
    return '';
  }

  const text = getElementText(element);
  return BLOCK_TAGS.has(tag) ? `\n${text}\n` : text;
}
