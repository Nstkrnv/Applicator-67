/**
 * Renders the cover letter to a PDF and hands it to the browser's downloader.
 *
 * Everything happens in the page: jsPDF builds the file, and a blob URL on a
 * synthetic anchor triggers the save. That keeps the extension off the
 * `downloads` permission, which would otherwise have to be requested for every
 * site the content script runs on.
 */

import { jsPDF } from 'jspdf';

/** A4 in points, which is the unit jsPDF is configured with below. */
const MARGIN_X = 56;
const MARGIN_TOP = 72;
const MARGIN_BOTTOM = 72;
const FONT_SIZE = 11;
const LINE_HEIGHT = 16;

/** Long enough to stay recognisable, short enough for any file system. */
const MAX_SLUG_LENGTH = 60;

export function buildCoverLetterFileName(
  company: string | null,
  role: string | null,
): string {
  // A field the parser could not resolve simply drops out, rather than
  // leaving "cover-letter--backend-engineer.pdf".
  const parts = ['cover-letter', slugify(company), slugify(role)].filter(
    (part) => part !== '',
  );

  return `${parts.join('-')}.pdf`;
}

/**
 * Reduce a vacancy field to `[a-z0-9-]`.
 *
 * Whitelisting rather than stripping the handful of characters Windows rejects:
 * the file name also has to survive a `Content-Disposition` header and a
 * download directory on any OS, and accented or non-Latin titles are common.
 */
function slugify(value: string | null): string {
  if (value === null) {
    return '';
  }

  return value
    .normalize('NFKD')
    // Combining marks left behind by the decomposition above, so that
    // an accented title keeps its letters instead of losing them.
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, MAX_SLUG_LENGTH)
    .replace(/-+$/, '');
}

export function buildCoverLetterPdf(coverLetter: string): Blob {
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });

  doc.setFont('helvetica', 'normal');
  doc.setFontSize(FONT_SIZE);

  const pageHeight = doc.internal.pageSize.getHeight();
  const maxWidth = doc.internal.pageSize.getWidth() - MARGIN_X * 2;
  // splitTextToSize wraps on the real Helvetica metrics and keeps the letter's
  // own newlines, so the model's paragraph breaks survive into the PDF.
  const lines: string[] = doc.splitTextToSize(coverLetter, maxWidth);

  let y = MARGIN_TOP;
  for (const line of lines) {
    if (y > pageHeight - MARGIN_BOTTOM) {
      doc.addPage();
      y = MARGIN_TOP;
    }

    doc.text(line, MARGIN_X, y);
    y += LINE_HEIGHT;
  }

  return doc.output('blob');
}

export function downloadCoverLetterPdf(
  coverLetter: string,
  company: string | null,
  role: string | null,
): void {
  const url = URL.createObjectURL(buildCoverLetterPdf(coverLetter));
  const host = document.body ?? document.documentElement;

  const link = document.createElement('a');
  link.href = url;
  link.download = buildCoverLetterFileName(company, role);
  link.style.display = 'none';

  host.append(link);
  link.click();
  link.remove();

  // Revoking synchronously can cancel the download that was just started.
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
