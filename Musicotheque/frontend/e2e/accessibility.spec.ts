import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const SECTIONS = ['Accueil', 'Toute la musique', 'Artistes', 'Albums', 'Genres', 'Playlists', 'Favoris', 'Culture',
  'Discovery', 'Paramètres', 'Système'];

// A page that crashed is blank, and a blank page has no violation.
let crashes: string[] = [];
test.beforeEach(({ page }) => {
  crashes = [];
  page.on('pageerror', (e) => crashes.push(e.message));
});
test.afterEach(() => expect(crashes).toEqual([]));

async function violations(page: Page) {
  await expect(page.getByRole('navigation').first()).toBeAttached();
  await page.waitForTimeout(350); // colour transitions
  const { violations: found } = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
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

    test('égaliseur', async ({ page }) => {
      await page.request.put('/api/player/equalizer', { data: { enabled: true, profile: 'rock' } });
      await page.getByRole('contentinfo').getByRole('button', { name: /Égaliseur/ }).click();
      await expect(page.getByRole('slider', { name: '31 Hz' })).toHaveValue('4');
      expect(await violations(page)).toEqual([]);
      if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/equalizer-${theme}.png` });
      await page.request.put('/api/player/equalizer', { data: { enabled: false, profile: 'flat' } });
    });

    test('playlists intelligentes', async ({ page }) => {
      await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name: 'Discovery' }).click();
      await page.getByRole('button', { name: 'Playlists intelligentes' }).first().click();
      await page.getByRole('button', { name: 'Mes titres jamais écoutés', exact: false }).click();
      await expect(page.getByText('Nombre d’écoutes est égal à 0')).toBeVisible();
      expect(await violations(page)).toEqual([]);
      if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/smart-${theme}.png` });
      await page.getByRole('button', { name: 'Copier pour modifier' }).click();
      await page.getByRole('button', { name: 'Ajouter un groupe' }).click();
      await page.getByLabel('Valeur de la règle 2.1').fill('zoe');
      await page.getByLabel('Valeur de la règle 2.2').fill('birds');
      await expect(page.getByRole('dialog').getByRole('status')).toContainText('correspond');
      expect(await violations(page)).toEqual([]);
      if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/smart-editor-${theme}.png` });
    });

    test('statistiques et historique', async ({ page }) => {
      const tracks = (await (await page.request.get('/api/library/tracks')).json()).items as Array<{ id: number }>;
      for (const [i, t] of tracks.entries()) {
        for (let n = 0; n <= i % 3; n += 1) {
          await page.request.post('/api/discovery/history', { data: { track_id: t.id, listened_seconds: 31 + n, source: 'library' } });
        }
      }
      await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name: 'Discovery' }).click();
      const tabs = page.getByRole('navigation', { name: 'Sections Discovery' });
      await tabs.getByRole('button', { name: 'Statistiques' }).click();
      await page.getByRole('group', { name: /Graphique du temps/ }).focus();
      await page.keyboard.press('End');
      await page.getByText('Voir les chiffres').click();
      await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
      expect(await violations(page)).toEqual([]);
      if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/stats-${theme}.png`, fullPage: true });
      await tabs.getByRole('button', { name: 'Historique' }).click();
      await page.getByRole('button', { name: 'Dates…' }).click();
      await expect(page.getByRole('table')).toBeVisible();
      await page.getByRole('button', { name: 'Exclure des statistiques' }).first().click();
      await expect(page.getByText('Exclue', { exact: true }).first()).toBeVisible();
      expect(await violations(page)).toEqual([]);
      if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/history-${theme}.png` });
    });

    for (const accent of ['blue', 'violet']) {
      test(`couleur ${accent}`, async ({ page }) => {
        await page.request.put('/api/settings', { data: { appearance: { accent, covers_in_lists: true, density: 'compact' } } });
        await page.reload();
        await expect(page.locator(`html[data-accent="${accent}"]`)).toBeVisible();
        for (const section of ['Accueil', 'Toute la musique', 'Culture', 'Discovery', 'Paramètres']) {
          await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name: section }).click();
          await page.waitForLoadState('networkidle');
          expect(await violations(page), section).toEqual([]);
          if (process.env.E2E_SHOTS && section === 'Discovery') await page.screenshot({ path: `${process.env.E2E_SHOTS}/accent-${accent}-${theme}.png` });
        }
      });
    }
    test.afterAll(async ({ request }) => {
      await request.put('/api/settings', { data: { appearance: { accent: 'teal', covers_in_lists: false, density: 'normal' } } });
    });

    test('note, tags et annotation', async ({ page }) => {
      const tracks = (await (await page.request.get('/api/library/tracks')).json()).items as Array<{ id: number }>;
      await page.request.post('/api/discovery/tracks/prefs', { data: { track_ids: tracks.map((t) => t.id), rating: 3, add_tags: ['calme', 'nuit'] } });
      await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name: 'Toute la musique' }).click();
      await page.getByRole('button', { name: 'Plus de filtres' }).click();
      expect(await violations(page)).toEqual([]);
      if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/ratings-${theme}.png` });
      await page.getByRole('button', { name: 'Actions : Rivière' }).click();
      await page.getByRole('menuitem', { name: 'Note, tags et annotation…' }).click();
      await expect(page.getByRole('button', { name: 'Enlever le tag nuit' })).toBeVisible();
      expect(await violations(page)).toEqual([]);
      if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/personal-${theme}.png` });
      await page.request.post('/api/discovery/tracks/prefs', {
        data: { track_ids: tracks.map((t) => t.id), clear_rating: true, remove_tags: ['calme', 'nuit'] },
      });
    });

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
