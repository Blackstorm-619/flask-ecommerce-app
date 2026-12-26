// Typed client for the Flask JSON API. Same-origin only: the session cookie
// authenticates, and every state-changing call carries the CSRF token.

import type {
  Cart,
  CartChange,
  CheckoutOrder,
  CheckoutResult,
  FieldErrors,
  Health,
  Item,
  ItemDetail,
  ItemList,
  OrderList,
  PaymentConfirmation,
  User,
} from "./types";

const BASE = "/api/v1";

type Method = "GET" | "POST" | "DELETE";

export class ApiError extends Error {
  readonly status: number;
  readonly fields: FieldErrors;
  readonly code: string | undefined;

  constructor(status: number, message: string, fields: FieldErrors = {}, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.fields = fields;
    this.code = code;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function toApiError(status: number, body: unknown): ApiError {
  if (!isRecord(body)) {
    // No JSON body: a proxy or gateway answered, not the Flask app.
    return status >= 500
      ? new ApiError(status, "Can't reach the shop server. Check that the Flask app is running, then reload.")
      : new ApiError(status, `The server answered with an error (${status}).`);
  }
  const message = typeof body.error === "string" ? body.error : `The server answered with an error (${status}).`;
  const fields: FieldErrors = {};
  if (isRecord(body.fields)) {
    for (const [name, messages] of Object.entries(body.fields)) {
      if (Array.isArray(messages)) fields[name] = messages.filter((m): m is string => typeof m === "string");
    }
  }
  return new ApiError(status, message, fields, typeof body.code === "string" ? body.code : undefined);
}

let csrfToken: string | null = null;

async function getCsrfToken(): Promise<string> {
  if (csrfToken === null) {
    const { csrf_token } = await request<{ csrf_token: string }>("GET", "/csrf");
    csrfToken = csrf_token;
  }
  return csrfToken;
}

async function request<T>(method: Method, path: string, body?: unknown, retryCsrf = true): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRFToken"] = await getCsrfToken();

  let response: Response;
  try {
    response = await fetch(BASE + path, {
      method,
      headers,
      credentials: "same-origin",
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
  } catch {
    throw new ApiError(0, "Can't reach the shop server. Check that the Flask app is running.");
  }

  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = toApiError(response.status, data);
    // The token is tied to the session; after sign-in/out or expiry, fetch a new one once.
    if (error.code === "csrf" && retryCsrf) {
      csrfToken = null;
      return request<T>(method, path, body, false);
    }
    throw error;
  }
  return data as T;
}

export const api = {
  health: () => request<Health>("GET", "/health"),

  me: () => request<{ user: User | null }>("GET", "/auth/me"),
  login: (username: string, password: string) =>
    request<{ user: User }>("POST", "/auth/login", { username, password }),
  register: (username: string, email: string, password: string) =>
    request<{ user: User }>("POST", "/auth/register", { username, email, password }),
  logout: async () => {
    await request<{ success: boolean }>("POST", "/auth/logout");
    csrfToken = null;
  },

  items: (query = "", includeSold = false) => {
    const params = new URLSearchParams();
    if (query) params.set("q", query);
    if (includeSold) params.set("include_sold", "1");
    const search = params.toString();
    return request<ItemList>("GET", `/items${search ? `?${search}` : ""}`);
  },
  item: (id: number) => request<ItemDetail>("GET", `/items/${id}`),
  relist: (id: number) => request<{ item: Item }>("POST", `/items/${id}/relist`),
  collection: () => request<ItemList>("GET", "/collection"),

  cart: () => request<Cart>("GET", "/cart"),
  addToCart: (itemId: number) => request<CartChange & { added: boolean }>("POST", "/cart", { item_id: itemId }),
  removeFromCart: (itemId: number) => request<CartChange & { removed: boolean }>("DELETE", `/cart/${itemId}`),

  /** Start checkout for the whole cart, or (Buy now) only for `itemIds`, which must be in the cart. */
  startCheckout: (itemIds?: number[]) =>
    request<CheckoutOrder>("POST", "/checkout/order", itemIds ? { item_ids: itemIds } : undefined),
  verifyCheckout: (confirmation: PaymentConfirmation) =>
    request<CheckoutResult>("POST", "/checkout/verify", confirmation),
  orders: () => request<OrderList>("GET", "/orders"),
};
