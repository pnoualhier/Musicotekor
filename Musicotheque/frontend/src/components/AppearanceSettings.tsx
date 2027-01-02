import { languageChoice, tr } from '../i18n';
import { api } from '../services/api';
import type { Appearance, AppSettings, Language } from '../types/musicotheque';
import { ALL_COLUMNS, DEFAULT_APPEARANCE, updateAppearance, useAppearance } from '../utils/appearance';
import { secondaryButtonClass } from './Dialog';

const COLUMN_LABELS: Record<(typeof ALL_COLUMNS)[number], string> = {
  artist: tr('Artiste'), album: tr('Album'), genre: tr('Genre'), year: tr('Année'), rating: tr('Note'), play_count: tr('Lectures'),
  duration_seconds: tr('Durée'), file_format: tr('Format'),
};

function Choice<K extends 'theme' | 'accent' | 'text_size' | 'density' | 'thumbnails'>(props: {
  name: K; label: string; value: Appearance[K]; options: Array<[NonNullable<Appearance[K]>, string]>; onPick: (patch: Partial<Appearance>) => void;
}) {
  return (
    <fieldset className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
      <legend className="float-left w-40 text-slate-800 dark:text-slate-200">{props.label}</legend>
      {props.options.map(([id, text]) => (
        <label key={id} className="inline-flex items-center gap-1.5 cursor-pointer">
          <input
            type="radio" name={props.name} className="accent-teal-600" checked={props.value === id}
            onChange={() => props.onPick({ [props.name]: id } as Partial<Appearance>)}
          />
          {text}
        </label>
      ))}
    </fieldset>
  );
}

export function AppearanceSettings({ onError }: { onError: (detail: string) => void }) {
  const prefs = useAppearance();
  const set = (patch: Partial<Appearance>) =>
    void updateAppearance(patch).catch((err) => onError(err instanceof Error ? err.message : tr('Enregistrement impossible.')));
  const toggleColumn = (name: string, shown: boolean) =>
    set({ columns: ALL_COLUMNS.filter((c) => (c === name ? shown : prefs.columns.includes(c))) });

  const setLanguage = (language: Language) =>
    void api
      .updateSettings({ general: { language } as AppSettings['general'] })
      // The music is played by the server: loading the interface again does not interrupt it.
      .then(() => window.location.reload())
      .catch((err) => onError(err instanceof Error ? err.message : tr('Enregistrement impossible.')));

  return (
    <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300">
      <label className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <span className="w-40 text-slate-800 dark:text-slate-200">{tr('Langue')}</span>
        {/* Each language in its own words, so that a wrong choice can always be undone. */}
        <select
          value={languageChoice()} onChange={(e) => setLanguage(e.target.value as Language)}
          className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#171B24] px-2 py-1"
        >
          <option value="fr" lang="fr">Français</option>
          <option value="en" lang="en">English</option>
          <option value="system">{tr('Comme le système')}</option>
        </select>
      </label>
      <Choice name="theme" label={tr('Thème')} value={prefs.theme ?? 'dark'} onPick={set} options={[['light', tr('Clair')], ['dark', tr('Sombre')], ['system', tr('Comme le système')]]} />
      <Choice name="accent" label={tr('Couleur')} value={prefs.accent} onPick={set} options={[['teal', tr('Turquoise')], ['blue', tr('Bleu')], ['violet', tr('Violet')]]} />
      <Choice name="text_size" label={tr('Taille de l’affichage')} value={prefs.text_size} onPick={set} options={[['normal', tr('Normale')], ['large', tr('Grande')], ['xlarge', tr('Très grande')]]} />
      <Choice name="density" label={tr('Lignes des listes')} value={prefs.density} onPick={set} options={[['normal', tr('Aérées')], ['compact', tr('Serrées')]]} />
      <Choice name="thumbnails" label={tr('Pochettes d’albums')} value={prefs.thumbnails} onPick={set} options={[['small', tr('Petites')], ['normal', tr('Moyennes')], ['large', tr('Grandes')]]} />
      <fieldset className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <legend className="float-left w-40 text-slate-800 dark:text-slate-200">{tr('Colonnes des listes')}</legend>
        {ALL_COLUMNS.map((name) => (
          <label key={name} className="inline-flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" className="accent-teal-600" checked={prefs.columns.includes(name)} onChange={(e) => toggleColumn(name, e.target.checked)} />
            {COLUMN_LABELS[name]}
          </label>
        ))}
      </fieldset>
      <label className="flex items-center gap-1.5 cursor-pointer">
        <input type="checkbox" className="accent-teal-600" checked={prefs.covers_in_lists} onChange={(e) => set({ covers_in_lists: e.target.checked })} />{tr('Montrer la pochette devant chaque titre')}</label>
      <p className="text-slate-500 dark:text-slate-400">{tr('Les colonnes qui ne tiennent pas dans une petite fenêtre restent masquées.')}</p>
      <button type="button" className={secondaryButtonClass} onClick={() => set({ ...DEFAULT_APPEARANCE, theme: 'dark' })}>{tr('Rétablir l’affichage d’origine')}</button>
    </div>
  );
}
