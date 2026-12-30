import { useState } from 'react';
import { Disc3, Mic2, Music2 } from 'lucide-react';
import type { CultureMedia } from '../../types/culture';

interface CultureMediaFrameProps {
  media: CultureMedia | null | undefined;
  title: string;
  kind?: 'artist' | 'album' | 'song' | 'timeline';
  sizeClass?: string;
  allowExternalImages: boolean;
}

const PALETTE = [
  'from-teal-700 to-slate-800',
  'from-slate-700 to-slate-900',
  'from-cyan-800 to-slate-900',
  'from-emerald-800 to-slate-900',
  'from-amber-800 to-stone-900',
  'from-rose-900 to-slate-900',
];

function pickPalette(seed: string): string {
  let hash = 0;
  for (let i = 0; i < seed.length; i++) {
    hash = (hash * 31 + seed.charCodeAt(i)) | 0;
  }
  return PALETTE[Math.abs(hash) % PALETTE.length];
}

function getInitials(title: string): string {
  const parts = title
    .trim()
    .split(/\s+/)
    .filter(Boolean);
  if (parts.length === 0) return '?';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[1][0]).toUpperCase();
}

export function CultureMediaFrame({
  media,
  title,
  kind = 'artist',
  sizeClass = 'w-16 h-16',
  allowExternalImages,
}: CultureMediaFrameProps) {
  const [failed, setFailed] = useState(false);

  const safeUrl =
    allowExternalImages &&
    media &&
    media.reusable_offline &&
    typeof media.thumbnail_url === 'string' &&
    /^https:\/\//i.test(media.thumbnail_url)
      ? media.thumbnail_url
      : null;

  const showImg = Boolean(safeUrl && !failed);
  const gradient = pickPalette(title);
  const Icon = kind === 'artist' ? Mic2 : kind === 'album' ? Disc3 : Music2;

  return (
    <div
      className={`${sizeClass} shrink-0 rounded-lg overflow-hidden bg-gradient-to-br ${gradient} flex items-center justify-center relative select-none`}
      title={media?.attribution ? `${title} — ${media.attribution}${media.license ? ` (${media.license})` : ''}` : title}
    >
      {showImg ? (
        <img
          src={safeUrl!}
          alt={media?.alt || title}
          loading="lazy"
          referrerPolicy="no-referrer"
          onError={() => setFailed(true)}
          className="w-full h-full object-cover"
        />
      ) : (
        <div className="flex flex-col items-center justify-center text-white/85 gap-0.5">
          <Icon className="w-5 h-5 opacity-80" strokeWidth={1.7} />
          <span className="text-[11px] font-semibold tracking-wider opacity-90">{getInitials(title)}</span>
        </div>
      )}
    </div>
  );
}
