import { useCallback, useEffect, useMemo, useState } from 'react';
import { Smartphone, Trash2 } from 'lucide-react';
import { locale, tr, trServer } from '../i18n';
import { api } from '../services/api';
import type { PhoneAccessState } from '../types/musicotheque';
import { qrMatrix } from '../utils/qr';
import { secondaryButtonClass } from './Dialog';

const QUIET = 4;

function QrCode({ text, label }: { text: string; label: string }) {
  const rows = useMemo(() => qrMatrix(text), [text]);
  const size = rows.length + 2 * QUIET;
  const path = rows.flatMap((row, y) => row.map((dark, x) => (dark ? `M${x + QUIET} ${y + QUIET}h1v1h-1z` : ''))).join('');
  // Always black on white, in both themes: many phones do not read the opposite.
  return (
    <svg role="img" aria-label={label} viewBox={`0 0 ${size} ${size}`} shapeRendering="crispEdges" className="w-44 h-44 rounded-lg shrink-0">
      <path fill="#fff" d={`M0 0h${size}v${size}H0z`} />
      <path fill="#000" d={path} />
    </svg>
  );
}

/** Settings of the computer: open the access, pair a phone, take its access back. */
export function PhoneAccess({ onError }: { onError: (detail: string) => void }) {
  const [state, setState] = useState<PhoneAccessState | null>(null);
  const [busy, setBusy] = useState(false);

  const apply = useCallback(
    async (action: () => Promise<PhoneAccessState>) => {
      setBusy(true);
      try {
        setState(await action());
      } catch (err) {
        onError(err instanceof Error ? err.message : tr('Enregistrement impossible.'));
      } finally {
        setBusy(false);
      }
    },
    [onError]
  );

  useEffect(() => void api.getPhoneAccess().then(setState).catch(() => undefined), []);
  const code = state?.code?.value ?? null;
  useEffect(() => {
    if (!code) return undefined; // followed only while a phone is expected
    const timer = window.setInterval(() => void api.getPhoneAccess().then(setState).catch(() => undefined), 1500);
    return () => window.clearInterval(timer);
  }, [code]);

  if (!state) return <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Chargement…')}</p>;
  const url = state.urls[0];
  return (
    <div className="space-y-4 text-xs text-slate-700 dark:text-slate-300">
      <label className="flex items-start gap-2.5 cursor-pointer">
        <input
          type="checkbox" className="mt-0.5 accent-teal-600" checked={state.enabled} disabled={busy}
          onChange={(e) => void apply(() => api.setPhoneAccess(e.target.checked))}
        />
        <span>
          <span className="font-medium text-slate-900 dark:text-slate-100">{tr('Autoriser les téléphones de mon réseau')}</span>
          <span className="block mt-0.5 text-slate-500 dark:text-slate-400">
            {tr('Un téléphone associé peut parcourir, écouter, noter et gérer la file. Il ne peut ni modifier vos fichiers, ni changer les réglages. Les échanges ne sont pas chiffrés : à désactiver sur un réseau public.')}
          </span>
        </span>
      </label>

      {state.error && <p role="alert" className="text-rose-700 dark:text-rose-300">{trServer(state.error)}</p>}

      {state.running && !url && <p role="alert">{tr('Cet ordinateur n’est relié à aucun réseau local.')}</p>}
      {state.running && url && (
        code && state.code ? (
          <div className="flex flex-wrap items-center gap-5 rounded-lg border border-slate-200 dark:border-slate-800 p-4">
            <QrCode text={`${url}/#code=${code}`} label={tr('QR code à scanner avec le téléphone')} />
            <div className="space-y-2 min-w-0">
              <p>{tr('Scannez ce QR code avec l’appareil photo du téléphone, relié au même réseau Wi-Fi.')}</p>
              <p>{tr('Ou ouvrez cette adresse, puis saisissez le code :')}</p>
              <p className="font-mono-tabular text-sm text-slate-900 dark:text-slate-100 select-text break-all">{url}</p>
              <p className="font-mono-tabular text-2xl font-bold tracking-widest text-slate-900 dark:text-slate-100 select-text">{`${code.slice(0, 3)} ${code.slice(3)}`}</p>
              <p className="text-slate-500 dark:text-slate-400">
                {tr('Valable encore {minutes} min, pour un seul téléphone.', { minutes: Math.ceil(state.code.expires_in / 60) })}
              </p>
              <button type="button" className={secondaryButtonClass} onClick={() => void apply(api.cancelPhoneCode)}>{tr('Annuler')}</button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" className={secondaryButtonClass} disabled={busy} onClick={() => void apply(api.newPhoneCode)}>
              <Smartphone className="w-3.5 h-3.5" />{' '}{tr('Associer un téléphone')}
            </button>
            <span>{tr('Adresse :')}{' '}<span className="font-mono-tabular select-text">{url}</span></span>
          </div>
        )
      )}

      {state.devices.length > 0 && (
        <div className="space-y-1.5">
          <h3 className="font-semibold text-slate-900 dark:text-slate-100">{tr('Téléphones associés')}</h3>
          <ul className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {state.devices.map((device) => (
              <li key={device.id} className="flex items-center justify-between gap-3 py-1.5">
                <span className="min-w-0">
                  <span className="block truncate text-slate-900 dark:text-slate-100">{device.name}</span>
                  <span className="text-slate-500 dark:text-slate-400">
                    {device.connected
                      ? tr('Connecté')
                      : tr('Vu le {date}', { date: new Date(device.last_seen * 1000).toLocaleString(locale(), { dateStyle: 'medium', timeStyle: 'short' }) })}
                  </span>
                </span>
                <button
                  type="button" aria-label={tr('Retirer {name}', { name: device.name })} disabled={busy}
                  onClick={() => void apply(() => api.forgetPhone(device.id))} className={secondaryButtonClass}
                >
                  <Trash2 className="w-3.5 h-3.5" />{' '}{tr('Retirer')}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
