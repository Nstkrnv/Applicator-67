interface EditVacancyButtonProps {
  onClick: () => void;
  disabled?: boolean;
}

export default function EditVacancyButton({ onClick, disabled = false }: EditVacancyButtonProps) {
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
