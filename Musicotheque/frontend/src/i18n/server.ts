export interface ServerPattern {
  test: RegExp;
  translation: string;
  names: string[];
}

/** « Fichier introuvable : {path} » recognises every message of this shape. The longest shapes first. */
export function serverPatterns(texts: Record<string, string>): ServerPattern[] {
  return Object.entries(texts)
    .sort(([a], [b]) => b.replace(/\{\w+\}/g, '').length - a.replace(/\{\w+\}/g, '').length)
    .map(([french, translation]) => {
      const names: string[] = [];
      const source = french
        .split(/(\{\w+\})/)
        .map((part) => {
          if (!/^\{\w+\}$/.test(part)) return part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
          names.push(part.slice(1, -1));
          return '([\\s\\S]*?)';
        })
        .join('');
      return { test: new RegExp(`^${source}$`), translation, names };
    });
}
