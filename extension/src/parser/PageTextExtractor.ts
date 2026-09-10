import { isElementVisible, isPageChromeTag } from '../utils/dom';
import { normalizeBlockText } from '../utils/text';

/** Elements that never carry vacancy prose. */
const IGNORED_TAGS = new Set([
  'SCRIPT',
  'STYLE',
  'NOSCRIPT',
  'TEMPLATE',
  'SVG',
  'CANVAS',
  'IFRAME',
  'OBJECT',
  'EMBED',
  'VIDEO',
  'AUDIO',
  'SELECT',
  'DATALIST',
]);

/** Elements whose text should start and end on its own line. */
const BLOCK_TAGS = new Set([
  'ADDRESS',
  'ARTICLE',
  'BLOCKQUOTE',
  'BR',
  'DD',
  'DIV',
  'DL',
  'DT',
  'FIELDSET',
  'FIGURE',
  'H1',
  'H2',
  'H3',
  'H4',
  'H5',
  'H6',
  'HR',
  'LI',
  'MAIN',
  'OL',
  'P',
  'PRE',
  'SECTION',
  'TABLE',
  'TD',
  'TH',
  'TR',
  'UL',
]);

/** Consent/cookie widgets, matched on id and class name. */
const COOKIE_BANNER_PATTERN = /cookie|consent|gdpr|onetrust|truste|cmp-banner|privacy-banner/i;

/**
 * Cleaned, readable text of the vacancy page, for the LLM fallback that a later
 * milestone will add. Nothing calls an LLM here -- this only prepares the input.
 */
export function extractRelevantPageText(document: Document): string {
  const body: HTMLElement | null = document.body;
  if (body === null) {
    return '';
  }

  const chunks: string[] = [];
  collectText(body, chunks);
  return normalizeBlockText(chunks.join(''));
}

function collectText(node: Node, chunks: string[]): void {
  for (const child of node.childNodes) {
    if (child.nodeType === Node.TEXT_NODE) {
      chunks.push(child.nodeValue ?? '');
      continue;
    }

    if (child.nodeType !== Node.ELEMENT_NODE) {
      continue;
    }

    const element = child as Element;
    if (shouldSkip(element)) {
      continue;
    }

    const isBlock = BLOCK_TAGS.has(element.tagName.toUpperCase());
    if (isBlock) {
      chunks.push('\n');
    }

    collectText(element, chunks);

    if (isBlock) {
      chunks.push('\n');
    }
  }
}

function shouldSkip(element: Element): boolean {
  if (IGNORED_TAGS.has(element.tagName.toUpperCase())) {
    return true;
  }
  if (isPageChromeTag(element)) {
    return true;
  }
  if (looksLikeCookieBanner(element)) {
    return true;
  }
  return !isElementVisible(element);
}

function looksLikeCookieBanner(element: Element): boolean {
  const className = typeof element.className === 'string' ? element.className : '';
  return COOKIE_BANNER_PATTERN.test(`${element.id} ${className}`);
}
