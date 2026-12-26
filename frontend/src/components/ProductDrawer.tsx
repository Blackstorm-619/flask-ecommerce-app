import { useEffect, useState } from "react";

import { ApiError, api } from "../api/client";
import type { ItemDetail } from "../api/types";
import { formatRupees } from "../lib/format";
import { useSession } from "../session";
import { useShop } from "../shop";
import { Print } from "./Print";
import { Sheet } from "./Sheet";

interface Props {
  itemId: number;
  onClose: () => void;
  onSignIn: () => void;
  onOpenCart: () => void;
}

export function ProductDrawer({ itemId, onClose, onSignIn, onOpenCart }: Props) {
  const { user } = useSession();
  const { cart, collection, addToCart, relist } = useShop();
  const [detail, setDetail] = useState<ItemDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);

  // Re-read when the user or their cart/line changes, so the action stays right.
  const inCart = cart?.items.some((i) => i.id === itemId) ?? false;
  const mine = collection.some((i) => i.id === itemId);

  useEffect(() => {
    let cancelled = false;
    api
      .item(itemId)
      .then((d) => {
        if (cancelled) return;
        setDetail(d);
        setError(null);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(err instanceof ApiError ? err.message : "Couldn't load this item.");
      });
    return () => {
      cancelled = true;
    };
  }, [itemId, user, inCart, mine, attempt]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet title={detail?.name ?? "Item"} onClose={onClose} footer={detail && renderAction()}>
      {!detail && !error && <p className="notice notice--paper">Developing…</p>}
      {detail && (
        <div className="detail">
          <div className={`detail__print${detail.available ? "" : " detail__print--sold"}`}>
            <Print item={detail} size="large" />
            {!detail.available && <span className="plaque">In a private collection</span>}
          </div>
          <p className="detail__price">{formatRupees(detail.price)}</p>
          <p className="detail__unique">
            Only one exists. When it's bought it leaves the shop until its owner relists it.
          </p>
          <p className="detail__desc">{detail.description}</p>

          <section className="reviews" aria-labelledby="reviews-title">
            <h3 id="reviews-title" className="reviews__title">
              {detail.review_count === 0
                ? "No reviews yet"
                : `Rated ${detail.rating ?? "–"} out of 5 from ${detail.review_count} ${detail.review_count === 1 ? "review" : "reviews"}`}
            </h3>
            {detail.reviews.length > 0 && (
              <ul className="reviews__list">
                {detail.reviews.map((review) => (
                  <li key={review.id} className="review">
                    <p className="review__meta">
                      {review.author}, {review.rating} out of 5
                    </p>
                    {review.comment && <p className="review__text">{review.comment}</p>}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}
      {error && (
        <div className="sheet__actions">
          <p className="form-error" role="alert">
            {error}
          </p>
          {!detail && (
            <button className="btn btn--quiet" type="button" onClick={() => setAttempt((n) => n + 1)}>
              Try again
            </button>
          )}
        </div>
      )}
    </Sheet>
  );

  function renderAction() {
    if (!detail) return null;
    if (mine) {
      return (
        <div className="sheet__actions">
          <p className="sheet__note">This one is on your line.</p>
          <button className="btn btn--ink" type="button" disabled={busy} onClick={() => void run(() => relist(detail))}>
            {busy ? "Relisting…" : "Relist"}
          </button>
        </div>
      );
    }
    if (!detail.available) {
      return <p className="sheet__note">Someone has collected this one. It comes back if they relist it.</p>;
    }
    if (!user) {
      return (
        <button className="btn btn--ink btn--wide" type="button" onClick={onSignIn}>
          Sign in to buy
        </button>
      );
    }
    if (inCart) {
      return (
        <button className="btn btn--ink btn--wide" type="button" onClick={onOpenCart}>
          In your cart. View cart
        </button>
      );
    }
    return (
      <button
        className="btn btn--ink btn--wide"
        type="button"
        disabled={busy}
        onClick={() => void run(() => addToCart(detail))}
      >
        {busy ? "Adding…" : `Add to cart, ${formatRupees(detail.price)}`}
      </button>
    );
  }
}
