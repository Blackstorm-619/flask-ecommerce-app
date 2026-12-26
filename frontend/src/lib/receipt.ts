import type { CheckoutResult } from "../api/types";
import { formatRupees } from "./format";

export function listNames(names: string[]): string {
  if (names.length <= 1) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** "Paid ₹1,499. Desk Lamp LED is on your line." plus any items lost to a race. */
export function receipt(result: CheckoutResult, paidRupees: number): string {
  const parts = [`Paid ${formatRupees(paidRupees)}.`];
  if (result.purchased.length > 0) {
    parts.push(`${listNames(result.purchased)} ${result.purchased.length === 1 ? "is" : "are"} on your line.`);
  }
  if (result.unavailable.length > 0) {
    parts.push(`${listNames(result.unavailable)} sold to someone else first and will be refunded.`);
  }
  return parts.join(" ");
}
