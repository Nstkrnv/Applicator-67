import { useEffect, useState } from 'react';

import type { Vacancy } from '../models/Vacancy';
import { parseVacancy } from '../parser/VacancyParser';
import { requestCoverLetterFromBackground } from '../utils/messaging';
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
  /** Page the current vacancy was parsed from, before any manual URL edit. */
  const [parsedFromUrl, setParsedFromUrl] = useState<string | null>(null);

  // Toolbar clicks arrive through the content script, outside of React.
  useEffect(() => subscribeToToggle(() => setIsOpen((open) => !open)), []);

  const showInfo = (text: string) => setStatus({ text, tone: 'info' });
  const showError = (text: string) => setStatus({ text, tone: 'error' });

  /**
   * Parse the page into state and reveal the result. Returns the vacancy so a
   * caller can use it immediately, without waiting for the state to settle.
   */
  const readVacancyFromPage = (): Vacancy | null => {
    try {
      const parsed = parseVacancy(document);
      setVacancy(parsed);
      setParsedFromUrl(window.location.href);
      setEditingVacancy(false);
      setStatus(null);
      setVacancyVisible(true);
      return parsed;
    } catch (error) {
      showError(`Could not read this page: ${describeError(error)}`);
      return null;
    }
  };

  const handleShowInfo = () => {
    // Only re-parse for a page we have not read yet. Job boards navigate
    // without reloading, so the URL is what tells one vacancy from the next --
    // and re-parsing unconditionally would silently discard manual edits.
    if (vacancy !== null && parsedFromUrl === window.location.href) {
      setVacancyVisible(true);
      return;
    }

    readVacancyFromPage();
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

  const handleGenerateCoverLetter = async () => {
    // Whatever is in state wins, edits included; falling back to a fresh parse
    // only when there is nothing there saves a mandatory trip through Show info.
    const target = vacancy ?? readVacancyFromPage();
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
      onClose={() => setIsOpen(false)}
      onGenerateCoverLetter={() => void handleGenerateCoverLetter()}
      onLogApplication={() => showInfo('Application logging is not wired up yet.')}
      onShowInfo={handleShowInfo}
      onHideInfo={handleHideInfo}
      onEditVacancy={() => setEditingVacancy(true)}
      onSaveVacancy={handleSaveVacancy}
      onCancelVacancyEdit={() => setEditingVacancy(false)}
      onEditCoverLetter={() => setEditingCoverLetter(true)}
      onSaveCoverLetter={handleSaveCoverLetter}
      // Unmounting the editor discards its draft; `coverLetter` was never
      // touched, so the last saved text is what comes back.
      onCancelCoverLetterEdit={() => setEditingCoverLetter(false)}
    />
  );
}

function describeError(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
