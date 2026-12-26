import { useCallback, useEffect, useRef, type KeyboardEvent, type RefObject } from "react";

const FOCUSABLE = 'a[href], button:not(:disabled), input:not(:disabled), textarea:not(:disabled), [tabindex]:not([tabindex="-1"])';

function focusables(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE));
}

// Page scroll lock shared by every open dialog. Each dialog saving and
// restoring body.overflow itself breaks when two close in the same render (the
// cart and its payment window after a purchase): the restores run out of order
// and the page stays locked. A count unlocks only when the last one closes.
let scrollLocks = 0;
let unlockedOverflow = "";

function lockScroll(): void {
  if (scrollLocks === 0) {
    unlockedOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
  }
  scrollLocks += 1;
}

function unlockScroll(): void {
  scrollLocks = Math.max(0, scrollLocks - 1);
  if (scrollLocks === 0) document.body.style.overflow = unlockedOverflow;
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
    lockScroll();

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
      unlockScroll();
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
