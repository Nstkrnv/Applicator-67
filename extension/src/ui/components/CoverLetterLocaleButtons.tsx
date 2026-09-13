interface CoverLetterLocaleButtonsProps {
  /**
   * The locales the backend offers, exactly as it spelled them. This component
   * knows nothing about any of them: the label is the name upper-cased, and the
   * name goes back untouched. A language is added by adding a prompt file to
   * `config/`, and nothing here changes.
   */
  locales: string[];
  onSelect: (locale: string) => void;
  disabled?: boolean;
}

export default function CoverLetterLocaleButtons({
  locales,
  onSelect,
  disabled = false,
}: CoverLetterLocaleButtonsProps) {
  return (
    <div className="jaa-locales" role="group" aria-label="Cover letter language">
      {locales.map((locale) => (
        <button
          key={locale}
          type="button"
          className="jaa-button jaa-button--secondary jaa-locales__button"
          onClick={() => onSelect(locale)}
          disabled={disabled}
        >
          {locale.toUpperCase()}
        </button>
      ))}
    </div>
  );
}
