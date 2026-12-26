import { useState } from "react";
import { createPortal } from "react-dom";

import { ApiError, api } from "../api/client";
import type { CheckoutOrder, CheckoutResult, Item, PaymentConfirmation } from "../api/types";
import { formatRupees } from "../lib/format";
import { PaymentCancelled, payWithRazorpay } from "../lib/razorpay";
import { useShop } from "../shop";
import { PaymentWindow } from "./PaymentWindow";
import { Print } from "./Print";
import { Sheet } from "./Sheet";

type Phase = "cart" | "starting" | "paying" | "verifying";

interface Props {
  onClose: () => void;
  onOpenItem: (itemId: number) => void;
}

function listNames(names: string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

function receipt(result: CheckoutResult, paid: number): string {
  const parts = [`Paid ${formatRupees(paid)}.`];
  if (result.purchased.length > 0) {
    parts.push(`${listNames(result.purchased)} ${result.purchased.length === 1 ? "is" : "are"} on your line.`);
  }
  if (result.unavailable.length > 0) {
    parts.push(`${listNames(result.unavailable)} sold to someone else first and will be refunded.`);
  }
  return parts.join(" ");
}

export function CartPanel({ onClose, onOpenItem }: Props) {
  const { cart, cartError, removeFromCart, settlePurchase, announce, reloadCart } = useShop();
  const [phase, setPhase] = useState<Phase>("cart");
  const [order, setOrder] = useState<CheckoutOrder | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<number | null>(null);
  // A payment the provider took but we couldn't confirm yet (network or server error).
  // Retrying with the same confirmation is safe: verify is idempotent on the server.
  const [unconfirmed, setUnconfirmed] = useState<{ order: CheckoutOrder; confirmation: PaymentConfirmation } | null>(
    null,
  );

  const items = cart?.items ?? [];
  const busy = phase !== "cart";

  function fail(err: unknown, fallback: string) {
    setPhase("cart");
    setOrder(null);
    setError(err instanceof ApiError || err instanceof Error ? err.message : fallback);
  }

  async function confirm(current: CheckoutOrder, confirmation: PaymentConfirmation) {
    setPhase("verifying");
    setError(null);
    let result: CheckoutResult;
    try {
      result = await api.verifyCheckout(confirmation);
    } catch (err) {
      if (err instanceof ApiError && err.status >= 400 && err.status < 500) {
        // The server rejected this payment outright (bad signature, unknown order).
        setUnconfirmed(null);
        fail(err, "The payment couldn't be confirmed.");
        void reloadCart();
      } else {
        // Unknown outcome: keep the confirmation so a retry can't start a second payment.
        setUnconfirmed({ order: current, confirmation });
        setOrder(null);
        setPhase("cart");
        setError("We couldn't confirm your payment yet. Don't pay again: retry confirming below.");
      }
      return;
    }
    // Paid and transferred. Nothing after this point may report a failure.
    const purchased = new Set(result.purchased);
    const movingIds = items.filter((item) => purchased.has(item.name)).map((item) => item.id);
    announce(receipt(result, current.amount / 100));
    onClose();
    void settlePurchase(movingIds);
  }

  async function startPayment() {
    setPhase("starting");
    setError(null);
    let current: CheckoutOrder;
    try {
      current = await api.startCheckout();
    } catch (err) {
      fail(err, "Couldn't start checkout. Try again.");
      void reloadCart();
      return;
    }
    if (current.mode === "mock") {
      setOrder(current);
      setPhase("paying");
      return;
    }
    try {
      await confirm(current, await payWithRazorpay(current));
    } catch (err) {
      if (err instanceof PaymentCancelled) {
        setPhase("cart");
        setError("Payment cancelled. You weren't charged.");
      } else {
        fail(err, "The payment didn't go through. Try again.");
      }
    }
  }

  async function onRemove(item: Item) {
    setRemoving(item.id);
    setError(null);
    try {
      await removeFromCart(item);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't remove that item.");
    } finally {
      setRemoving(null);
    }
  }

  const footer =
    items.length > 0 ? (
      <div className="cart__foot">
        <div className="cart__total">
          <span>Total</span>
          <span>{formatRupees(cart?.total ?? 0)}</span>
        </div>
        {unconfirmed ? (
          <button
            className="btn btn--ink btn--wide"
            type="button"
            onClick={() => void confirm(unconfirmed.order, unconfirmed.confirmation)}
            disabled={busy}
          >
            {phase === "verifying" ? "Confirming…" : "Retry confirming payment"}
          </button>
        ) : (
          <button className="btn btn--ink btn--wide" type="button" onClick={() => void startPayment()} disabled={busy}>
            {phase === "starting"
              ? "Opening payment…"
              : phase === "verifying"
                ? "Confirming…"
                : `Pay ${formatRupees(cart?.total ?? 0)}`}
          </button>
        )}
        <p className="cart__fine">Your wallet balance is for display only. The payment window takes the payment.</p>
      </div>
    ) : null;

  return (
    <Sheet title="Your cart" onClose={busy ? () => undefined : onClose} footer={footer}>
      {cart === null && !cartError && <p className="notice notice--paper">Loading your cart…</p>}
      {cart === null && cartError && (
        <div className="sheet__actions">
          <p className="form-error" role="alert">
            {cartError}
          </p>
          <button className="btn btn--quiet" type="button" onClick={() => void reloadCart()}>
            Try again
          </button>
        </div>
      )}

      {cart !== null && cart.removed > 0 && (
        <p className="cart__notice" role="status">
          {cart.removed === 1 ? "One item" : `${cart.removed} items`} sold to someone else and left your cart.
        </p>
      )}

      {cart !== null && items.length === 0 && (
        <p className="cart__empty">Your cart is empty. Pick a print from the shop floor.</p>
      )}

      {items.length > 0 && (
        <ul className="cart__list">
          {items.map((item) => (
            <li key={item.id} className="cart__row">
              <button className="cart__thumb" type="button" onClick={() => onOpenItem(item.id)} disabled={busy}>
                <span aria-hidden="true">
                  <Print item={item} size="small" />
                </span>
                <span className="visually-hidden">View {item.name}</span>
              </button>
              <div className="cart__info">
                <span className="cart__name">{item.name}</span>
                <span className="cart__price">{formatRupees(item.price)}</span>
              </div>
              <button
                className="link cart__remove"
                type="button"
                onClick={() => void onRemove(item)}
                disabled={busy || removing !== null}
                aria-label={`Remove ${item.name} from cart`}
              >
                {removing === item.id ? "Removing…" : "Remove"}
              </button>
            </li>
          ))}
        </ul>
      )}

      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}

      {order &&
        (phase === "paying" || phase === "verifying") &&
        createPortal(
        <PaymentWindow
          order={order}
          busy={phase === "verifying"}
          onPay={() => {
            if (order.mock_payment) {
              void confirm(order, { razorpay_order_id: order.order_id, ...order.mock_payment });
            }
          }}
          onCancel={() => {
            setOrder(null);
            setPhase("cart");
            setError("Payment cancelled. You weren't charged.");
          }}
        />,
          document.body,
        )}
    </Sheet>
  );
}
