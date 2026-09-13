interface GenerateCoverLetterButtonProps {
  /** Shows or hides the language buttons; it no longer generates by itself. */
  onClick: () => void;
  disabled?: boolean;
  isLoading?: boolean;
  /** Whether the language buttons below are currently showing. */
  isExpanded?: boolean;
}

export default function GenerateCoverLetterButton({
  onClick,
  disabled = false,
  isLoading = false,
  isExpanded = false,
}: GenerateCoverLetterButtonProps) {
  return (
    <button
      type="button"
      className="jaa-button jaa-button--primary"
      onClick={onClick}
      // The button is the loading indicator, so it also has to be the guard
      // against a second request overtaking the first.
      disabled={disabled || isLoading}
      aria-busy={isLoading}
      aria-expanded={isExpanded}
    >
      {isLoading ? 'Generating...' : 'Generate cover letter'}
      {/* Hidden from the accessible name: aria-expanded already says it. */}
      {!isLoading && (
        <span className="jaa-button__caret" aria-hidden="true">
          {isExpanded ? ' ▴' : ' ▾'}
        </span>
      )}
    </button>
  );
}
