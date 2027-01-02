import { tr, trn } from '../i18n';
import { Star } from 'lucide-react';
import type { KeyboardEvent } from 'react';

export const ratingText = (rating: number | null | undefined): string =>
  rating ? trn(rating, '{rating} étoile sur 5', '{rating} étoiles sur 5', { rating }) : tr('Pas de note');

interface StarRatingProps {
  value: number | null;
  onChange: (rating: number | null) => void;
  label: string;
  tabIndex?: number;
  size?: 'sm' | 'md';
}

/** Five stars. Mouse: a click on the current rating removes it. Keyboard: arrows or 0 to 5. */
export function StarRating({ value, onChange, label, tabIndex = 0, size = 'sm' }: StarRatingProps) {
  const current = value ?? 0;
  const set = (next: number) => {
    const rating = Math.max(0, Math.min(5, next));
    if (rating !== current) onChange(rating || null);
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.ctrlKey || event.altKey || event.metaKey) return;
    if (/^[0-5]$/.test(event.key)) set(Number(event.key));
    else if (event.key === 'ArrowRight') set(current + 1);
    else if (event.key === 'ArrowLeft') set(current - 1);
    else if (event.key === 'Delete') set(0);
    else return;
    event.preventDefault();
    event.stopPropagation();
  };
  const star = size === 'sm' ? 'w-3.5 h-3.5' : 'w-5 h-5';
  return (
    <span
      role="slider" aria-label={label} aria-valuemin={0} aria-valuemax={5} aria-valuenow={current} aria-valuetext={ratingText(value)}
      tabIndex={tabIndex} onKeyDown={onKeyDown} onDoubleClick={(e) => e.stopPropagation()}
      className="inline-flex items-center align-middle rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
    >
      {[1, 2, 3, 4, 5].map((n) => (
        <span
          key={n} data-star={n} title={n === current ? tr('Retirer la note') : ratingText(n)}
          onClick={(e) => {
            e.stopPropagation();
            set(n === current ? 0 : n);
          }}
          className={`cursor-pointer p-px ${n <= current ? 'text-amber-500 dark:text-amber-400' : 'text-slate-400 dark:text-slate-500 hover:text-amber-500'}`}
        >
          <Star className={`${star} ${n <= current ? 'fill-current' : ''}`} aria-hidden="true" />
        </span>
      ))}
    </span>
  );
}
