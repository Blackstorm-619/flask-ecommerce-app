// Shop state shared by the storefront, drying line, drawer and cart: the shop
// floor (including collected items), the signed-in user's collection and cart,
// and the "morph" set that drives the print-moving View Transitions.

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";

import { ApiError, api } from "./api/client";
import type { Cart, Item } from "./api/types";
import { usePrefersReducedMotion, withViewTransition } from "./lib/motion";
import { useSession } from "./session";

const SEARCH_DELAY_MS = 250;

interface Shop {
  query: string;
  setQuery: (query: string) => void;
  /** Every item on the shop floor, collected ones included (available: false). */
  items: Item[] | null;
  itemsError: string | null;
  /** Items the signed-in user owns: their drying line. */
  collection: Item[];
  cart: Cart | null;
  /** Set when the cart couldn't be loaded; reloadCart() retries. */
  cartError: string | null;
  /** Item ids whose print is moving between the trays and the line right now. */
  morphIds: ReadonlySet<number>;
  announcement: string;
  announce: (message: string) => void;
  addToCart: (item: Item) => Promise<void>;
  removeFromCart: (item: Item) => Promise<void>;
  relist: (item: Item) => Promise<void>;
  /** Move freshly paid-for prints from their trays to the line. */
  settlePurchase: (itemIds: number[]) => Promise<void>;
  reloadCart: () => Promise<void>;
}

const ShopContext = createContext<Shop | null>(null);

const NO_IDS: ReadonlySet<number> = new Set();

export function ShopProvider({ children }: { children: ReactNode }) {
  const { user } = useSession();
  const signedIn = Boolean(user);
  const reducedMotion = usePrefersReducedMotion();

  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Item[] | null>(null);
  const [itemsError, setItemsError] = useState<string | null>(null);
  const [collection, setCollection] = useState<Item[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [cartError, setCartError] = useState<string | null>(null);
  const [morphIds, setMorphIds] = useState<ReadonlySet<number>>(NO_IDS);
  const [announcement, setAnnouncement] = useState("");

  const queryRef = useRef(query);
  useEffect(() => {
    queryRef.current = query;
  }, [query]);

  // Shop floor: reload on search (debounced while typing).
  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(
      () => {
        api
          .items(query.trim(), true)
          .then((list) => {
            if (cancelled) return;
            setItems(list.items);
            setItemsError(null);
          })
          .catch((err: unknown) => {
            if (!cancelled) setItemsError(err instanceof ApiError ? err.message : "Couldn't load the shop. Try again.");
          });
      },
      query ? SEARCH_DELAY_MS : 0,
    );
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query]);

  // The user's line and cart follow sign-in and sign-out.
  useEffect(() => {
    if (!signedIn) {
      setCollection([]);
      setCart(null);
      setCartError(null);
      return;
    }
    let cancelled = false;
    Promise.all([api.collection(), api.cart()])
      .then(([owned, current]) => {
        if (cancelled) return;
        setCollection(owned.items);
        setCart(current);
        setCartError(null);
      })
      .catch(() => {
        if (!cancelled) setCartError("Couldn't load your cart and line. Try again.");
      });
    return () => {
      cancelled = true;
    };
  }, [signedIn]);

  const announce = useCallback((message: string) => {
    // Clear first so repeating the same message is still read out.
    setAnnouncement("");
    window.setTimeout(() => setAnnouncement(message), 50);
  }, []);

  const reloadCart = useCallback(async () => {
    try {
      setCart(await api.cart());
      setCartError(null);
    } catch {
      setCartError("Couldn't load your cart. Try again.");
    }
  }, []);

  /** Fetch the floor, line and cart, then apply them as one morphing update. */
  const movePrints = useCallback(
    async (ids: number[]) => {
      const [floor, owned, current] = await Promise.all([
        api.items(queryRef.current.trim(), true),
        api.collection(),
        api.cart(),
      ]);
      // Name the moving prints in the "before" state, then swap the data.
      flushSync(() => setMorphIds(new Set(ids)));
      await withViewTransition(
        () =>
          flushSync(() => {
            setItems(floor.items);
            setCollection(owned.items);
            setCart(current);
          }),
        reducedMotion,
      );
      setMorphIds(NO_IDS);
    },
    [reducedMotion],
  );

  /** Refresh after a mutation that already succeeded: never report it as failed. */
  const settle = useCallback(
    async (ids: number[]) => {
      try {
        await movePrints(ids);
      } catch {
        setMorphIds(NO_IDS);
        await reloadCart();
      }
    },
    [movePrints, reloadCart],
  );

  const value = useMemo<Shop>(
    () => ({
      query,
      setQuery,
      items,
      itemsError,
      collection,
      cart,
      cartError,
      morphIds,
      announcement,
      announce,
      reloadCart,
      addToCart: async (item) => {
        const result = await api.addToCart(item.id);
        announce(result.added ? `${item.name} is in your cart.` : `${item.name} was already in your cart.`);
        await reloadCart();
      },
      removeFromCart: async (item) => {
        await api.removeFromCart(item.id);
        await reloadCart();
        announce(`Removed ${item.name} from your cart.`);
      },
      relist: async (item) => {
        await api.relist(item.id);
        announce(`${item.name} is back in the shop.`);
        await settle([item.id]);
      },
      settlePurchase: settle,
    }),
    [query, items, itemsError, collection, cart, cartError, morphIds, announcement, announce, reloadCart, settle],
  );

  return <ShopContext.Provider value={value}>{children}</ShopContext.Provider>;
}

export function useShop(): Shop {
  const shop = useContext(ShopContext);
  if (shop === null) throw new Error("useShop must be used inside <ShopProvider>.");
  return shop;
}

/** The view-transition-name for an item's print while it is moving. */
export function morphName(itemId: number, moving: ReadonlySet<number>): string | undefined {
  return moving.has(itemId) ? `print-${itemId}` : undefined;
}
