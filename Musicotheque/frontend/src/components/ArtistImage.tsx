import { tr } from '../i18n';
import { useEffect, useState } from 'react';
import { Mic2 } from 'lucide-react';
import { api } from '../services/api';

interface ArtistImageProps {
  artistId: number;
  name: string;
  /** Changes when the image must be read again. */
  version?: number;
  onSource?: (source: string | null) => void;
}

/** Local artist image: the user's own, an artist file, or a representative album; otherwise a placeholder. */
export function ArtistImage({ artistId, name, version = 0, onSource }: ArtistImageProps) {
  const [url, setUrl] = useState<string | null>(null);

  useEffect(() => {
    let objectUrl: string | null = null;
    let cancelled = false;
    setUrl(null);
    onSource?.(null);
    api
      .getArtistImage(artistId)
      .then((image) => {
        if (cancelled || !image) return;
        objectUrl = URL.createObjectURL(image.blob);
        setUrl(objectUrl);
        onSource?.(image.source);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [artistId, version, onSource]);

  return url ? (
    <img src={url} alt={tr('Image de {name}', { name })} className="w-16 h-16 rounded-full object-cover shrink-0 bg-slate-200 dark:bg-slate-800" />
  ) : (
    <div className="w-16 h-16 rounded-full bg-slate-100 dark:bg-slate-800 flex items-center justify-center shrink-0" aria-hidden="true">
      <Mic2 className="w-6 h-6 text-teal-600 dark:text-teal-400" />
    </div>
  );
}
