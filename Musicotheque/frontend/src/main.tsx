import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import { startLanguage } from './i18n';
import { api } from './services/api';
import type { Language } from './types/musicotheque';
import { applyServerAppearance, startAppearance } from './utils/appearance';

startAppearance();

/** The saved preferences first, so that the window does not change its look or its language right after opening. */
const preferences = api
  .getSettings()
  .then(({ settings }) => {
    applyServerAppearance(settings.appearance);
    return settings.general.language;
  })
  .catch(() => undefined); // server not ready: the interface says so itself
const patience = new Promise<undefined>((resolve) => window.setTimeout(resolve, 3000));

async function open(language: Language | undefined): Promise<void> {
  await startLanguage(language);
  // After the language: labels are translated when the modules of the interface are loaded.
  const { default: App } = await import('./App.tsx');
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>
  );
}

void Promise.race([preferences, patience]).then(open);
