import { tr } from '../i18n';
import { Download } from 'lucide-react';
import { secondaryButtonClass } from './Dialog';

/** Plain downloads from the local server; nothing is sent anywhere. */
export function ExportLinks({ href, what, disabled }: { href: (format: 'csv' | 'json') => string; what: string; disabled?: boolean }) {
  if (disabled) return null;
  return (
    <>
      {(['csv', 'json'] as const).map((format) => (
        <a key={format} href={href(format)} download className={secondaryButtonClass} aria-label={tr('Exporter {what} en {v}', { what, v: format.toUpperCase() })}>
          <Download className="w-3.5 h-3.5" aria-hidden="true" /> {format.toUpperCase()}
        </a>
      ))}
    </>
  );
}
