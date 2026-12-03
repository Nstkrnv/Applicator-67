import { useEffect, useState } from 'react';

import { MAX_PAGE_TEXT_CHARS } from '../config/constants';
import type { Vacancy } from '../models/Vacancy';
import { mergeLlmFallback } from '../parser/applyLlmFallback';
import { extractRelevantPageText } from '../parser/PageTextExtractor';
import {
  getMissingRequiredFields,
  LEDGER_KEY_FIELDS,
  LLM_FALLBACK_FIELDS,
} from '../parser/requiredFields';
import { shouldUseLlmFallback } from '../parser/shouldUseLlmFallback';
import { parseVacancy } from '../parser/VacancyParser';
import { copyText } from '../utils/clipboard';
import {
  requestApplicationLogFromBackground,
  requestCoverLetterFromBackground,
  requestCoverLetterLocalesFromBackground,
  requestMissingFieldsFromBackground,
  saveCoverLetterPdfInBackground,
} from '../utils/messaging';
import { buildCoverLetterPdfBase64 } from '../utils/pdf';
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
  /** Whether the language buttons under Generate cover letter are showing. */
  const [isLocalePickerOpen, setLocalePickerOpen] = useState(false);
  /**
   * The languages the backend has a prompt for, or `null` until it has been
   * asked. Fetched once and kept: the answer comes from files in `config/`,
   * which do not change while a page is open, and asking on every click would
   * put a round trip in front of every letter.
   */
  const [coverLetterLocales, setCoverLetterLocales] = useState<string[] | null>(null);
  const [isLoadingCoverLetterLocales, setLoadingCoverLetterLocales] = useState(false);
  /** A `/parser` round trip is in flight for the fields the parsers missed. */
  const [isResolvingVacancy, setResolvingVacancy] = useState(false);
  /** A `/log-application` round trip is in flight. */
  const [isLoggingApplication, setLoggingApplication] = useState(false);
  /**
   * A `/cover-letter/pdf` round trip is in flight. A second click meanwhile
   * would save a second copy under `_1`, so it is ignored.
   */
  const [isSavingCoverLetterPdf, setSavingCoverLetterPdf] = useState(false);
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

  const handleDownloadCoverLetterPdf = async () => {
    if (coverLetter === null || isSavingCoverLetterPdf) {
      return;
    }

    let pdfBase64: string;
    try {
      pdfBase64 = buildCoverLetterPdfBase64(coverLetter);
    } catch (error) {
      showError(`Could not create the PDF: ${describeError(error)}`);
      return;
    }

    setSavingCoverLetterPdf(true);
    setStatus(null);

    try {
      // The backend names the file after the role and picks the folder.
      const result = await saveCoverLetterPdfInBackground({
        role: vacancy?.role ?? null,
        pdfBase64,
      });

      if (result.ok) {
        showInfo(`Cover letter saved to ${result.path}`);
      } else {
        showError(result.error);
      }
    } finally {
      setSavingCoverLetterPdf(false);
    }
  };

  /**
   * Reveal the language buttons, asking the backend what the languages are the
   * first time. Nothing here names a locale: the list is whatever `config/`
   * holds a cover-letter prompt for.
   */
  const handleToggleCoverLetterLocales = async () => {
    if (isLocalePickerOpen) {
      setLocalePickerOpen(false);
      return;
    }

    setLocalePickerOpen(true);

    if (coverLetterLocales !== null) {
      return;
    }

    setLoadingCoverLetterLocales(true);
    setStatus(null);

    try {
      const result = await requestCoverLetterLocalesFromBackground();

      if (result.ok) {
        setCoverLetterLocales(result.locales);
        return;
      }

      // Nothing came back to choose from, so there is nothing to leave open --
      // and closing it makes the next click a retry.
      setLocalePickerOpen(false);
      showError(result.error);
    } finally {
      setLoadingCoverLetterLocales(false);
    }
  };

  const handleGenerateCoverLetter = async (locale: string) => {
    // The choice has been made; the buttons have nothing left to offer until
    // the letter is back.
    setLocalePickerOpen(false);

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
    // vacancy it was written for -- or, now, which language it is in.
    setCoverLetter(null);
    // A draft of the letter being replaced has nothing left to apply to.
    setEditingCoverLetter(false);

    try {
      const result = await requestCoverLetterFromBackground(target, locale);

      if (result.ok) {
        setCoverLetter(result.coverLetter);
      } else {
        showError(result.error);
      }
    } finally {
      setGeneratingCoverLetter(false);
    }
  };

  const handleLogApplication = async () => {
    // Same rule as the cover letter: what is in state wins, edits included,
    // and a fresh parse is only the fallback when nothing has been read yet.
    let target = vacancy ?? (await readVacancyFromPage());
    if (target === null) {
      return;
    }

    // A vacancy already in state has not necessarily been through the model:
    // only a fresh parse runs the fallback, so a company the deterministic
    // parsers missed stays missing until something asks for it. Ask here,
    // rather than sending a request the backend can only refuse.
    const missingFields = getMissingRequiredFields(target, [...LLM_FALLBACK_FIELDS]);
    if (shouldUseLlmFallback(missingFields)) {
      target = await resolveMissingFields(target, missingFields);
    }

    // The ledger is keyed on these two and the backend answers 422 without
    // them. Naming the one that is missing, and where to fill it in, is worth
    // more than passing that refusal through.
    const missingKeyFields = getMissingRequiredFields(target, [...LEDGER_KEY_FIELDS]);
    if (missingKeyFields.length > 0) {
      showError(
        `Cannot log this application: ${missingKeyFields.join(' and ')} could not be read from ` +
          `this page. Fill ${missingKeyFields.length === 1 ? 'it' : 'them'} in under Show info, ` +
          `then try again.`,
      );
      return;
    }

    setLoggingApplication(true);
    setStatus(null);

    try {
      const result = await requestApplicationLogFromBackground({
        vacancy: target,
        // The letter as last saved, or null when none was generated. Either
        // way the application is worth logging.
        coverLetter,
        // Taken here rather than in the backend: this is when the user applied,
        // not when the request happened to arrive.
        appliedAt: new Date().toISOString(),
      });

      if (!result.ok) {
        showError(result.error);
        return;
      }

      // The ledger was reached and declined to write a second row. Not a
      // failure, so it reads as an aside rather than an alert.
      showInfo(
        result.duplicate
          ? 'Application for this company + role already exists.'
          : 'Application logged successfully.',
      );
    } finally {
      setLoggingApplication(false);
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
      isLoggingApplication={isLoggingApplication}
      coverLetterLocales={coverLetterLocales}
      isLocalePickerOpen={isLocalePickerOpen}
      isLoadingCoverLetterLocales={isLoadingCoverLetterLocales}
      onClose={() => setIsOpen(false)}
      onToggleCoverLetterLocales={() => void handleToggleCoverLetterLocales()}
      onGenerateCoverLetter={(locale) => void handleGenerateCoverLetter(locale)}
      onLogApplication={() => void handleLogApplication()}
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
      onDownloadCoverLetterPdf={() => void handleDownloadCoverLetterPdf()}
      isSavingCoverLetterPdf={isSavingCoverLetterPdf}
    />
  );
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
