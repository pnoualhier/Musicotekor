import { tr, locale } from '../i18n';
import type { SmartCondition, SmartOperator, SmartPlaylistSortBy, SmartRuleSet, SmartRuleItem } from '../types/discovery';

type Kind = 'text' | 'number' | 'duration' | 'rating' | 'date' | 'flag' | 'availability';

const TEXT: SmartOperator[] = ['contains', 'not_contains', 'is', 'is_not', 'starts_with', 'present', 'absent'];
const NUMBER: SmartOperator[] = ['is', 'is_not', 'gte', 'lte', 'gt', 'lt', 'between', 'present', 'absent'];
const FLAG: SmartOperator[] = ['present', 'absent'];

/** Same fields and operators as backend/discovery/smart_rules.py, which validates them. */
export const FIELDS: Record<string, { label: string; kind: Kind; ops: SmartOperator[] }> = {
  title: { label: tr('Titre'), kind: 'text', ops: ['contains', 'not_contains', 'is', 'is_not', 'starts_with'] },
  artist: { label: tr('Artiste'), kind: 'text', ops: TEXT },
  album: { label: tr('Album'), kind: 'text', ops: TEXT },
  genre: { label: tr('Genre'), kind: 'text', ops: TEXT },
  year: { label: tr('Année'), kind: 'number', ops: NUMBER },
  duration: { label: tr('Durée (min:s)'), kind: 'duration', ops: ['gte', 'lte', 'gt', 'lt', 'between'] },
  play_count: { label: tr('Nombre d’écoutes'), kind: 'number', ops: ['is', 'is_not', 'gte', 'lte', 'gt', 'lt', 'between'] },
  last_played: {
    label: tr('Dernière écoute'), kind: 'date',
    ops: ['within_days', 'older_than_days', 'before', 'after', 'between', 'present', 'absent'],
  },
  added: { label: tr('Date d’ajout'), kind: 'date', ops: ['within_days', 'older_than_days', 'before', 'after', 'between'] },
  favorite: { label: tr('Favori'), kind: 'flag', ops: FLAG },
  rating: { label: tr('Ma note'), kind: 'rating', ops: NUMBER },
  tag: { label: tr('Mes tags'), kind: 'text', ops: TEXT },
  note: { label: tr('Mon annotation'), kind: 'text', ops: ['contains', 'not_contains', 'present', 'absent'] },
  mood: { label: tr('Ambiance (tags, genre, style)'), kind: 'text', ops: ['is', 'is_not'] },
  style: { label: tr('Style (genre ou Culture)'), kind: 'text', ops: TEXT },
  lyrics: { label: tr('Paroles'), kind: 'flag', ops: FLAG },
  cover: { label: tr('Pochette'), kind: 'flag', ops: FLAG },
  replaygain: { label: 'ReplayGain', kind: 'flag', ops: FLAG },
  culture: { label: tr('Fiche Culture'), kind: 'flag', ops: FLAG },
  file_format: { label: tr('Format du fichier'), kind: 'text', ops: ['is', 'is_not'] },
  folder: { label: tr('Dossier'), kind: 'text', ops: ['contains', 'not_contains', 'starts_with'] },
  availability: { label: tr('État du fichier'), kind: 'availability', ops: ['is', 'is_not'] },
};

const OPERATORS: Record<SmartOperator, string> = {
  is: tr('est égal à'), is_not: tr('est différent de'), contains: tr('contient'), not_contains: tr('ne contient pas'),
  starts_with: tr('commence par'), gt: tr('est supérieur à'), lt: tr('est inférieur à'), gte: tr('est au moins'), lte: tr('est au plus'),
  between: tr('est entre'), present: tr('est présent'), absent: tr('est absent'), within_days: tr('depuis moins de (jours)'),
  older_than_days: tr('il y a plus de (jours)'), before: tr('avant le'), after: tr('après le'),
};

export function operatorLabel(field: string, op: SmartOperator): string {
  if (field === 'favorite') return op === 'present' ? tr('oui') : tr('non');
  if (field === 'last_played' && op === 'absent') return tr('jamais');
  if (field === 'last_played' && op === 'present') return tr('au moins une');
  return OPERATORS[op];
}

export const AVAILABILITY: Record<string, string> = {
  present: tr('présent'), missing: tr('absent'), disconnected: tr('disque débranché'), inaccessible: tr('inaccessible'),
};

export const SORTS: Record<SmartPlaylistSortBy, { label: string; asc: string; desc: string }> = {
  title: { label: tr('Titre'), asc: tr('De A à Z'), desc: tr('De Z à A') },
  artist: { label: tr('Artiste'), asc: tr('De A à Z'), desc: tr('De Z à A') },
  album: { label: tr('Album, puis piste'), asc: tr('De A à Z'), desc: tr('De Z à A') },
  year: { label: tr('Année'), asc: tr('Plus anciens d’abord'), desc: tr('Plus récents d’abord') },
  indexed_at: { label: tr('Date d’ajout'), asc: tr('Plus anciens d’abord'), desc: tr('Plus récents d’abord') },
  last_played_at: { label: tr('Dernière écoute'), asc: tr('Plus anciennes d’abord'), desc: tr('Plus récentes d’abord') },
  play_count: { label: tr('Nombre d’écoutes'), asc: tr('Moins écoutés d’abord'), desc: tr('Plus écoutés d’abord') },
  duration_seconds: { label: tr('Durée'), asc: tr('Plus courts d’abord'), desc: tr('Plus longs d’abord') },
  rating: { label: tr('Ma note'), asc: tr('Moins bien notés d’abord'), desc: tr('Mieux notés d’abord') },
  random: { label: tr('Ordre aléatoire'), asc: '', desc: '' },
};

export const needsValue = (op: SmartOperator): boolean => op !== 'present' && op !== 'absent';

/** « 3:30 » or « 210 » → 210 seconds; null when it is neither. */
export function parseDuration(text: string): number | null {
  const match = /^\s*(?:(\d{1,4}):([0-5]?\d)|(\d{1,6}))\s*$/.exec(text);
  if (!match) return null;
  return match[3] !== undefined ? Number(match[3]) : Number(match[1]) * 60 + Number(match[2]);
}
export const durationText = (value: unknown): string =>
  typeof value === 'number' ? `${Math.floor(value / 60)}:${String(Math.round(value % 60)).padStart(2, '0')}` : '';

/** A condition being typed: values stay text until they are sent. */
export interface DraftCondition { key: number; field: string; op: SmartOperator; a: string; b: string }
export interface DraftGroup { key: number; match: 'all' | 'any'; conditions: DraftCondition[] }
export type DraftItem = DraftCondition | DraftGroup;
export const isGroup = (item: DraftItem): item is DraftGroup => 'conditions' in item;

let nextKey = 1;
export const newKey = (): number => nextKey++;
export const newCondition = (field = 'artist'): DraftCondition => ({ key: newKey(), field, op: FIELDS[field].ops[0], a: '', b: '' });

function toDraft(c: SmartCondition): DraftCondition {
  const show = (v: unknown) => (FIELDS[c.field]?.kind === 'duration' ? durationText(v) : v === undefined || v === null ? '' : String(v));
  const [a, b] = Array.isArray(c.value) ? c.value : [c.value, ''];
  return { key: newKey(), field: c.field, op: c.op, a: show(a), b: show(b) };
}
export const draftRules = (rules: SmartRuleSet): DraftItem[] =>
  rules.conditions.map((item) =>
    'conditions' in item
      ? { key: newKey(), match: item.match, conditions: (item.conditions as SmartCondition[]).map(toDraft) }
      : toDraft(item));

function fromDraft(draft: DraftCondition): SmartCondition | null {
  const { field, op } = draft;
  if (!needsValue(op)) return { field, op };
  const kind = FIELDS[field].kind;
  const convert = (text: string): string | number | null => {
    const clean = text.trim();
    if (!clean) return null;
    if (kind === 'duration') return parseDuration(clean);
    if (kind === 'number' || kind === 'rating' || op.endsWith('_days')) {
      const n = Number(clean.replace(',', '.'));
      return Number.isFinite(n) ? n : null;
    }
    return clean;
  };
  const a = convert(draft.a);
  if (op !== 'between') return a === null ? null : { field, op, value: a };
  const b = convert(draft.b);
  return a === null || b === null ? null : { field, op, value: [a, b] as [number, number] | [string, string] };
}

/** Rules ready to send, or null while a line is incomplete. */
export function buildRules(match: 'all' | 'any', items: DraftItem[]): SmartRuleSet | null {
  const conditions: SmartRuleItem[] = [];
  for (const item of items) {
    if (isGroup(item)) {
      const inner = item.conditions.map(fromDraft);
      if (inner.includes(null)) return null;
      if (inner.length > 0) conditions.push({ match: item.match, conditions: inner as SmartCondition[] });
    } else {
      const condition = fromDraft(item);
      if (!condition) return null;
      conditions.push(condition);
    }
  }
  return { match, conditions };
}

/** One readable sentence per rule, for the list header. */
export function describeRules(rules: SmartRuleSet): string {
  const value = (c: SmartCondition): string => {
    const show = (v: unknown): string => {
      const { kind } = FIELDS[c.field];
      if (kind === 'duration') return durationText(v);
      if (kind === 'availability') return AVAILABILITY[String(v)] ?? String(v);
      if (kind === 'date' && !c.op.endsWith('_days')) return new Date(`${v}T12:00:00`).toLocaleDateString(locale());
      return String(v);
    };
    return Array.isArray(c.value) ? tr('{v} et {v2}', { v: show(c.value[0]), v2: show(c.value[1]) }) : c.value === undefined ? '' : show(c.value);
  };
  const one = (c: SmartCondition) => `${FIELDS[c.field].label} ${operatorLabel(c.field, c.op)} ${value(c)}`.trim();
  const join = (set: SmartRuleSet): string =>
    set.conditions
      .map((i) => ('conditions' in i ? `(${join(i)})` : one(i)))
      .join(set.match === 'all' ? tr(' et ') : tr(' ou '));
  return rules.conditions.length ? join(rules) : tr('Tous les morceaux');
}
