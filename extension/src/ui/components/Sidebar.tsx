import type { Vacancy } from '../../models/Vacancy';
import CoverLetterEditor from './CoverLetterEditor';
import CoverLetterLocaleButtons from './CoverLetterLocaleButtons';
import CoverLetterView from './CoverLetterView';
import GenerateCoverLetterButton from './GenerateCoverLetterButton';
import HideInfoButton from './HideInfoButton';
import LogApplicationButton from './LogApplicationButton';
import ShowInfoButton from './ShowInfoButton';
import VacancyEditor from './VacancyEditor';
import VacancyInfo from './VacancyInfo';

/**
 * A one-line message under the actions. `tone` only affects colour: a failed
 * backend call reads as an aside when it is set in the same muted grey as
 * "Vacancy details updated."
 */
export interface PanelStatus {
  text: string;
  tone: 'info' | 'error';
}

interface SidebarProps {
  vacancy: Vacancy | null;
  isVacancyVisible: boolean;
  isEditingVacancy: boolean;
  status: PanelStatus | null;
  coverLetter: string | null;
  isGeneratingCoverLetter: boolean;
  isEditingCoverLetter: boolean;
  isResolvingVacancy: boolean;
  isLoggingApplication: boolean;
  /** What the backend offers; `null` until it has been asked. */
  coverLetterLocales: string[] | null;
  isLocalePickerOpen: boolean;
  isLoadingCoverLetterLocales: boolean;
  onClose: () => void;
  onToggleCoverLetterLocales: () => void;
  onGenerateCoverLetter: (locale: string) => void;
  onLogApplication: () => void;
  onShowInfo: () => void;
  onHideInfo: () => void;
  onEditVacancy: () => void;
  onSaveVacancy: (vacancy: Vacancy) => void;
  onCancelVacancyEdit: () => void;
  onEditCoverLetter: () => void;
  onSaveCoverLetter: (coverLetter: string) => void;
  onCancelCoverLetterEdit: () => void;
  onCopyCoverLetter: () => void;
  onDownloadCoverLetterPdf: () => void;
  /** The PDF is on its way to the backend; the button is disabled meanwhile. */
  isSavingCoverLetterPdf: boolean;
}

export default function Sidebar({
  vacancy,
  isVacancyVisible,
  isEditingVacancy,
  status,
  coverLetter,
  isGeneratingCoverLetter,
  isEditingCoverLetter,
  isResolvingVacancy,
  isLoggingApplication,
  coverLetterLocales,
  isLocalePickerOpen,
  isLoadingCoverLetterLocales,
  onClose,
  onToggleCoverLetterLocales,
  onGenerateCoverLetter,
  onLogApplication,
  onShowInfo,
  onHideInfo,
  onEditVacancy,
  onSaveVacancy,
  onCancelVacancyEdit,
  onEditCoverLetter,
  onSaveCoverLetter,
  onCancelCoverLetterEdit,
  onCopyCoverLetter,
  onDownloadCoverLetterPdf,
  isSavingCoverLetterPdf,
}: SidebarProps) {
  const showsVacancy = isVacancyVisible && vacancy !== null;

  return (
    <aside className="jaa-panel" aria-label="Job Application Assistant">
      <header className="jaa-panel__header">
        <h1 className="jaa-panel__title">Job Application Assistant</h1>
        <button
          type="button"
          className="jaa-panel__close"
          onClick={onClose}
          aria-label="Close panel"
        >
          &times;
        </button>
      </header>

      <div className="jaa-panel__actions">
        {/* Generating needs a language, so the button opens the choice rather
            than making it. The languages themselves come from the backend. */}
        <GenerateCoverLetterButton
          onClick={onToggleCoverLetterLocales}
          isExpanded={isLocalePickerOpen}
          isLoading={isGeneratingCoverLetter}
        />

        {isLocalePickerOpen && isLoadingCoverLetterLocales && (
          <p className="jaa-locales__note" role="status">
            Finding languages...
          </p>
        )}

        {isLocalePickerOpen && coverLetterLocales !== null && (
          <CoverLetterLocaleButtons
            locales={coverLetterLocales}
            onSelect={onGenerateCoverLetter}
            disabled={isGeneratingCoverLetter}
          />
        )}

        <LogApplicationButton onClick={onLogApplication} isLoading={isLoggingApplication} />

        <div className="jaa-actions-row">
          {/* A second parse while the fallback is in flight would race it. */}
          <ShowInfoButton onClick={onShowInfo} disabled={isResolvingVacancy} />
          <HideInfoButton onClick={onHideInfo} disabled={!isVacancyVisible} />
        </div>
      </div>

      {status !== null && (
        <p
          className={`jaa-panel__status jaa-panel__status--${status.tone}`}
          role={status.tone === 'error' ? 'alert' : 'status'}
        >
          {status.text}
        </p>
      )}

      {coverLetter !== null &&
        (isEditingCoverLetter ? (
          <CoverLetterEditor
            coverLetter={coverLetter}
            onSave={onSaveCoverLetter}
            onCancel={onCancelCoverLetterEdit}
          />
        ) : (
          <CoverLetterView
            coverLetter={coverLetter}
            onCopy={onCopyCoverLetter}
            onDownloadPdf={onDownloadCoverLetterPdf}
            isSavingPdf={isSavingCoverLetterPdf}
            onEdit={onEditCoverLetter}
          />
        ))}

      {showsVacancy &&
        (isEditingVacancy ? (
          <VacancyEditor
            vacancy={vacancy}
            onSave={onSaveVacancy}
            onCancel={onCancelVacancyEdit}
          />
        ) : (
          <VacancyInfo vacancy={vacancy} onEdit={onEditVacancy} />
        ))}
    </aside>
  );
}
