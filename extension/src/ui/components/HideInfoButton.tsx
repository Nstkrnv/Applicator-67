interface HideInfoButtonProps {
  onClick: () => void;
  disabled?: boolean;
}

export default function HideInfoButton({ onClick, disabled = false }: HideInfoButtonProps) {
  return (
    <button
      type="button"
      className="jaa-button jaa-button--ghost"
      onClick={onClick}
      disabled={disabled}
    >
      Hide
    </button>
  );
}
