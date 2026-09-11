import { useEffect, useState } from 'react';

import { MAX_PAGE_TEXT_CHARS } from '../config/constants';
import type { Vacancy } from '../models/Vacancy';
import { mergeLlmFallback } from '../parser/applyLlmFallback';
import { extractRelevantPageText } from '../parser/PageTextExtractor';
import { getMissingRequiredFields, LLM_FALLBACK_FIELDS } from '../parser/requiredFields';
import { shouldUseLlmFallback } from '../parser/shouldUseLlmFallback';
import { parseVacancy } from '../parser/VacancyParser';
import { copyText } from '../utils/clipboard';
import {
  requestCoverLetterFromBackground,
  requestMissingFieldsFromBackground,
} from '../utils/messaging';
import { downloadCoverLetterPdf } from '../utils/pdf';
import { subscribeToToggle } from '../utils/panelBus';
import Sidebar, { type PanelStatus } from './components/Sidebar';

/**
 * Top-level UI state for the on-page panel. `vacancy` is the single source of
 * truth for everything downstream: whatever is in it -- parsed or hand-edited
 * -- is what the backend calls will send.
 */
export default function App() {
  const [isOpen, setIsOpen] = useState(true);
  const [status, setStatus] = useState<PanelStatus | null>(null);
  const [vacancy, setVacancy] = useState<Vacancy | null>(null);
  const [isVacancyVisible, setVacancyVisible] = useState(false);
  const [isEditingVacancy, setEditingVacancy] = useState(false);
  /**
   * The letter as it stands, generated or hand-edited. Every later step -- the
   * application log included -- reads this and nothing else, so a saved edit is
   * what gets used from then on.
   */
  const [coverLetter, setCoverLetter] = useState<string | null>(null);
  const [isGeneratingCoverLetter, setGeneratingCoverLetter] = useState(false);
  const [isEditingCoverLetter, setEditingCoverLetter] = useState(false);
  /** A `/parser` round trip is in flight for the fields the parsers missed. */
  const [isResolvingVacancy, setResolvingVacancy] = useState(false);
  /** Page the current vacancy was parsed from, before any manual URL edit. */
  const [parsedFromUrl, setParsedFromUrl] = useState<string | null>(null);

  // Toolbar clicks arrive through the content script, outside of React.
  useEffect(() => subscribeToToggle(() => setIsOpen((open) => !open)), []);

  const showInfo = (text: string) => setStatus({ text, tone: 'info' });
  const showError = (text: string) => setStatus({ text, tone: 'error' });

  /**
   * Parse the page into state and reveal the result, asking the backend to fill
   * anything the deterministic parsers left empty. Returns the vacancy so a
   * caller can use it immediately, without waiting for the state to settle.
   */
  const readVacancyFromPage = async (): Promise<Vacancy | null> => {
    let parsed: Vacancy;
    try {
      parsed = parseVacancy(document);
    } catch (error) {
      showError(`Could not read this page: ${describeError(error)}`);
      return null;
    }

    // Show the deterministic result before asking anyone anything: it is
    // complete on most pages, and on the rest it is still what the fallback
    // will be refining.
    setVacancy(parsed);
    setParsedFromUrl(window.location.href);
    setEditingVacancy(false);
    setStatus(null);
    setVacancyVisible(true);

    const missingFields = getMissingRequiredFields(parsed, [...LLM_FALLBACK_FIELDS]);
    if (!shouldUseLlmFallback(missingFields)) {
      return parsed;
    }

    return resolveMissingFields(parsed, missingFields);
  };

  /** Ask the backend for `missingFields`, and fill only what is still empty. */
  const resolveMissingFields = async (
    parsed: Vacancy,
    missingFields: string[],
  ): Promise<Vacancy> => {
    setResolvingVacancy(true);
    showInfo(`Looking up ${missingFields.join(', ')}...`);

    try {
      const result = await requestMissingFieldsFromBackground({
        // Never from the model, and never in doubt: the address bar.
        url: parsed.url,
        pageText: extractRelevantPageText(document).slice(0, MAX_PAGE_TEXT_CHARS),
        parsedVacancy: parsed,
        missingFields,
      });

      if (!result.ok) {
        // A failed lookup is not a failed parse. The deterministic result
        // stands, and the gaps are the user's to fill in by hand.
        showError(`Could not look up ${missingFields.join(', ')}: ${result.error}`);
        return parsed;
      }

      const merged = mergeLlmFallback(parsed, result.fields);
      // Functional form: if the vacancy changed while the request was in
      // flight, merge into what is there now. mergeLlmFallback never
      // overwrites, so a hand-edit made in the meantime still wins.
      setVacancy((current) => (current === null ? merged : mergeLlmFallback(current, result.fields)));

      const stillMissing = getMissingRequiredFields(merged, missingFields);
      setStatus(
        stillMissing.length === 0
          ? null
          : { text: `Still not found: ${stillMissing.join(', ')}.`, tone: 'info' },
      );

      return merged;
    } finally {
      setResolvingVacancy(false);
    }
  };

  const handleShowInfo = async () => {
    // Only re-parse for a page we have not read yet. Job boards navigate
    // without reloading, so the URL is what tells one vacancy from the next --
    // and re-parsing unconditionally would silently discard manual edits.
    if (vacancy !== null && parsedFromUrl === window.location.href) {
      setVacancyVisible(true);
      return;
    }

    await readVacancyFromPage();
  };

  // Presentation only. The parsed vacancy stays in state so the cover-letter
  // and logging steps can use it while the panel is collapsed.
  const handleHideInfo = () => {
    setVacancyVisible(false);
    setEditingVacancy(false);
  };

  const handleSaveVacancy = (edited: Vacancy) => {
    setVacancy(edited);
    setEditingVacancy(false);
    showInfo('Vacancy details updated.');
  };

  const handleSaveCoverLetter = (edited: string) => {
    setCoverLetter(edited);
    setEditingCoverLetter(false);
    showInfo('Cover letter updated.');
  };

  // Copy and PDF both read `coverLetter`, which Save has already replaced, so
  // neither can reach back to the model's original wording.
  const handleCopyCoverLetter = async () => {
    if (coverLetter === null) {
      return;
    }

    try {
      await copyText(coverLetter);
      showInfo('Cover letter copied.');
    } catch (error) {
      showError(`Could not copy the cover letter: ${describeError(error)}`);
    }
  };

  const handleDownloadCoverLetterPdf = () => {
    if (coverLetter === null) {
      return;
    }

    try {
      downloadCoverLetterPdf(coverLetter, vacancy?.company ?? null, vacancy?.role ?? null);
    } catch (error) {
      showError(`Could not create the PDF: ${describeError(error)}`);
    }
  };

  const handleGenerateCoverLetter = async () => {
    // Whatever is in state wins, edits included; falling back to a fresh parse
    // only when there is nothing there saves a mandatory trip through Show info.
    const target = vacancy ?? (await readVacancyFromPage());
    if (target === null) {
      return;
    }

    setGeneratingCoverLetter(true);
    setStatus(null);
    // The previous letter belongs to the previous request. Keeping it on
    // screen next to a new one in flight would leave it ambiguous which
    // vacancy it was written for.
    setCoverLetter(null);
    // A draft of the letter being replaced has nothing left to apply to.
    setEditingCoverLetter(false);

    try {
      const result = await requestCoverLetterFromBackground(target);

      if (result.ok) {
        setCoverLetter(result.coverLetter);
      } else {
        showError(result.error);
      }
    } finally {
      setGeneratingCoverLetter(false);
    }
  };

  if (!isOpen) {
    return null;
  }

  return (
    <Sidebar
      vacancy={vacancy}
      isVacancyVisible={isVacancyVisible}
      isEditingVacancy={isEditingVacancy}
      status={status}
      coverLetter={coverLetter}
      isGeneratingCoverLetter={isGeneratingCoverLetter}
      isEditingCoverLetter={isEditingCoverLetter}
      isResolvingVacancy={isResolvingVacancy}
      onClose={() => setIsOpen(false)}
      onGenerateCoverLetter={() => void handleGenerateCoverLetter()}
      onLogApplication={() => showInfo('Application logging is not wired up yet.')}
      onShowInfo={() => void handleShowInfo()}
      onHideInfo={handleHideInfo}
      onEditVacancy={() => setEditingVacancy(true)}
      onSaveVacancy={handleSaveVacancy}
      onCancelVacancyEdit={() => setEditingVacancy(false)}
      onEditCoverLetter={() => setEditingCoverLetter(true)}
      onSaveCoverLetter={handleSaveCoverLetter}
      // Unmounting the editor discards its draft; `coverLetter` was never
      // touched, so the last saved text is what comes back.
      onCancelCoverLetterEdit={() => setEditingCoverLetter(false)}
      onCopyCoverLetter={() => void handleCopyCoverLetter()}
      onDownloadCoverLetterPdf={handleDownloadCoverLetterPdf}
    />
  );
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
