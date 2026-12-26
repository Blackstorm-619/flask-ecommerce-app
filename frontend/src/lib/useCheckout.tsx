import { type ReactNode, useRef, useState } from "react";
import { createPortal } from "react-dom";

import { ApiError, api } from "../api/client";
import type { CheckoutOrder } from "../api/types";
import { PaymentWindow } from "../components/PaymentWindow";
import { type PendingPayment, useShop } from "../shop";
import { PaymentCancelled, payWithRazorpay } from "./razorpay";

export type CheckoutPhase = "idle" | "starting" | "paying" | "verifying";

export interface Checkout {
  phase: CheckoutPhase;
  /** True from starting checkout until it succeeds, fails or is cancelled. */
  busy: boolean;
  error: string | null;
  setError: (message: string | null) => void;
  /**
   * Pay for the whole cart, or (Buy now) only `itemIds`, which must be in the cart
   * once `prepare` (e.g. adding the item) has run. Ignored while a checkout is under way.
   */
  start: (itemIds?: number[], prepare?: () => Promise<void>) => Promise<void>;
  /** Confirm (or retry confirming) a payment the provider already took. */
  confirm: (pending: PendingPayment) => Promise<void>;
  /** The mock payment window while it is open; render it anywhere. */
  paymentWindow: ReactNode;
}

function message(err: unknown, fallback: string): string {
  return err instanceof ApiError || err instanceof Error ? err.message : fallback;
}

/**
 * The pay-then-confirm flow shared by the cart and the item drawer's Buy now.
 * `onPaid` runs once the payment is confirmed, before the prints move to the line.
 */
export function useCheckout(onPaid: () => void): Checkout {
  const { reloadCart, confirmPayment } = useShop();
  const [phase, setPhase] = useState<CheckoutPhase>("idle");
  const [order, setOrder] = useState<CheckoutOrder | null>(null);
  const [error, setError] = useState<string | null>(null);
  // Blocks a second start (double click) before React re-renders with busy=true.
  const starting = useRef(false);

  async function confirm(pending: PendingPayment) {
    setPhase("verifying");
    setError(null);
    try {
      await confirmPayment(pending, onPaid);
      setOrder(null);
      setPhase("idle");
    } catch (err) {
      setOrder(null);
      setPhase("idle");
      setError(message(err, "The payment couldn't be confirmed."));
    }
  }

  async function start(itemIds?: number[], prepare?: () => Promise<void>) {
    if (starting.current) return;
    starting.current = true;
    setPhase("starting");
    setError(null);
    let current: CheckoutOrder;
    try {
      await prepare?.();
      current = await api.startCheckout(itemIds);
    } catch (err) {
      setPhase("idle");
      setError(message(err, "Couldn't start checkout. Try again."));
      void reloadCart();
      return;
    } finally {
      starting.current = false;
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
      setPhase("idle");
      setError(
        err instanceof PaymentCancelled
          ? "Payment cancelled. You weren't charged."
          : message(err, "The payment didn't go through. Try again."),
      );
    }
  }

  const paymentWindow =
    order && (phase === "paying" || phase === "verifying")
      ? createPortal(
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
              setPhase("idle");
              setError("Payment cancelled. You weren't charged.");
            }}
          />,
          document.body,
        )
      : null;

  return { phase, busy: phase !== "idle", error, setError, start, confirm, paymentWindow };
}
