import { useEffect, useId, useState } from "react";

import { ApiError, api } from "../api/client";
import type { Item } from "../api/types";
import { Print } from "./Print";

const SEARCH_DELAY_MS = 250;

export function Storefront() {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Item[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const searchId = useId();

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(() => {
      api
        .items(query.trim())
        .then((list) => {
          if (!cancelled) {
            setItems(list.items);
            setError(null);
          }
        })
        .catch((err: unknown) => {
          if (!cancelled) setError(err instanceof ApiError ? err.message : "Couldn't load the shop. Try again.");
        });
    }, query ? SEARCH_DELAY_MS : 0);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query]);

  return (
    <main className="shop">
      <div className="shop__intro">
        <h1 className="shop__title">Desk gear, one of each</h1>
        <p className="shop__lede">Every item here exists once. Buy it and it's yours until you relist it.</p>
      </div>

      <div className="search">
        <label htmlFor={searchId}>Search the shop</label>
        <input
          id={searchId}
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Lamp, keyboard, notebook…"
          maxLength={50}
        />
      </div>

      {error && (
        <p className="notice notice--error" role="alert">
          {error}
        </p>
      )}

      {items === null && !error && <p className="notice">Developing prints…</p>}

      {items !== null && items.length === 0 && (
        <p className="notice">
          {query ? `Nothing matches “${query}”. Try a shorter word.` : "Every item has been bought. Check back after someone relists."}
        </p>
      )}

      {items !== null && items.length > 0 && (
        <ul className="trays" aria-label="Items for sale">
          {items.map((item, index) => (
            <li key={item.id} className="tray develop" style={{ animationDelay: `${Math.min(index, 8) * 60}ms` }}>
              <Print item={item} />
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
