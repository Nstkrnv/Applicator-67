interface LogApplicationButtonProps {
  onClick: () => void;
  disabled?: boolean;
  isLoading?: boolean;
}

export default function LogApplicationButton({
  onClick,
  disabled = false,
  isLoading = false,
}: LogApplicationButtonProps) {
  return (
    <button
      type="button"
      className="jaa-button jaa-button--secondary"
      onClick={onClick}
      // The button is the loading indicator, so it also has to be the guard
      // against a second request overtaking the first -- which here would mean
      // racing the duplicate check against its own pending write.
      disabled={disabled || isLoading}
      aria-busy={isLoading}
    >
      {isLoading ? 'Logging...' : 'Log application'}
    </button>
  );
}
