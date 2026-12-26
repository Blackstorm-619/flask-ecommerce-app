// Response shapes of the Flask JSON API (market/api.py), /api/v1.

export interface User {
  id: number;
  username: string;
  email: string;
  /** Display-only virtual balance in rupees; real payments never change it. */
  wallet: number;
  wallet_display: string;
  cart_count: number;
}

export interface Item {
  id: number;
  name: string;
  /** Whole rupees. */
  price: number;
  barcode: string;
  description: string;
  available: boolean;
  rating: number | null;
  review_count: number;
  image_url: string | null;
}

export interface Review {
  id: number;
  author: string;
  rating: number;
  comment: string;
  date: string | null;
}

export interface ItemDetail extends Item {
  images: string[];
  reviews: Review[];
  /** Present only when signed in. */
  owned_by_me?: boolean;
  in_cart?: boolean;
}

export interface ItemList {
  items: Item[];
  count: number;
}

export interface Cart {
  items: Item[];
  total: number;
  count: number;
  /** Entries pruned because someone else bought them. */
  removed: number;
}

export interface CartChange {
  cart_count: number;
}

export interface MockPayment {
  razorpay_payment_id: string;
  razorpay_signature: string;
}

export interface CheckoutOrder {
  mode: "mock" | "razorpay";
  order_id: string;
  /** Paise, fixed by the server. */
  amount: number;
  currency: string;
  key: string;
  name: string;
  email: string;
  mock_payment?: MockPayment;
}

export interface PaymentConfirmation {
  razorpay_order_id: string;
  razorpay_payment_id: string;
  razorpay_signature: string;
}

export interface CheckoutResult {
  success: true;
  purchased: string[];
  unavailable: string[];
  order_ids: number[];
}

export interface Order {
  id: number;
  item_id: number;
  item_name: string;
  price: number;
  status: string;
  date: string | null;
}

export interface OrderList {
  orders: Order[];
  total_spent: number;
}

export interface Health {
  status: "ok" | "degraded";
  database: "ok" | "unavailable";
  version: string;
}

export type FieldErrors = Record<string, string[]>;
