import { useCallback, useEffect, useRef, type KeyboardEvent, type RefObject } from "react";

const FOCUSABLE = 'a[href], button:not(:disabled), input:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])';

function focusables(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE));
}

// Open dialogs, most recently opened last. Only the innermost answers stray keys.
const openDialogs: HTMLElement[] = [];

/** The dialog to answer stray keys: the newest one, preferring a nested dialog over its parent. */
function innermostDialog(): HTMLElement | undefined {
  const newest = openDialogs[openDialogs.length - 1];
  return openDialogs.find((d) => d !== newest && newest?.contains(d)) ?? newest;
}

/**
 * Modal dialog behaviour for the element in `ref`: moves focus in (to
 * `[data-autofocus]` or the first focusable), keeps Tab inside, closes on
 * Escape, locks page scroll, and returns focus to the opener on close.
 * Spread the returned handler as the dialog's `onKeyDown`.
 */
export function useModal(ref: RefObject<HTMLElement | null>, onClose: () => void) {
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const node = ref.current;
    if (node) (node.querySelector<HTMLElement>("[data-autofocus]") ?? focusables(node)[0] ?? node).focus();
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    // A focused button that becomes disabled (busy) or is swapped out drops
    // focus to <body>, where the dialog's own onKeyDown never sees keys.
    // Catch those keys so Escape still closes and Tab goes back inside.
    if (node) openDialogs.push(node);
    const onStrayKey = (event: globalThis.KeyboardEvent) => {
      if (!node || innermostDialog() !== node) return;
      if (document.activeElement && document.activeElement !== document.body) return;
      if (event.key === "Escape") {
        onCloseRef.current();
      } else if (event.key === "Tab") {
        event.preventDefault();
        (focusables(node)[0] ?? node).focus();
      }
    };
    document.addEventListener("keydown", onStrayKey);

    return () => {
      document.removeEventListener("keydown", onStrayKey);
      const index = node ? openDialogs.indexOf(node) : -1;
      if (index >= 0) openDialogs.splice(index, 1);
      document.body.style.overflow = previousOverflow;
      if (opener?.isConnected) opener.focus();
    };
  }, [ref]);

  return useCallback(
    (event: KeyboardEvent<HTMLElement>) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onCloseRef.current();
        return;
      }
      const node = ref.current;
      if (event.key !== "Tab" || !node) return;
      event.stopPropagation();
      const items = focusables(node);
      const first = items[0];
      const last = items[items.length - 1];
      if (!first || !last) {
        event.preventDefault();
        return;
      }
      if (event.shiftKey && (document.activeElement === first || document.activeElement === node)) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    },
    [ref],
  );
}
