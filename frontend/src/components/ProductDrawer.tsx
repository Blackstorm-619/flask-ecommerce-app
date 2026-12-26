import { useEffect, useState } from "react";

import { ApiError, api } from "../api/client";
import type { ItemDetail } from "../api/types";
import { formatRupees } from "../lib/format";
import { useCheckout } from "../lib/useCheckout";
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
  const { cart, collection, addToCart, relist, reloadCart, pendingPayment } = useShop();
  // Buy now pays for this item only; the drawer closes once the payment is confirmed.
  const checkout = useCheckout(onClose);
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
    <Sheet title={detail?.name ?? "Item"} onClose={checkout.busy ? () => undefined : onClose} footer={detail && renderAction()}>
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
      {checkout.paymentWindow}
    </Sheet>
  );

  /** Add the item to the cart if needed, then go straight to payment for it alone. */
  async function buyNow(item: ItemDetail) {
    // The add runs inside start(), so the button is locked from the first click.
    const addIfNeeded = inCart
      ? undefined
      : async () => {
          await api.addToCart(item.id);
          await reloadCart();
        };
    await checkout.start([item.id], addIfNeeded);
  }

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
    const locked = busy || checkout.busy;
    const buyLabel =
      checkout.phase === "starting"
        ? "Opening payment…"
        : checkout.phase === "verifying"
          ? "Confirming…"
          : `Buy now, ${formatRupees(detail.price)}`;
    return (
      <div className="buy">
        {checkout.error && (
          <p className="form-error buy__wide" role="alert">
            {checkout.error}
          </p>
        )}
        {pendingPayment && (
          <p className="sheet__note buy__wide">Confirm your earlier payment before buying again.</p>
        )}
        {inCart ? (
          <button className="btn btn--quiet" type="button" onClick={onOpenCart} disabled={locked}>
            In your cart. View cart
          </button>
        ) : (
          <button
            className="btn btn--quiet"
            type="button"
            disabled={locked}
            onClick={() => void run(() => addToCart(detail))}
          >
            {busy ? "Adding…" : "Add to cart"}
          </button>
        )}
        <button
          className="btn btn--ink"
          type="button"
          disabled={locked || pendingPayment !== null}
          onClick={() => void buyNow(detail)}
        >
          {buyLabel}
        </button>
      </div>
    );
  }
}
