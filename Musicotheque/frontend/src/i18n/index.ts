/**
 * Languages of the interface. The French text is the key, as with gettext: the code stays readable and
 * a missing translation shows the French text instead of a code. The tests list what is missing.
 *
 * What the user's files and the Chansonor catalogue contain (titles, names, articles…) is never translated.
 */
import type { Language } from '../types/musicotheque';
import { serverPatterns, type ServerPattern } from './server';

type Values = Record<string, string | number | boolean | null | undefined>;

let choice: Language = 'fr';
let language: 'fr' | 'en' = 'fr';
let dictionary: Record<string, string> = {};
let serverDictionary: Record<string, string> = {};
let patterns: ServerPattern[] = [];

/** What the user picked: « system » is not resolved here. */
export const languageChoice = () => choice;
export const currentLanguage = () => language;
/** For dates and numbers. */
export const locale = () => (language === 'fr' ? 'fr-FR' : 'en-GB');

export function resolveLanguage(wanted: Language): 'fr' | 'en' {
  if (wanted === 'en') return 'en';
  if (wanted !== 'system') return 'fr';
  // The first language of the system that Musicotekor speaks; English for everybody else.
  const spoken = (navigator.languages ?? [navigator.language]).map((l) => l.slice(0, 2).toLowerCase());
  return spoken.find((l): l is 'fr' | 'en' => l === 'fr' || l === 'en') ?? 'en';
}

/** To call before loading the interface: several modules translate their labels when they are loaded. */
export async function startLanguage(wanted: Language | undefined): Promise<void> {
  choice = wanted ?? 'fr';
  language = resolveLanguage(choice);
  document.documentElement.lang = language;
  if (language === 'fr') {
    dictionary = {};
    serverDictionary = {};
    patterns = [];
    return;
  }
  const catalogue = await import('./en');
  dictionary = catalogue.interfaceTexts;
  serverDictionary = catalogue.serverTexts;
  patterns = serverPatterns(catalogue.serverTexts);
}

const fill = (text: string, values?: Values) =>
  values ? text.replace(/\{(\w+)\}/g, (whole, name: string) => (name in values ? shown(values[name]) : whole)) : text;

/** As React does: nothing for null, undefined and booleans. */
const shown = (value: Values[string]) => (value === null || value === undefined || typeof value === 'boolean' ? '' : String(value));

export const tr = (french: string, values?: Values): string => fill(dictionary[french] ?? french, values);

/** French: 0 and 1 are singular. English: only 1 is. */
export const isPlural = (count: number) => (language === 'fr' ? count > 1 : count !== 1);

export const trn = (count: number, one: string, many: string, values?: Values): string => tr(isPlural(count) ? many : one, values);

/** A sentence written by the local server: an error, a reason, the name of an automatic playlist… */
export function trServer(text: string): string;
export function trServer(text: string | null | undefined): string | null | undefined;
export function trServer(text: string | null | undefined): string | null | undefined {
  if (!text || language === 'fr') return text;
  const exact = serverDictionary[text];
  if (exact) return exact;
  for (const { test, translation, names } of patterns) {
    const found = test.exec(text);
    // Names of artists, albums and files stay as they are; only a message inside a message is translated.
    if (found) return fill(translation, Object.fromEntries(names.map((name, i) => [name, name === 'exc' ? trServer(found[i + 1]) : found[i + 1]])));
  }
  return text;
}
