import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import { startLanguage } from './i18n';
import { api, ApiError, markInterfaceOpen } from './services/api';
import type { Language } from './types/musicotheque';
import { applyServerAppearance, startAppearance } from './utils/appearance';
import { isPhone } from './utils/phone';

startAppearance();
document.documentElement.classList.toggle('phone', isPhone);
let paired = true;

/** The saved preferences first, so that the window does not change its look or its language right after opening. */
const preferences = api
  .getSettings()
  .then(({ settings }) => {
    applyServerAppearance(settings.appearance);
    return settings.general.language;
  })
  .catch((err: unknown) => {
    if (!(err instanceof ApiError) || err.status !== 401) return undefined; // server not ready: the interface says so itself
    paired = false;
    return 'system' as const;
  });
const patience = new Promise<undefined>((resolve) => window.setTimeout(resolve, 3000));

async function open(language: Language | undefined): Promise<void> {
  await startLanguage(language);
  if (!paired) {
    const { PairingView } = await import('./components/PairingView');
    createRoot(document.getElementById('root')!).render(<PairingView onPaired={() => window.location.reload()} />);
    return;
  }
  markInterfaceOpen();
  // After the language: labels are translated when the modules of the interface are loaded.
  const { default: App } = await import('./App.tsx');
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>
  );
}

// A phone waits for the answer: without it, it cannot know whether it is allowed.
void (isPhone ? preferences : Promise.race([preferences, patience])).then(open);
