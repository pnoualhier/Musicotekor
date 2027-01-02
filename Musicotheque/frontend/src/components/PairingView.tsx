import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Smartphone } from 'lucide-react';
import { tr } from '../i18n';
import { api } from '../services/api';
import { primaryButtonClass } from './Dialog';

const defaultName = () => {
  const agent = navigator.userAgent;
  return /iPhone/.test(agent) ? 'iPhone' : /iPad/.test(agent) ? 'iPad' : /Android/.test(agent) ? 'Android' : tr('Téléphone');
};

/** First visit from a phone. The QR code brings the code along, after the « # »: it never appears in a request log. */
export function PairingView({ onPaired }: { onPaired: () => void }) {
  const scanned = useRef(/^#code=(\d{6})$/.exec(window.location.hash)?.[1] ?? null);
  const [code, setCode] = useState('');
  const [name, setName] = useState(defaultName);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pair = async (value: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.pairPhone(value, name);
      onPaired();
    } catch (err) {
      setError(err instanceof Error ? err.message : tr('Connexion impossible.'));
      setBusy(false);
    }
  };

  useEffect(() => {
    const value = scanned.current;
    if (!value) return;
    scanned.current = null; // the code works once: never sent twice
    window.history.replaceState(null, '', window.location.pathname);
    void pair(value);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const field = 'w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2.5 text-base text-slate-900 dark:text-slate-100';
  return (
    <main className="min-h-dvh flex items-center justify-center bg-[#F7F8FA] dark:bg-[#0B0D12] p-5 text-slate-900 dark:text-slate-100">
      <form
        className="w-full max-w-sm space-y-5"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          void pair(code.replace(/\s/g, ''));
        }}
      >
        <div className="space-y-2">
          <Smartphone className="w-8 h-8 text-teal-600 dark:text-teal-400" aria-hidden="true" />
          <h1 className="text-2xl font-bold tracking-tight">{tr('Associer ce téléphone')}</h1>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            {tr('Sur l’ordinateur, ouvrez Musicotekor → Paramètres → Accès depuis le téléphone, puis « Associer un téléphone ».')}
          </p>
        </div>
        <label className="block space-y-1.5 text-sm">
          <span>{tr('Code affiché sur l’ordinateur')}</span>
          <input
            value={code} onChange={(e) => setCode(e.target.value)} required inputMode="numeric" autoComplete="one-time-code"
            pattern="\s*\d{3}\s*\d{3}\s*" maxLength={9} className={`${field} text-center tracking-[0.3em] tabular-nums`}
          />
        </label>
        <label className="block space-y-1.5 text-sm">
          <span>{tr('Nom de ce téléphone')}</span>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={40} className={field} />
        </label>
        {error && <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">{error}</p>}
        <button type="submit" disabled={busy} className={`${primaryButtonClass} w-full justify-center !py-3 !text-sm`}>
          {busy ? tr('Association…') : tr('Associer')}
        </button>
      </form>
    </main>
  );
}
