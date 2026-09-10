import { normalizeBlockText, normalizeInlineText } from './text';

/**
 * Landmarks whose content is site furniture rather than vacancy content.
 * `header` is handled separately: inside `main`/`article` it is usually the
 * vacancy's own heading block, which we very much want.
 */
const PAGE_CHROME_TAGS = new Set(['NAV', 'FOOTER', 'ASIDE']);

export function isPageChromeTag(element: Element): boolean {
  const tag = element.tagName.toUpperCase();
  if (PAGE_CHROME_TAGS.has(tag)) {
    return true;
  }
  return tag === 'HEADER' && element.closest('main, article') === null;
}

export function isInPageChrome(element: Element): boolean {
  for (let current: Element | null = element; current !== null; current = current.parentElement) {
    if (isPageChromeTag(current)) {
      return true;
    }
  }
  return false;
}

export function isElementVisible(element: Element): boolean {
  if (element.hasAttribute('hidden') || element.getAttribute('aria-hidden') === 'true') {
    return false;
  }
  // Not implemented everywhere (jsdom, older engines); assume visible if absent.
  if (typeof element.checkVisibility !== 'function') {
    return true;
  }
  // Opacity is deliberately not checked: content that fades in on scroll is
  // still content.
  return element.checkVisibility({ contentVisibilityAuto: true, visibilityProperty: true });
}

/** Rendered text where the engine can give it to us, falling back to raw text. */
export function getElementText(element: Element): string {
  const rendered = (element as Partial<HTMLElement>).innerText;
  return normalizeBlockText(typeof rendered === 'string' ? rendered : (element.textContent ?? ''));
}

export function getElementInlineText(element: Element): string {
  return normalizeInlineText(getElementText(element));
}
