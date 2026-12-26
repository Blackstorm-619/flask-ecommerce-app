import { useState } from "react";
import { createPortal } from "react-dom";

import { ApiError, api } from "../api/client";
import type { CheckoutOrder, Item } from "../api/types";
import { formatRupees } from "../lib/format";
import { PaymentCancelled, payWithRazorpay } from "../lib/razorpay";
import { type PendingPayment, useShop } from "../shop";
import { PaymentWindow } from "./PaymentWindow";
import { Print } from "./Print";
import { Sheet } from "./Sheet";

type Phase = "cart" | "starting" | "paying" | "verifying";

interface Props {
  onClose: () => void;
  onOpenItem: (itemId: number) => void;
}

function message(err: unknown, fallback: string): string {
  return err instanceof ApiError || err instanceof Error ? err.message : fallback;
}

export function CartPanel({ onClose, onOpenItem }: Props) {
  const { cart, cartError, removeFromCart, reloadCart, pendingPayment, confirmPayment, confirming } = useShop();
  const [phase, setPhase] = useState<Phase>("cart");
  const [order, setOrder] = useState<CheckoutOrder | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<number | null>(null);

  const items = cart?.items ?? [];
  const busy = phase !== "cart";

  async function confirm(pending: PendingPayment) {
    setPhase("verifying");
    setError(null);
    try {
      // On success the panel closes before the prints move to the line.
      await confirmPayment(pending, onClose);
    } catch (err) {
      setOrder(null);
      setPhase("cart");
      setError(message(err, "The payment couldn't be confirmed."));
    }
  }

  async function startPayment() {
    setPhase("starting");
    setError(null);
    let current: CheckoutOrder;
    try {
      current = await api.startCheckout();
    } catch (err) {
      setPhase("cart");
      setError(message(err, "Couldn't start checkout. Try again."));
      void reloadCart();
      return;
    }
    if (current.mode === "mock") {
      setOrder(current);
      setPhase("paying");
      return;
    }
    try {
      const confirmation = await payWithRazorpay(current);
      await confirm({ order: current, confirmation });
    } catch (err) {
      setPhase("cart");
      setError(
        err instanceof PaymentCancelled
          ? "Payment cancelled. You weren't charged."
          : message(err, "The payment didn't go through. Try again."),
      );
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

  const payLabel =
    phase === "starting" ? "Opening payment…" : phase === "verifying" ? "Confirming…" : `Pay ${formatRupees(cart?.total ?? 0)}`;

  const footer = pendingPayment ? (
    <div className="cart__foot">
      <p className="cart__notice">
        Your payment of {formatRupees(pendingPayment.order.amount / 100)} hasn't been confirmed yet. Don't pay again.
      </p>
      <button className="btn btn--ink btn--wide" type="button" onClick={() => void confirm(pendingPayment)} disabled={busy || confirming}>
        {phase === "verifying" || confirming ? "Confirming…" : "Retry confirming payment"}
      </button>
    </div>
  ) : items.length > 0 ? (
    <div className="cart__foot">
      <div className="cart__total">
        <span>Total</span>
        <span>{formatRupees(cart?.total ?? 0)}</span>
      </div>
      <button className="btn btn--ink btn--wide" type="button" onClick={() => void startPayment()} disabled={busy}>
        {payLabel}
      </button>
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

      {cart !== null && items.length === 0 && !pendingPayment && (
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
                disabled={busy || removing !== null || pendingPayment !== null}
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
                void confirm({
                  order,
                  confirmation: { razorpay_order_id: order.order_id, ...order.mock_payment },
                });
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
