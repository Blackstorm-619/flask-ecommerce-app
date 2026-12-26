import { useState } from "react";

import { ApiError } from "../api/client";
import { formatRupees } from "../lib/format";
import { useSession } from "../session";
import { useShop } from "../shop";

/**
 * Stays on screen while a payment is unconfirmed, even with the cart closed,
 * so the buyer retries confirmation instead of paying a second time.
 */
export function PendingPaymentBanner() {
  const { user } = useSession();
  const { pendingPayment, confirmPayment, confirming } = useShop();
  const [error, setError] = useState<string | null>(null);

  if (!user || !pendingPayment) return null;

  async function retry() {
    if (!pendingPayment) return;
    setError(null);
    try {
      await confirmPayment(pendingPayment);
    } catch (err) {
      setError(err instanceof ApiError || err instanceof Error ? err.message : "Still couldn't confirm. Try again.");
    }
  }

  return (
    <div className="pending" role="region" aria-label="Payment waiting for confirmation">
      <p className="pending__text">
        Your payment of {formatRupees(pendingPayment.order.amount / 100)} hasn't been confirmed yet. Don't pay again.
        {error && <span className="pending__error"> {error}</span>}
      </p>
      <button className="btn btn--ink" type="button" onClick={() => void retry()} disabled={confirming}>
        {confirming ? "Confirming…" : "Retry confirming payment"}
      </button>
    </div>
  );
}
