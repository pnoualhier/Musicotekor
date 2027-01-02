import { tr } from '../i18n';
import { useEffect, useState } from 'react';
import { Disc3 } from 'lucide-react';
import { getAlbumCoverUrl } from '../services/api';
import { artworkGradient, getInitials } from '../utils/format';

interface AlbumArtworkProps {
  albumId?: number | null;
  title?: string | null;
  subtitle?: string | null;
  size?: 'xs' | 'sm' | 'md' | 'lg' | 'xl';
  className?: string;
}

const SIZE_CLASSES: Record<NonNullable<AlbumArtworkProps['size']>, string> = {
  xs: 'w-9 h-9 rounded-md text-xs',
  sm: 'w-11 h-11 rounded-md text-xs',
  md: 'w-14 h-14 rounded-lg text-sm',
  lg: 'w-full aspect-square rounded-lg text-2xl',
  xl: 'w-44 h-44 rounded-xl text-4xl',
};

// Track album IDs that confirmedly have no embedded artwork in the current session
// to avoid repeated 404 requests while browsing large libraries.
const missingCoverCache = new Set<number>();

export function AlbumArtwork({ albumId, title, subtitle, size = 'sm', className = '' }: AlbumArtworkProps) {
  const coverUrl = albumId && !missingCoverCache.has(albumId) ? getAlbumCoverUrl(albumId) : null;
  const [failed, setFailed] = useState(!coverUrl);

  useEffect(() => {
    setFailed(!albumId || missingCoverCache.has(albumId));
  }, [albumId]);

  const seed = `${title || ''}-${subtitle || ''}-${albumId || 0}`;
  const [fromColor, toColor] = artworkGradient(seed);
  const initials = getInitials(title || subtitle);

  if (!coverUrl || failed) {
    return (
      <div
        className={`relative shrink-0 overflow-hidden flex items-center justify-center font-semibold text-white/90 select-none ${SIZE_CLASSES[size]} ${className}`}
        style={{ background: `linear-gradient(135deg, ${fromColor}, ${toColor})` }}
        role="img"
        aria-label={title ? tr('Pochette {title}', { title }) : tr('Sans pochette')}
      >
        {size === 'xs' || size === 'sm' || size === 'md' ? (
          <Disc3 className="w-1/2 h-1/2 opacity-80" strokeWidth={1.6} />
        ) : (
          <div className="flex flex-col items-center gap-1.5 px-3 text-center">
            <span className="tracking-tight opacity-95">{initials}</span>
            <Disc3 className="w-5 h-5 opacity-45" strokeWidth={1.5} />
          </div>
        )}
      </div>
    );
  }

  return (
    <img
      src={coverUrl}
      alt={title ? tr('Pochette de {title}', { title }) : tr('Pochette album')}
      referrerPolicy="no-referrer"
      loading="lazy"
      onError={() => {
        if (albumId) missingCoverCache.add(albumId);
        setFailed(true);
      }}
      className={`shrink-0 object-cover bg-slate-200 dark:bg-slate-800 ${SIZE_CLASSES[size]} ${className}`}
    />
  );
}
