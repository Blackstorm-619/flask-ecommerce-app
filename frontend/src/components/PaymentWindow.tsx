import { useId, useRef } from "react";

import type { CheckoutOrder } from "../api/types";
import { formatRupees } from "../lib/format";
import { useModal } from "../lib/useModal";

interface Props {
  order: CheckoutOrder;
  busy: boolean;
  onPay: () => void;
  onCancel: () => void;
}

/** Stand-in for Razorpay Checkout when PAYMENT_MODE=mock (dev and tests only). */
export function PaymentWindow({ order, busy, onPay, onCancel }: Props) {
  const ref = useRef<HTMLElement>(null);
  const onKeyDown = useModal(ref, () => {
    if (!busy) onCancel();
  });
  const titleId = useId();
  const total = formatRupees(order.amount / 100);

  return (
    <div className="pay-layer">
      <section
        ref={ref}
        className="pay develop"
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onKeyDown={onKeyDown}
      >
        <h2 id={titleId} className="pay__title">
          Test payment
        </h2>
        <p className="pay__note">This is the mock payment provider. No real money moves.</p>
        <dl className="pay__rows">
          <div>
            <dt>Paying</dt>
            <dd>AP Market</dd>
          </div>
          <div>
            <dt>Order</dt>
            <dd className="pay__order">{order.order_id}</dd>
          </div>
          <div className="pay__total">
            <dt>Total</dt>
            <dd>{total}</dd>
          </div>
        </dl>
        <div className="pay__actions">
          <button className="btn btn--ink btn--wide" type="button" onClick={onPay} disabled={busy} data-autofocus>
            {busy ? "Confirming payment…" : `Pay ${total}`}
          </button>
          <button className="btn btn--quiet btn--wide" type="button" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
        </div>
      </section>
    </div>
  );
}
