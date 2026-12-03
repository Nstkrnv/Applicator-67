/**
 * Renders the cover letter to a PDF in the page with jsPDF.
 *
 * The file is not downloaded by the browser: a download can only land in the
 * browser's own Downloads folder, and letters belong in the folder named by
 * `COVER_LETTERS_DIR` in the backend's `config/.env`. So the PDF goes to the
 * backend as base64, and the backend chooses the name (`Korneva_<role>.pdf`,
 * with `_1`, `_2`, ... on a collision) and writes it.
 */

import { jsPDF } from 'jspdf';

/** A4 in points, which is the unit jsPDF is configured with below. */
const MARGIN_X = 56;
const MARGIN_TOP = 72;
const MARGIN_BOTTOM = 72;
const FONT_SIZE = 11;
const LINE_HEIGHT = 16;

function buildCoverLetterDoc(coverLetter: string): jsPDF {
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

  return doc;
}

/** The PDF as base64, ready to cross the message channel to the backend. */
export function buildCoverLetterPdfBase64(coverLetter: string): string {
  // jsPDF's data URI is `data:application/pdf;filename=...;base64,<payload>`.
  const dataUri: string = buildCoverLetterDoc(coverLetter).output('datauristring');
  return dataUri.slice(dataUri.indexOf('base64,') + 'base64,'.length);
}
