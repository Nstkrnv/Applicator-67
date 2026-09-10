import { useState, type ChangeEvent, type FormEvent } from 'react';

interface CoverLetterEditorProps {
  /** Last saved text. The draft starts here, and Cancel returns to it. */
  coverLetter: string;
  onSave: (coverLetter: string) => void;
  onCancel: () => void;
}

/**
 * Replaces `CoverLetterView` while editing, keeping the same heading and frame
 * so the section does not appear to move.
 */
export default function CoverLetterEditor({
  coverLetter,
  onSave,
  onCancel,
}: CoverLetterEditorProps) {
  // Local to the editor: nothing leaves it until Save. Cancel simply unmounts
  // the component, which discards the draft and leaves the saved text standing.
  const [draft, setDraft] = useState(() => coverLetter);

  const isBlank = draft.trim() === '';

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (isBlank) {
      return;
    }

    onSave(draft.trim());
  };

  return (
    <form className="jaa-cover-letter" aria-label="Edit cover letter" onSubmit={handleSubmit}>
      <h2 className="jaa-cover-letter__heading">Cover letter</h2>

      <textarea
        className="jaa-field__textarea jaa-cover-letter__textarea"
        value={draft}
        onChange={(event: ChangeEvent<HTMLTextAreaElement>) => setDraft(event.target.value)}
        aria-label="Cover letter"
      />

      <div className="jaa-actions-row">
        {/* An empty letter is not a result worth keeping, and Cancel is the
            way back to the saved one. */}
        <button type="submit" className="jaa-button jaa-button--primary" disabled={isBlank}>
          Save
        </button>
        <button type="button" className="jaa-button jaa-button--ghost" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
