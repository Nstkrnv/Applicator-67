interface EditCoverLetterButtonProps {
  onClick: () => void;
  disabled?: boolean;
}

export default function EditCoverLetterButton({
  onClick,
  disabled = false,
}: EditCoverLetterButtonProps) {
  return (
    <button
      type="button"
      className="jaa-button jaa-button--link"
      onClick={onClick}
      disabled={disabled}
    >
      Edit
    </button>
  );
}
