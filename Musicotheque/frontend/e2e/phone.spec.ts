import AxeBuilder from '@axe-core/playwright';
import { devices, expect, test, type Browser, type Page } from '@playwright/test';

/**
 * A phone of the local network: the page is really opened on the address of this computer, through the second
 * entry of the server. Chromium imitates the phone (size, touch, name); iPhones are not covered.
 */
test.use({ trace: 'off' }); // as in browser-output.spec.ts: a trace counts as a click
test.describe.configure({ mode: 'serial' });

const SECTIONS = ['Accueil', 'Toute la musique', 'Artistes', 'Albums', 'Genres', 'Playlists', 'Favoris', 'Culture', 'Discovery'];
const player = (page: Page) => page.getByRole('contentinfo');
const state = async (page: Page) => (await page.request.get('/api/player/status')).json();

async function phonePage(browser: Browser, url: string): Promise<Page> {
  const context = await browser.newContext({ ...devices['Pixel 7'], baseURL: url, locale: 'fr-FR' });
  const page = await context.newPage();
  page.on('pageerror', (error) => { throw error; });
  return page;
}

async function openSection(page: Page, name: string): Promise<void> {
  await page.getByRole('button', { name: 'Ouvrir le menu' }).tap();
  await page.getByRole('navigation', { name: 'Navigation principale' }).getByRole('button', { name }).tap();
  await expect(page.getByRole('navigation', { name: 'Navigation principale' })).toBeHidden();
}

/** New code asked for on the computer. */
async function newCode(computer: Page): Promise<string> {
  await computer.getByRole('button', { name: 'Associer un téléphone' }).click();
  await expect(computer.getByRole('img', { name: 'QR code à scanner avec le téléphone' })).toBeVisible();
  return (await (await computer.request.get('/api/remote')).json()).code.value;
}

async function check(page: Page, what: string): Promise<void> {
  const found = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']).analyze();
  expect(found.violations.map((v) => `${v.id} ${v.nodes[0]?.html.slice(0, 120)}`), what).toEqual([]);
  const wide = await page.evaluate(() =>
    [...document.querySelectorAll('main *, header *, footer *')]
      .filter((e) => e.checkVisibility() && e.getBoundingClientRect().right > window.innerWidth + 1 && !e.closest('.overflow-x-auto, .truncate, .sr-only'))
      .map((e) => `${e.tagName} ${e.textContent?.slice(0, 40)}`)
  );
  expect(wide, `${what} : rien ne dépasse de l’écran`).toEqual([]);
}

let url = '';
let phone: Page;

test('le réglage ouvre l’accès et un code associe le téléphone', async ({ page, browser }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Paramètres' }).click();
  await page.getByRole('checkbox', { name: /Autoriser les téléphones/ }).click();
  await expect(page.getByRole('button', { name: 'Associer un téléphone' })).toBeVisible();
  url = (await (await page.request.get('/api/remote')).json()).urls[0];

  phone = await phonePage(browser, url);
  await phone.goto('/');
  await expect(phone.getByRole('heading', { name: 'Associer ce téléphone' })).toBeVisible();
  await check(phone, 'association');
  await phone.getByLabel('Code affiché').fill('000 000');
  await phone.getByRole('button', { name: 'Associer' }).tap();
  await expect(phone.getByRole('alert')).toContainText('Code faux ou expiré');

  const code = await newCode(page);
  await page.locator('section[aria-labelledby="phone-title"]').screenshot({ path: `${process.env.E2E_SHOTS ?? 'test-results'}/phone-settings.png` });
  await phone.getByLabel('Code affiché').fill(`${code.slice(0, 3)} ${code.slice(3)}`);
  await phone.getByRole('button', { name: 'Associer' }).tap();
  await expect(phone.getByRole('heading', { name: 'Accueil' })).toBeVisible();
  await expect(page.getByRole('listitem').filter({ hasText: 'Android' })).toContainText('Connecté');
  await expect(page.getByRole('img', { name: 'QR code à scanner avec le téléphone' })).toBeHidden();
});

test('chaque écran tient dans la largeur du téléphone, dans les deux thèmes', async () => {
  for (const theme of ['dark', 'light']) {
    for (const name of SECTIONS) {
      await openSection(phone, name);
      await phone.waitForLoadState('networkidle');
      await check(phone, `${name} ${theme}`);
      await phone.screenshot({ path: `${process.env.E2E_SHOTS ?? 'test-results'}/phone-${name}-${theme}.png` });
    }
    await phone.getByRole('button', { name: 'Ouvrir le menu' }).tap();
    for (const hidden of ['Paramètres', 'Système', 'Fichiers absents'])
      await expect(phone.getByRole('button', { name: hidden })).toHaveCount(0);
    await check(phone, `menu ${theme}`);
    await phone.getByRole('button', { name: /^Thème/ }).tap();
    await phone.keyboard.press('Escape');
    await expect(phone.getByRole('navigation', { name: 'Navigation principale' })).toBeHidden();
  }
});

test('un toucher lit le morceau ; le son passe au téléphone puis revient', async ({ page }) => {
  await page.goto('/');
  await openSection(phone, 'Toute la musique');
  await phone.getByText('Ombres', { exact: true }).tap();
  await expect(player(page)).toContainText('Ombres');
  expect((await state(page)).engine.name).toBe('null'); // still the computer
  await expect(player(phone)).toContainText('Le son sort de l’ordinateur.');

  await player(phone).getByRole('button', { name: 'Écouter ici' }).tap();
  await expect(player(page)).toContainText('Le son sort sur « Android ».');
  await expect.poll(async () => (await state(page)).position_seconds, { timeout: 10_000 }).toBeGreaterThan(1.5);
  const now = await state(page);
  expect([now.state, now.engine.name, now.output.device.name]).toEqual(['playing', 'browser', 'Android']);
  await expect(player(phone).getByRole('button', { name: 'Écouter ici' })).toBeHidden();

  // The next track starts without another touch.
  await player(page).getByRole('button', { name: 'Suivant' }).click();
  await expect.poll(async () => { const s = await state(page); return s.current_track.title !== 'Ombres' && s.position_seconds > 1; }).toBe(true);

  await player(phone).getByRole('button', { name: 'Autres commandes' }).tap();
  for (const name of ['Lecture aléatoire', 'Paroles', /^File d'attente/]) await expect(player(phone).getByRole('button', { name })).toBeVisible();
  await expect(player(phone).getByRole('button', { name: /^Égaliseur/ })).toBeHidden();
  await check(phone, 'lecture');
  await phone.screenshot({ path: `${process.env.E2E_SHOTS ?? 'test-results'}/phone-playing.png` });
  await player(phone).getByRole('button', { name: /^File d'attente/ }).tap();
  await expect(phone.getByRole('complementary', { name: 'File d\'attente' })).toBeVisible();
  await check(phone, 'file');
  await phone.screenshot({ path: `${process.env.E2E_SHOTS ?? 'test-results'}/phone-queue.png` });
  await phone.getByRole('button', { name: 'Fermer la file d\'attente' }).tap();

  await player(page).getByRole('button', { name: 'Écouter ici' }).click();
  await expect.poll(async () => (await state(page)).engine.name).toBe('null');
  expect((await state(page)).state).toBe('playing');
});

test('le menu d’un morceau ne propose que ce que le téléphone peut faire', async () => {
  await phone.getByRole('button', { name: 'Actions : Ombres' }).tap();
  await expect(phone.getByRole('menuitem', { name: 'Note, tags et annotation…' })).toBeVisible();
  for (const name of ['Modifier les tags…', 'Ajouter à une playlist…']) await expect(phone.getByRole('menuitem', { name })).toHaveCount(0);
  await phone.keyboard.press('Escape');
});

test('fermer la page du téléphone rend le son à l’ordinateur, en pause', async ({ page }) => {
  await page.goto('/');
  await player(phone).getByRole('button', { name: 'Écouter ici' }).tap();
  await expect(player(phone).getByRole('button', { name: 'Écouter ici' })).toBeHidden(); // the sound is there
  await phone.goto('about:blank');
  await expect.poll(async () => { const s = await state(page); return `${s.engine.name} ${s.state}`; }).toBe('null paused');
  await phone.goto(url);
  await expect(phone.getByRole('heading', { name: 'Accueil' })).toBeVisible(); // still paired
});

test('le QR code associe sans rien saisir, et un téléphone retiré perd l’accès aussitôt', async ({ page, browser }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Paramètres' }).click();
  const second = await phonePage(browser, url);
  await second.goto(`${url}/#code=${await newCode(page)}`);
  await expect(second.getByRole('heading', { name: 'Accueil' })).toBeVisible();
  expect(second.url()).not.toContain('code');

  await page.getByRole('button', { name: 'Retirer Android', exact: true }).click();
  await expect(phone.getByRole('heading', { name: 'Associer ce téléphone' })).toBeVisible({ timeout: 15_000 });
  await expect(second.getByRole('heading', { name: 'Accueil' })).toBeVisible();
  await page.getByRole('checkbox', { name: /Autoriser les téléphones/ }).click();
  await expect(page.getByRole('checkbox', { name: /Autoriser les téléphones/ })).not.toBeChecked();
  await expect(second.goto(url)).rejects.toThrow();
  await expect(page.getByRole('button', { name: 'Retirer Android 2' })).toBeVisible(); // kept for next time
});
