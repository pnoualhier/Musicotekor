import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const SECTIONS = ['Accueil', 'Toute la musique', 'Artistes', 'Albums', 'Genres', 'Playlists', 'Favoris', 'Culture',
  'Discovery', 'Paramètres', 'Système'];

async function violations(page: Page) {
  await page.waitForTimeout(350); // colour transitions
  const { violations: found } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze();
  return found.flatMap((v) => v.nodes.map((n) => `${v.id} | ${n.target.join(' ')} | ${n.html.slice(0, 140)} | ${(n.any[0]?.message ?? '').slice(0, 150)}`));
}

for (const theme of ['dark', 'light']) {
  test.describe(`thème ${theme}`, () => {
    test.beforeEach(async ({ page }) => {
      await page.addInitScript((t) => window.localStorage.setItem('musicotheque-theme', t), theme);
      await page.goto('/');
    });

    for (const section of SECTIONS) {
      test(section, async ({ page }) => {
        await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name: section }).click();
        await page.waitForLoadState('networkidle');
        expect(await violations(page)).toEqual([]);
      });
    }

    test('sélection, menu, détails, file et paroles', async ({ page }) => {
      await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name: 'Toute la musique' }).click();
      await page.getByRole('row', { name: /Étoile du matin/ }).dblclick();
      await page.keyboard.press('Control+a');
      await page.getByRole('contentinfo').getByRole('button', { name: 'Paroles' }).click();
      expect(await violations(page)).toEqual([]);
      await page.getByRole('contentinfo').getByRole('button', { name: 'File d\'attente' }).click();
      await page.getByRole('button', { name: 'Désélectionner' }).click();
      await page.getByRole('button', { name: 'Actions : Rivière' }).click();
      expect(await violations(page)).toEqual([]);
      await page.getByRole('menuitem', { name: 'Détails du morceau…' }).click();
      expect(await violations(page)).toEqual([]);
    });
  });
}
