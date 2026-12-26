import { useState } from "react";

import { ApiError } from "../api/client";
import type { Item } from "../api/types";
import { morphName, useShop } from "../shop";
import { useSession } from "../session";
import { Print } from "./Print";

/** The signed-in user's collection: prints pegged on a line, each with Relist. */
export function DryingLine() {
  const { user } = useSession();
  const { collection, morphIds, relist } = useShop();
  const [pending, setPending] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!user) return null;

  async function onRelist(item: Item) {
    setPending(item.id);
    setError(null);
    try {
      await relist(item);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : `Couldn't relist ${item.name}. Try again.`);
    } finally {
      setPending(null);
    }
  }

  return (
    <section className={`line${collection.length > 0 ? " line--full" : ""}`} aria-labelledby="line-title">
      <div className="line__head">
        <h2 id="line-title" className="line__title">
          Your line
        </h2>
        <p className="line__hint">
          {collection.length === 0
            ? "Prints you buy hang here. Relist one to put it back in the shop."
            : "Relist a print to put it back in the shop."}
        </p>
      </div>
      <div className="line__wire" aria-hidden="true" />
      {collection.length > 0 && (
        <ul className="line__prints">
          {collection.map((item) => (
            <li key={item.id} className="pegged develop">
              <span className="peg" aria-hidden="true" />
              <Print item={item} size="small" transitionName={morphName(item.id, morphIds)} />
              <button
                className="btn btn--line"
                type="button"
                onClick={() => void onRelist(item)}
                disabled={pending !== null}
                aria-label={`Relist ${item.name}`}
              >
                {pending === item.id ? "Relisting…" : "Relist"}
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p className="notice notice--error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
