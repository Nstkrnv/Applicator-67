interface ShowInfoButtonProps {
  onClick: () => void;
  disabled?: boolean;
}

export default function ShowInfoButton({ onClick, disabled = false }: ShowInfoButtonProps) {
  return (
    <button
      type="button"
      className="jaa-button jaa-button--secondary"
      onClick={onClick}
      disabled={disabled}
    >
      Show info
    </button>
  );
}
