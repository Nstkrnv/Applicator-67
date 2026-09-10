interface GenerateCoverLetterButtonProps {
  onClick: () => void;
  disabled?: boolean;
  isLoading?: boolean;
}

export default function GenerateCoverLetterButton({
  onClick,
  disabled = false,
  isLoading = false,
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
    >
      {isLoading ? 'Generating...' : 'Generate cover letter'}
    </button>
  );
}
