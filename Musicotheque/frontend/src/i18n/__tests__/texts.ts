/** Reads the source code to know which texts the interface uses. */
/// <reference types="vite/client" />
import ts from 'typescript';

const code: Record<string, string> = import.meta.glob('../../**/*.{ts,tsx}', { query: '?raw', import: 'default', eager: true });

export const sourceFiles = (): string[] => Object.keys(code).filter((file) => file.startsWith('../../') && !/__tests__|\/(test|i18n|types)\//.test(file));

export const nameOf = (file: string) => file.replace('../../', '');

export const parse = (file: string) =>
  ts.createSourceFile(file, code[file], ts.ScriptTarget.Latest, true, file.endsWith('x') ? ts.ScriptKind.TSX : ts.ScriptKind.TS);

/** French text → first file using it; `odd` lists the calls whose text is not written in full. */
export function usedTexts(): { texts: Map<string, string>; odd: string[] } {
  const texts = new Map<string, string>();
  const odd: string[] = [];
  for (const file of sourceFiles()) {
    const source = parse(file);
    const visit = (node: ts.Node): void => {
      if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && ['tr', 'trn'].includes(node.expression.text)) {
        const args = node.expression.text === 'tr' ? node.arguments.slice(0, 1) : node.arguments.slice(1, 3);
        for (const arg of args) {
          if (!ts.isStringLiteralLike(arg)) odd.push(`${nameOf(file)}: ${node.getText(source).slice(0, 80)}`);
          else if (!texts.has(arg.text)) texts.set(arg.text, nameOf(file));
        }
      }
      ts.forEachChild(node, visit);
    };
    visit(source);
  }
  return { texts, odd };
}
