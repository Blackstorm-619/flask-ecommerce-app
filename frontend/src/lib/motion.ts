import { useSyncExternalStore } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

function subscribe(onChange: () => void): () => void {
  const media = window.matchMedia(QUERY);
  media.addEventListener("change", onChange);
  return () => media.removeEventListener("change", onChange);
}

/** True while the user asks for reduced motion; updates if they change it. */
export function usePrefersReducedMotion(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(QUERY).matches,
    () => false,
  );
}

/**
 * Run `update` as a View Transition (elements sharing a `view-transition-name`
 * morph between their old and new places). Falls back to an instant update
 * when reduced motion is requested or the browser lacks the API.
 */
export async function withViewTransition(update: () => void, reducedMotion: boolean): Promise<void> {
  if (reducedMotion || typeof document.startViewTransition !== "function") {
    update();
    return;
  }
  const transition = document.startViewTransition(update);
  await transition.finished.catch(() => undefined);
}
