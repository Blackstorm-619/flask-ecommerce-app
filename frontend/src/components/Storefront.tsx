import { useId, useMemo } from "react";

import { morphName, useShop } from "../shop";
import { DryingLine } from "./DryingLine";
import { Print } from "./Print";

interface Props {
  onOpenItem: (itemId: number) => void;
}

export function Storefront({ onOpenItem }: Props) {
  const { query, setQuery, items, itemsError, morphIds } = useShop();
  const searchId = useId();
  const forSale = items?.filter((item) => item.available).length ?? 0;
  // Keep each tray in place when it sells or comes back: sort by name only.
  const floor = useMemo(() => (items ? [...items].sort((a, b) => a.name.localeCompare(b.name)) : null), [items]);

  return (
    <main className="shop">
      <div className="shop__intro">
        <h1 className="shop__title">Desk gear, one of each</h1>
        <p className="shop__lede">Every item here exists once. Buy it and it's yours until you relist it.</p>
      </div>

      <DryingLine />

      <div className="shop__bar">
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
        {items !== null && items.length > 0 && (
          <p className="shop__count">
            {forSale} of {items.length} for sale
          </p>
        )}
      </div>

      {itemsError && (
        <p className="notice notice--error" role="alert">
          {itemsError}
        </p>
      )}

      {items === null && !itemsError && <p className="notice">Developing prints…</p>}

      {items !== null && items.length === 0 && (
        <p className="notice">Nothing matches “{query}”. Try a shorter word.</p>
      )}

      {items !== null && items.length > 0 && (
        <ul className="trays" aria-label="Shop floor">
          {(floor ?? []).map((item, index) => (
            <li
              // Remount when availability flips so the print develops again.
              key={`${item.id}-${item.available ? "a" : "s"}`}
              className={`tray develop${item.available ? "" : " tray--sold"}`}
              style={{ animationDelay: `${Math.min(index, 8) * 60}ms` }}
            >
              <Print item={item} transitionName={item.available ? morphName(item.id, morphIds) : undefined} />
              {!item.available && <span className="plaque">In a private collection</span>}
              <button className="tray__open" type="button" onClick={() => onOpenItem(item.id)}>
                <span className="visually-hidden">
                  {item.available ? `View ${item.name}` : `View ${item.name}, in a private collection`}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
