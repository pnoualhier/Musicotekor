import ts from 'typescript';
import { describe, expect, it } from 'vitest';
import common from '../en/common.json';
import culture from '../en/culture.json';
import discovery from '../en/discovery.json';
import { interfaceTexts, serverTexts } from '../en';
import library from '../en/library.json';
import player from '../en/player.json';
import playlists from '../en/playlists.json';
import settings from '../en/settings.json';
import { nameOf, parse, sourceFiles, usedTexts } from './texts';

const PARTS = { common, player, library, playlists, settings, culture, discovery };
const placeholders = (text: string) => [...new Set(text.match(/\{\w+\}/g) ?? [])].sort();
const outerSpaces = (text: string) => [/^\s*/.exec(text)![0], /\s*$/.exec(text)![0]];

describe('English texts', () => {
  const { texts, odd } = usedTexts();

  it('are written in full in the code, so that this test sees them all', () => {
    expect(odd).toEqual([]);
    expect(texts.size).toBeGreaterThan(1000);
  });

  it('exist for every text of the interface, and only for those', () => {
    expect([...texts].filter(([text]) => !(text in interfaceTexts)).map(([text, file]) => `${file}: ${text}`)).toEqual([]);
    expect(Object.keys(interfaceTexts).filter((text) => !texts.has(text))).toEqual([]);
  });

  it('are not written in two files with different words', () => {
    const seen = new Map<string, string>();
    const clashes: string[] = [];
    for (const [part, entries] of Object.entries(PARTS)) {
      for (const text of Object.keys(entries)) {
        if (seen.has(text)) clashes.push(`${text} (${seen.get(text)}, ${part})`);
        seen.set(text, part);
      }
    }
    expect(clashes).toEqual([]);
  });

  it('keep the values and the spaces around, and are never empty', () => {
    const wrong = Object.entries({ ...interfaceTexts, ...serverTexts }).filter(
      ([fr, en]) =>
        !en.trim() || placeholders(fr).join() !== placeholders(en).join() || outerSpaces(fr).join('|') !== outerSpaces(en).join('|')
    );
    expect(wrong).toEqual([]);
  });

  it('leave no French spelling behind', () => {
    const french = /[«»]|\s[:;!?](\s|$)|\b(le|les|une|des|aucun|avec|dans|morceaux?|fichiers?|vos|votre)\b|[éèêàùûôîç](?!que\b)/i;
    const names = /Musicothèque/g;
    expect(Object.values({ ...interfaceTexts, ...serverTexts }).filter((en) => french.test(en.replace(names, '')))).toEqual([]);
  });
});

describe('French texts of the code', () => {
  // Names, values sent to the server and words compared with what it answers.
  const KEPT = new Set(['Musicothèque', 'Français', 'découverte', 'modéré', 'existe déjà']);
  const french =
    /[éèêàùûôîçœÉÀ’«]|(^|[\s'(])(le|la|les|un|une|des|du|de|et|ou|sur|dans|pour|par|avec|sans|aucune?|titres?|morceaux?|artistes|fichiers?|pistes?|lecture|lire|retirer|ajouter|jamais|erreur)([\s.,:)']|$)/i;
  const styles = /(^|\s)(bg|text|border|flex|grid|px|py|rounded|hover)-/;

  it('all go through the translation', () => {
    const left: string[] = [];
    for (const file of sourceFiles()) {
      const source = parse(file);
      const visit = (node: ts.Node): void => {
        if (ts.isImportDeclaration(node) || ts.isTypeNode(node)) return;
        if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && ['tr', 'trn'].includes(node.expression.text)) {
          node.arguments.forEach((arg) => ts.isStringLiteralLike(arg) || visit(arg));
          return;
        }
        const text = ts.isJsxText(node) || ts.isStringLiteralLike(node) ? node.text.trim()
          : ts.isTemplateExpression(node) ? [node.head.text, ...node.templateSpans.map((s) => s.literal.text)].join(' ') : '';
        if (text && !KEPT.has(text) && french.test(text) && !styles.test(text) && !text.includes('/api/')) left.push(`${nameOf(file)}: ${text}`);
        ts.forEachChild(node, visit);
      };
      visit(source);
    }
    expect(left).toEqual([]);
  });
});
