/**
 * Clipboard access from the content script.
 *
 * `navigator.clipboard` is only defined in a secure context, and vacancies are
 * not always served over https -- hence the `execCommand` fallback, which is
 * deprecated but is the only thing that works on a plain http page.
 */

export async function copyText(text: string): Promise<void> {
  if (navigator.clipboard !== undefined) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      // Permissions-Policy on the host page, or a document that lost focus
      // between the click and the write. Fall through and try the old way.
    }
  }

  if (!copyWithExecCommand(text)) {
    throw new Error('the browser refused the clipboard write');
  }
}

/**
 * Selects the text in an off-screen textarea and copies the selection.
 *
 * The textarea has to be in the page document rather than the panel's shadow
 * root: `execCommand` copies the *document's* selection, and a selection
 * inside a shadow tree is not visible as one.
 */
function copyWithExecCommand(text: string): boolean {
  const host = document.body ?? document.documentElement;
  const previouslyFocused = document.activeElement;

  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.setAttribute('readonly', '');
  textarea.setAttribute('aria-hidden', 'true');
  // Off-screen rather than hidden: display:none and visibility:hidden are both
  // unselectable, and scrolling the page would be visible to the user.
  textarea.style.cssText = 'position:fixed;top:-9999px;left:-9999px;opacity:0;';

  host.append(textarea);

  try {
    textarea.select();
    textarea.setSelectionRange(0, text.length);
    return document.execCommand('copy');
  } catch {
    return false;
  } finally {
    textarea.remove();
    if (previouslyFocused instanceof HTMLElement) {
      previouslyFocused.focus();
    }
  }
}
