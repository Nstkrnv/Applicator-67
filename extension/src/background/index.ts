import { LOG_PREFIX } from '../config/constants';
import { TOGGLE_PANEL, type ExtensionMessage } from '../models/messages';
import { registerMessageRouter } from './messageRouter';

// The toolbar icon is the only entry point: clicking it asks the content script
// of the active tab to show or hide the panel. No default_popup is declared in
// the manifest, otherwise this listener would never fire.
chrome.action.onClicked.addListener(async (tab) => {
  if (tab.id === undefined) {
    return;
  }

  const message: ExtensionMessage = { type: TOGGLE_PANEL };

  try {
    await chrome.tabs.sendMessage(tab.id, message);
  } catch {
    // No content script in this tab: either a restricted URL (chrome://, the
    // Web Store) or a page that was already open when the extension loaded.
    console.warn(`${LOG_PREFIX} no content script in this tab - reload the page and try again`);
  }
});

// Registered at the top level: the worker is restarted for each event, so a
// listener added later than the first turn of the event loop would miss it.
registerMessageRouter();

chrome.runtime.onInstalled.addListener(() => {
  console.log(`${LOG_PREFIX} service worker installed`);
});
