import { useState, type ChangeEvent, type FormEvent } from 'react';

import type { Vacancy } from '../../models/Vacancy';

/** Inputs cannot hold null, so the in-progress edit keeps every field as text. */
type VacancyDraft = Record<keyof Vacancy, string>;

interface VacancyEditorProps {
  /** Last saved values. The draft starts here, and Cancel returns to them. */
  vacancy: Vacancy;
  onSave: (vacancy: Vacancy) => void;
  onCancel: () => void;
}

export default function VacancyEditor({ vacancy, onSave, onCancel }: VacancyEditorProps) {
  // Local to the editor: nothing leaves it until Save. Cancel simply unmounts
  // the component, which discards the draft.
  const [draft, setDraft] = useState<VacancyDraft>(() => toDraft(vacancy));

  const update = (field: keyof VacancyDraft) => (
    event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>,
  ) => {
    const { value } = event.target;
    setDraft((current) => ({ ...current, [field]: value }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    onSave(fromDraft(draft, vacancy.url));
  };

  return (
    <form className="jaa-editor" aria-label="Edit vacancy" onSubmit={handleSubmit}>
      <TextField label="Company" value={draft.company} onChange={update('company')} />
      <TextField label="Role" value={draft.role} onChange={update('role')} />
      <TextField label="Location" value={draft.location} onChange={update('location')} />

      <label className="jaa-field">
        <span className="jaa-field__label">Description</span>
        <textarea
          className="jaa-field__textarea"
          value={draft.description}
          onChange={update('description')}
        />
      </label>

      <label className="jaa-field">
        <span className="jaa-field__label">Skills</span>
        <textarea
          className="jaa-field__textarea"
          value={draft.skills}
          onChange={update('skills')}
        />
      </label>

      <TextField
        label="URL"
        value={draft.url}
        onChange={update('url')}
        hint="Taken from the address bar. Correct it only if this page is not the vacancy itself."
      />

      <div className="jaa-actions-row">
        <button type="submit" className="jaa-button jaa-button--primary">
          Save
        </button>
        <button type="button" className="jaa-button jaa-button--ghost" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}

interface TextFieldProps {
  label: string;
  value: string;
  onChange: (event: ChangeEvent<HTMLInputElement>) => void;
  hint?: string;
}

function TextField({ label, value, onChange, hint }: TextFieldProps) {
  return (
    <label className="jaa-field">
      <span className="jaa-field__label">{label}</span>
      <input className="jaa-field__input" type="text" value={value} onChange={onChange} />
      {hint !== undefined && <span className="jaa-field__hint">{hint}</span>}
    </label>
  );
}

function toDraft(vacancy: Vacancy): VacancyDraft {
  return {
    company: vacancy.company ?? '',
    role: vacancy.role ?? '',
    location: vacancy.location ?? '',
    description: vacancy.description ?? '',
    skills: vacancy.skills ?? '',
    url: vacancy.url,
  };
}

function fromDraft(draft: VacancyDraft, savedUrl: string): Vacancy {
  return {
    company: trimToNull(draft.company),
    role: trimToNull(draft.role),
    location: trimToNull(draft.location),
    description: trimToNull(draft.description),
    skills: trimToNull(draft.skills),
    // url is the one field that is never null. Blanking it restores the value
    // the browser supplied rather than producing an unusable vacancy.
    url: draft.url.trim() === '' ? savedUrl : draft.url.trim(),
  };
}

function trimToNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed === '' ? null : trimmed;
}
