interface DownloadCoverLetterPdfButtonProps {
  onClick: () => void;
  disabled?: boolean;
}

export default function DownloadCoverLetterPdfButton({
  onClick,
  disabled = false,
}: DownloadCoverLetterPdfButtonProps) {
  return (
    <button
      type="button"
      className="jaa-button jaa-button--link"
      onClick={onClick}
      disabled={disabled}
    >
      PDF
    </button>
  );
}
