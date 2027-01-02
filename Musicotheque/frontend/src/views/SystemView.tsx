import { tr, trServer } from '../i18n';
import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Copy, ExternalLink, Info, RefreshCw, ShieldCheck, TriangleAlert } from 'lucide-react';
import { api } from '../services/api';
import type { SystemInfo } from '../types/musicotheque';
import { formatDateTime } from '../utils/format';
import { formatReleaseDate, installCommand, summarizeUpdateCheck, type UpdateTone } from '../utils/system';

interface SystemViewProps {
  onNotify: (tone: 'success' | 'warning' | 'error' | 'info', title: string, detail?: string) => void;
}

const CARD = 'rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5';

const TONE_CLASSES: Record<UpdateTone, string> = {
  success:
    'border-emerald-300 dark:border-emerald-800/70 bg-emerald-50 dark:bg-emerald-500/10 text-emerald-800 dark:text-emerald-300',
  info: 'border-teal-300 dark:border-teal-800/70 bg-teal-50 dark:bg-teal-500/10 text-teal-800 dark:text-teal-300',
  warning:
    'border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-500/10 text-amber-800 dark:text-amber-300',
  neutral:
    'border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/40 text-slate-600 dark:text-slate-300',
};

function InfoRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="grid grid-cols-[11rem_1fr] gap-3 py-2 text-xs">
      <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
      <dd className={`text-slate-800 dark:text-slate-200 break-all ${mono ? 'font-mono-tabular' : ''}`}>{value}</dd>
    </div>
  );
}

export function SystemView({ onNotify }: SystemViewProps) {
  const [info, setInfo] = useState<SystemInfo | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  const load = useCallback(async () => {
    try {
      setInfo(await api.getSystemInfo());
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCheck = async () => {
    setChecking(true);
    try {
      const result = await api.checkForUpdates();
      setInfo((prev) => (prev ? { ...prev, update_check: result } : prev));
      const summary = summarizeUpdateCheck(result);
      onNotify(summary.tone === 'warning' ? 'warning' : summary.tone === 'info' ? 'info' : 'success', summary.title);
    } catch (err) {
      onNotify('error', tr('Vérification impossible'), err instanceof Error ? err.message : String(err));
    } finally {
      setChecking(false);
    }
  };

  const handleCopy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      onNotify('success', tr('Commande copiée'));
    } catch {
      onNotify('warning', tr('Copie impossible'), tr('Sélectionnez la commande et copiez-la manuellement.'));
    }
  };

  if (loadError) {
    return (
      <div className="max-w-3xl rounded-lg border border-red-300 dark:border-red-800/70 bg-red-50 dark:bg-red-500/10 p-4 text-sm text-red-700 dark:text-red-300">{tr('Impossible de lire les informations système : {loadError}', { loadError })}</div>
    );
  }
  if (!info) {
    return <p className="text-sm text-slate-500 dark:text-slate-400">{tr('Chargement…')}</p>;
  }

  const check = info.update_check;
  const summary = summarizeUpdateCheck(check);
  const SummaryIcon = summary.tone === 'success' ? CheckCircle2 : summary.tone === 'warning' ? TriangleAlert : Info;
  const command = installCommand(check?.deb_asset);

  return (
    <div className="space-y-8 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Système')}</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">{tr('Version installée, informations techniques et mises à jour.')}</p>
      </div>

      {/* Installed version */}
      <section className={`${CARD} space-y-4`}>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Version installée')}</h2>
          <span className="rounded-full bg-teal-600/10 dark:bg-teal-400/10 px-3 py-1 text-sm font-semibold text-teal-700 dark:text-teal-300">
            {info.app_name} {info.version}
          </span>
        </div>
        <dl className="divide-y divide-slate-100 dark:divide-slate-800/60">
          <InfoRow label={tr('Version')} value={info.version} mono />
          <InfoRow label={tr('Date de sortie')} value={formatReleaseDate(info.release_date)} />
          <InfoRow label={tr('Installation')} value={trServer(info.installation.label)} />
          <InfoRow label={tr('Emplacement du programme')} value={info.installation.path} mono />
          <InfoRow label={tr('Système')} value={info.os} />
          <InfoRow label="Python" value={info.python_version} mono />
          <InfoRow label={tr('Moteur audio')} value={info.audio_engine} mono />
          <InfoRow label={tr('Configuration')} value={info.config_file} mono />
          <InfoRow label={tr('Base de données')} value={info.database} mono />
        </dl>
      </section>

      {/* Updates */}
      <section className={`${CARD} space-y-4`}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Mises à jour')}</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tr('Dernière vérification :')}{' '}<span className="font-medium text-slate-700 dark:text-slate-300">
                {check ? formatDateTime(check.checked_at) : tr('jamais')}
              </span>
              {check?.status === 'error' && check.last_success_at && (
                <>{tr('· dernière vérification réussie : {last_success_at}', { last_success_at: formatDateTime(check.last_success_at) })}</>
              )}
            </p>
          </div>
          <button
            type="button"
            onClick={handleCheck}
            disabled={checking}
            className="inline-flex items-center gap-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 px-3.5 py-2 text-xs font-semibold text-white"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${checking ? 'animate-spin' : ''}`} />
            {checking ? tr('Vérification…') : tr('Vérifier les mises à jour')}
          </button>
        </div>

        <div className={`flex items-start gap-3 rounded-lg border p-4 text-xs ${TONE_CLASSES[summary.tone]}`}>
          <SummaryIcon className="w-4 h-4 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-semibold">{summary.title}</p>
            <p className="leading-relaxed">{summary.detail}</p>
          </div>
        </div>

        {check?.status === 'update_available' && (
          <div className="space-y-3 text-xs text-slate-600 dark:text-slate-300">
            <a
              href={check.release_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 font-medium text-teal-600 dark:text-teal-400 hover:underline"
            >
              <ExternalLink className="w-3.5 h-3.5" />{tr('Voir la version {latest_version} et télécharger le paquet', { latest_version: check.latest_version })}</a>
            {info.installation.type === 'debian' ? (
              <div className="space-y-1.5">
                <p>{tr('Après le téléchargement, installez-la depuis le dossier du fichier :')}</p>
                <div className="flex items-center gap-2">
                  <code className="flex-1 rounded-md bg-slate-100 dark:bg-[#181C25] px-3 py-2 font-mono-tabular select-all">
                    {command}
                  </code>
                  <button
                    type="button"
                    onClick={() => void handleCopy(command)}
                    title={tr('Copier la commande')}
                    className="rounded-md border border-slate-300 dark:border-slate-700 p-2 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >
                    <Copy className="w-3.5 h-3.5" />
                  </button>
                </div>
                <p className="text-slate-500 dark:text-slate-400">{tr('Vos données (base, réglages, playlists, historique) sont conservées.')}</p>
              </div>
            ) : (
              <p>{tr('Copie de développement :')}{' '}<code className="font-mono-tabular">{info.installation.update_hint}</code>
              </p>
            )}
          </div>
        )}

        <p className="flex items-start gap-2 text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">
          <ShieldCheck className="w-3.5 h-3.5 shrink-0 mt-0.5" />{tr('Musicotekor fonctionne hors ligne : la vérification n\'a lieu que lorsque vous cliquez sur le bouton. Elle consulte la page publique des versions sur GitHub, sans envoyer de donnée personnelle. Rien n\'est téléchargé ni installé automatiquement.')}</p>
      </section>
    </div>
  );
}
