import EditCoverLetterButton from './EditCoverLetterButton';

interface CoverLetterViewProps {
  coverLetter: string;
  onEdit: () => void;
}

/**
 * The cover letter, shown above the vacancy details: it is what the user came
 * for, and a long description would otherwise push it off screen. The text may
 * be the model's or the user's -- once saved, an edit is indistinguishable, and
 * every later step reads this same value.
 */
export default function CoverLetterView({ coverLetter, onEdit }: CoverLetterViewProps) {
  return (
    <section className="jaa-cover-letter" aria-label="Cover letter">
      <div className="jaa-cover-letter__header">
        <h2 className="jaa-cover-letter__heading">Cover letter</h2>
        <EditCoverLetterButton onClick={onEdit} />
      </div>
      {/* pre-wrap, so paragraph breaks survive -- the model's and the user's. */}
      <p className="jaa-cover-letter__text">{coverLetter}</p>
    </section>
  );
}
