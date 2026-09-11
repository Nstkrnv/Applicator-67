interface CopyCoverLetterButtonProps {
  onClick: () => void;
  disabled?: boolean;
}

export default function CopyCoverLetterButton({
  onClick,
  disabled = false,
}: CopyCoverLetterButtonProps) {
  return (
    <button
      type="button"
      className="jaa-button jaa-button--link"
      onClick={onClick}
      disabled={disabled}
    >
      Copy
    </button>
  );
}
