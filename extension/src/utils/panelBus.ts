/**
 * Minimal pub/sub bridging the content script (outside React) and the mounted
 * React tree, so the toolbar click can toggle a panel that owns its own state.
 */
type Listener = () => void;

const listeners = new Set<Listener>();

/** Returns an unsubscribe function, usable directly as a useEffect cleanup. */
export function subscribeToToggle(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function requestToggle(): void {
  for (const listener of listeners) {
    listener();
  }
}
