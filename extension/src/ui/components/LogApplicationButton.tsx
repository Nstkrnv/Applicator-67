interface LogApplicationButtonProps {
  onClick: () => void;
  disabled?: boolean;
}

export default function LogApplicationButton({
  onClick,
  disabled = false,
}: LogApplicationButtonProps) {
  return (
    <button
      type="button"
      className="jaa-button jaa-button--secondary"
      onClick={onClick}
      disabled={disabled}
    >
      Log application
    </button>
  );
}
