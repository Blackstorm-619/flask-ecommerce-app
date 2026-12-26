// Razorpay Checkout for PAYMENT_MODE=razorpay. The amount and order come from
// the server; the browser only collects the payment and returns the signature.

import type { CheckoutOrder, PaymentConfirmation } from "../api/types";

const SCRIPT_URL = "https://checkout.razorpay.com/v1/checkout.js";

interface RazorpayResponse {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

interface RazorpayOptions {
  key: string;
  amount: number;
  currency: string;
  name: string;
  order_id: string;
  prefill: { name: string; email: string };
  theme: { color: string };
  handler: (response: RazorpayResponse) => void;
  modal: { ondismiss: () => void };
}

interface RazorpayInstance {
  open: () => void;
}

declare global {
  interface Window {
    Razorpay?: new (options: RazorpayOptions) => RazorpayInstance;
  }
}

let loading: Promise<void> | null = null;

function loadScript(): Promise<void> {
  if (window.Razorpay) return Promise.resolve();
  loading ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    script.src = SCRIPT_URL;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => {
      loading = null;
      reject(new Error("Couldn't load the payment window. Check your connection and try again."));
    };
    document.head.append(script);
  });
  return loading;
}

export class PaymentCancelled extends Error {
  constructor() {
    super("Payment cancelled.");
    this.name = "PaymentCancelled";
  }
}

/** Open Razorpay Checkout; resolves with the signed confirmation. */
export async function payWithRazorpay(order: CheckoutOrder): Promise<PaymentConfirmation> {
  await loadScript();
  const Razorpay = window.Razorpay;
  if (!Razorpay) throw new Error("The payment window didn't load.");
  return new Promise<PaymentConfirmation>((resolve, reject) => {
    new Razorpay({
      key: order.key,
      amount: order.amount,
      currency: order.currency,
      name: "AP Market",
      order_id: order.order_id,
      prefill: { name: order.name, email: order.email },
      theme: { color: "#231A1B" },
      handler: (response) =>
        resolve({
          razorpay_order_id: response.razorpay_order_id,
          razorpay_payment_id: response.razorpay_payment_id,
          razorpay_signature: response.razorpay_signature,
        }),
      modal: { ondismiss: () => reject(new PaymentCancelled()) },
    }).open();
  });
}
