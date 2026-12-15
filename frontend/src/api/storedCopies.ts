// The stored copies a page draws because the data address could not be read (D1). The read
// function notes each one with its time (`storedAt`); the page's not-updated line
// (components/StoredCopyNotice.tsx) listens, so that every page says so on one line (F10.1).

type Listener = (storedAt: number) => void;

const listeners = new Set<Listener>();

export function noteStoredCopy(storedAt: number): void {
  listeners.forEach((listen) => listen(storedAt));
}

// Hears every stored copy served from now on; returns the function that stops listening.
export function onStoredCopy(listen: Listener): () => void {
  listeners.add(listen);
  return () => {
    listeners.delete(listen);
  };
}
