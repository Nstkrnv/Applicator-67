import { StrictMode } from 'react';
import { createRoot, type Root } from 'react-dom/client';

import { CONTENT_ROOT_ID } from '../config/constants';
import { TOGGLE_PANEL, type ExtensionMessage } from '../models/messages';
import App from '../ui/App';
import panelStyles from '../ui/styles.css?inline';
import { requestToggle } from '../utils/panelBus';

let root: Root | null = null;

/**
 * Mounts the React UI into a shadow root so the host page cannot style us and
 * our styles cannot leak onto the page.
 */
function mount(): void {
  // Never a second root for this script.
  if (root !== null) {
    return;
  }

  // A host left over from a previous instance of the extension is orphaned --
  // its React root died with the old script. Replace it rather than bail out.
  document.getElementById(CONTENT_ROOT_ID)?.remove();

  const host = document.createElement('div');
  host.id = CONTENT_ROOT_ID;

  const shadow = host.attachShadow({ mode: 'open' });

  const style = document.createElement('style');
  style.textContent = panelStyles;

  const container = document.createElement('div');
  shadow.append(style, container);

  // documentElement rather than body: some pages replace body during hydration.
  document.documentElement.append(host);

  root = createRoot(container);
  root.render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}

chrome.runtime.onMessage.addListener((message: ExtensionMessage) => {
  if (message?.type !== TOGGLE_PANEL) {
    return;
  }

  // Nothing is rendered until the toolbar icon is clicked the first time;
  // after that the mounted tree owns the open/closed state.
  if (root === null) {
    mount();
  } else {
    requestToggle();
  }
});
