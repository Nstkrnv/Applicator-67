import type { Vacancy } from '../../models/Vacancy';
import EditVacancyButton from './EditVacancyButton';

interface VacancyInfoProps {
  vacancy: Vacancy;
  onEdit: () => void;
}

/**
 * Read-only view of the current vacancy. Edit lives here rather than with the
 * panel's other actions so that it cannot be shown while the vacancy is not.
 */
export default function VacancyInfo({ vacancy, onEdit }: VacancyInfoProps) {
  return (
    <section className="jaa-vacancy" aria-label="Parsed vacancy">
      <div className="jaa-vacancy__header">
        <h2 className="jaa-vacancy__heading">Parsed vacancy</h2>
        <EditVacancyButton onClick={onEdit} />
      </div>

      <dl className="jaa-vacancy__fields">
        <Field label="Company" value={vacancy.company} />
        <Field label="Role" value={vacancy.role} />
        <Field label="Location" value={vacancy.location} />
        <Field label="Description" value={vacancy.description} multiline />
        <Field label="Skills" value={vacancy.skills} multiline />

        <div className="jaa-vacancy__row">
          <dt className="jaa-vacancy__label">URL</dt>
          <dd className="jaa-vacancy__value">
            <a
              className="jaa-vacancy__link"
              href={vacancy.url}
              target="_blank"
              rel="noreferrer noopener"
            >
              {vacancy.url}
            </a>
          </dd>
        </div>
      </dl>
    </section>
  );
}

interface FieldProps {
  label: string;
  value: string | null;
  multiline?: boolean;
}

function Field({ label, value, multiline = false }: FieldProps) {
  const valueClass = multiline ? 'jaa-vacancy__value jaa-vacancy__value--long' : 'jaa-vacancy__value';

  return (
    <div className="jaa-vacancy__row">
      <dt className="jaa-vacancy__label">{label}</dt>
      <dd className={valueClass}>
        {/* A missing field is shown rather than hidden -- it is the signal that
            the heuristics need work on this site, and what to correct by hand. */}
        {value ?? <span className="jaa-vacancy__missing">Not found</span>}
      </dd>
    </div>
  );
}
