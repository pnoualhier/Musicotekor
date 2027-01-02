import { tr, locale, trServer } from '../i18n';
import { useEffect, useRef, useState } from 'react';
import { RotateCcw, Save, Trash2 } from 'lucide-react';
import { api, ApiError } from '../services/api';
import type { EqualizerState } from '../types/musicotheque';
import { formatDb } from '../utils/audio';
import { Dialog } from './Dialog';

/** Dragging a slider sends one request per pause, not one per pixel (FFplay restarts its stream each time). */
const SEND_DELAY_MS = 180;

export const frequencyLabel = (hz: number): string => (hz >= 1000 ? `${hz / 1000} kHz` : `${Math.round(hz)} Hz`);

const button =
  'inline-flex items-center gap-1.5 rounded-md border border-slate-300 dark:border-slate-700 px-2.5 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40';

function Curve({ bands, limit }: { bands: number[]; limit: number }) {
  const points = bands.map((gain, i) => `${i * 10 + 5},${20 - (gain / limit) * 18}`).join(' ');
  return (
    <svg viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true" className="w-full h-14">
      <line x1="0" x2="100" y1="20" y2="20" className="stroke-slate-300 dark:stroke-slate-700" strokeWidth="0.4" />
      <polyline points={points} fill="none" strokeWidth="2" vectorEffect="non-scaling-stroke" className="stroke-teal-600 dark:stroke-teal-400" />
    </svg>
  );
}

export function EqualizerDialog({ onClose }: { onClose: () => void }) {
  const [state, setState] = useState<EqualizerState | null>(null);
  const [bands, setBands] = useState<number[]>([]);
  const [name, setName] = useState('');
  const [confirmReplace, setConfirmReplace] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState('');
  const pending = useRef<{ timer: number; bands: number[] } | null>(null);

  const accept = (next: EqualizerState) => {
    setState(next);
    setBands(next.bands);
    setError(null);
  };
  const run = async (action: Promise<EqualizerState>, done = '') => {
    try {
      accept(await action);
      setMessage(done);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : tr('Réglage refusé.'));
      return false;
    }
  };

  useEffect(() => {
    void run(api.getEqualizer());
    return () => {
      // Closed while dragging: the last position is still saved.
      if (!pending.current) return;
      window.clearTimeout(pending.current.timer);
      void api.updateEqualizer({ bands: pending.current.bands }).catch(() => undefined);
    };
  }, []);

  const cancelPending = () => {
    if (pending.current) window.clearTimeout(pending.current.timer);
    pending.current = null;
  };

  const moveBand = (index: number, gain: number) => {
    const next = bands.map((g, i) => (i === index ? gain : g));
    setBands(next);
    setMessage('');
    cancelPending();
    const timer = window.setTimeout(() => {
      pending.current = null;
      api.updateEqualizer({ bands: next }).then(
        // Keep the slider where it is now: it may have moved again meanwhile.
        (answer) => { setState(answer); setError(null); },
        (err) => setError(err instanceof Error ? err.message : tr('Réglage refusé.')),
      );
    }, SEND_DELAY_MS);
    pending.current = { timer, bands: next };
  };

  const toggle = async (enabled: boolean) => {
    const before = state;
    setState((prev) => prev && { ...prev, enabled }); // shown at once, undone if refused
    if (!(await run(api.updateEqualizer({ enabled })))) setState(before);
  };

  const choose = (profile: string) => {
    cancelPending();
    void run(api.updateEqualizer({ profile }));
  };

  const save = async (replace: boolean) => {
    cancelPending();
    try {
      accept(await api.saveEqualizerProfile(name, bands, replace));
      setMessage(tr('Profil « {v} » enregistré.', { v: name.trim() }));
      setName('');
      setConfirmReplace(false);
    } catch (err) {
      setConfirmReplace(err instanceof ApiError && err.status === 409 && err.detail.includes('existe déjà'));
      setError(err instanceof Error ? err.message : tr('Profil non enregistré.'));
    }
  };

  const current = state?.profiles.find((p) => p.id === state.profile) ?? null;
  const usable = Boolean(state?.supported && state.enabled);

  return (
    <Dialog title={tr('Égaliseur')} subtitle={tr('Vos fichiers ne sont pas modifiés : seul le son joué change.')} onClose={onClose} widthClass="max-w-2xl">
      <div className="p-5 space-y-4 text-xs text-slate-700 dark:text-slate-300">
        {state && !state.supported && (
          <p role="status" className="rounded-md border border-amber-300 dark:border-amber-800 bg-amber-50 dark:bg-amber-500/10 px-3 py-2 text-amber-900 dark:text-amber-200">{tr('Le moteur audio actif ({engine}) ne permet pas l’égaliseur. VLC, mpv et FFplay le permettent : changez de moteur dans Paramètres.', { engine: state.engine })}</p>
        )}
        {state && (
          <>
            <div className="flex flex-wrap items-center gap-3">
              <label className="inline-flex items-center gap-2 font-medium">
                <input
                  type="checkbox" className="accent-teal-600" checked={state.enabled} disabled={!state.supported} data-autofocus
                  onChange={(e) => void toggle(e.target.checked)}
                />{tr('Activer l’égaliseur')}</label>
              <label className="inline-flex items-center gap-2">{tr('Profil')}<select
                  aria-label={tr('Profil')} value={state.profile ?? ''} disabled={!usable} onChange={(e) => choose(e.target.value)}
                  className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1 disabled:opacity-50"
                >
                  {state.profile === null && <option value="" disabled>{tr('Réglage libre')}</option>}
                  {[true, false].map((builtin) => {
                    const group = state.profiles.filter((p) => p.builtin === builtin);
                    return group.length > 0 && (
                      <optgroup key={String(builtin)} label={builtin ? tr('Fournis') : tr('Mes profils')}>
                        {group.map((p) => <option key={p.id} value={p.id}>{p.builtin ? trServer(p.name) : p.name}</option>)}
                      </optgroup>
                    );
                  })}
                </select>
              </label>
              <button type="button" className={button} disabled={!usable} onClick={() => choose('flat')}>
                <RotateCcw className="w-3.5 h-3.5" />{' '}{tr('Réinitialiser')}</button>
              {current && !current.builtin && (
                <button
                  type="button" className={button}
                  onClick={() => void run(api.deleteEqualizerProfile(current.name), tr('Profil « {name} » supprimé. Les curseurs n’ont pas bougé.', { name: current.name }))}
                >
                  <Trash2 className="w-3.5 h-3.5" />{' '}{tr('Supprimer ce profil')}</button>
              )}
            </div>

            <div className={usable ? '' : 'opacity-60'}>
              <Curve bands={bands} limit={state.limit_db} />
              <div role="group" aria-label={tr('Bandes de fréquences')} className="grid grid-cols-10 gap-1">
                {state.frequencies_hz.map((hz, i) => (
                  <div key={hz} className="flex flex-col items-center gap-1 min-w-0">
                    <input
                      type="range" min={-state.limit_db} max={state.limit_db} step={0.5} value={bands[i] ?? 0} disabled={!usable}
                      onChange={(e) => moveBand(i, Number(e.target.value))}
                      onDoubleClick={() => moveBand(i, 0)}
                      aria-label={frequencyLabel(hz)} aria-orientation="vertical" aria-valuetext={formatDb(bands[i] ?? 0)}
                      className="mq-eq-slider accent-teal-600"
                    />
                    <span className="tabular-nums text-[11px] whitespace-nowrap">{(bands[i] ?? 0).toLocaleString(locale(), { signDisplay: 'exceptZero' })}</span>
                    <span className="text-[10px] text-slate-500 dark:text-slate-400 whitespace-nowrap">{frequencyLabel(hz)}</span>
                  </div>
                ))}
              </div>
            </div>

            <form
              className="flex flex-wrap items-center gap-2"
              onSubmit={(e) => { e.preventDefault(); void save(confirmReplace); }}
            >
              <input
                type="text" value={name} maxLength={60} disabled={!usable} aria-label={tr('Nom du profil personnel')} placeholder={tr('Nom de mon profil')}
                onChange={(e) => { setName(e.target.value); setConfirmReplace(false); setError(null); }}
                className="w-52 rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1.5 disabled:opacity-50"
              />
              <button type="submit" className={button} disabled={!usable || !name.trim()}>
                <Save className="w-3.5 h-3.5" /> {confirmReplace ? tr('Remplacer ce profil') : tr('Enregistrer comme profil')}
              </button>
            </form>
            <p className="text-slate-500 dark:text-slate-400">{tr('Le volume moyen est compensé automatiquement. Double-cliquez sur un curseur pour le remettre à zéro.')}</p>
          </>
        )}
        {error && <p role="alert" className="text-rose-700 dark:text-rose-300">{error}</p>}
        <p role="status" className="sr-only">{message}</p>
        {message && <p aria-hidden="true" className="text-teal-700 dark:text-teal-300">{message}</p>}
      </div>
    </Dialog>
  );
}
