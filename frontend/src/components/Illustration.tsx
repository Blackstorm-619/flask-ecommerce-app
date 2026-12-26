import type { ReactNode } from "react";

/*
 * Minimal line drawings for the prints, one per kind of item, on a 5:4
 * (100×80) canvas. Every drawing uses the same ink and stroke, set once on the
 * <svg>, so they read as one series. The kind is picked from the item name;
 * anything unrecognised gets a parcel.
 */

type Kind =
  | "keyboard"
  | "earbuds"
  | "hub"
  | "webcam"
  | "charger"
  | "laptopStand"
  | "mousePad"
  | "cables"
  | "lightBar"
  | "mouse"
  | "controller"
  | "headset"
  | "lamp"
  | "notebook"
  | "pens"
  | "parcel";

// Checked in order: more specific phrases first ("mouse pad" before "mouse").
const KEYWORDS: [RegExp, Kind][] = [
  [/keyboard/, "keyboard"],
  [/earbud|earphone/, "earbuds"],
  [/webcam|camera/, "webcam"],
  [/charger|power ?bank|battery/, "charger"],
  [/laptop stand|laptop/, "laptopStand"],
  [/mouse ?pad|desk ?mat/, "mousePad"],
  [/cable/, "cables"],
  [/\bhub\b|usb/, "hub"],
  [/light ?bar|monitor/, "lightBar"],
  [/mouse/, "mouse"],
  [/controller|gamepad/, "controller"],
  [/headset|headphone/, "headset"],
  [/lamp/, "lamp"],
  [/notebook|journal|diary/, "notebook"],
  [/\bpens?\b|pencil|marker/, "pens"],
];

function illustrationKind(name: string): Kind {
  const lower = name.toLowerCase();
  return KEYWORDS.find(([pattern]) => pattern.test(lower))?.[1] ?? "parcel";
}

const DRAWINGS: Record<Kind, ReactNode> = {
  keyboard: (
    <>
      <rect x="16" y="24" width="68" height="34" rx="4" />
      <path d="M24 33h5M33 33h5M42 33h5M51 33h5M60 33h5M69 33h7" />
      <path d="M27 41h5M36 41h5M45 41h5M54 41h5M63 41h5M72 41h4" />
      <path d="M24 49h7M36 49h28M69 49h7" />
    </>
  ),
  earbuds: (
    <>
      <circle cx="38" cy="32" r="8" />
      <path d="M41 39l3 20" />
      <circle cx="62" cy="32" r="8" />
      <path d="M59 39l-3 20" />
      <path d="M35 30a3 3 0 0 1 3-3M65 30a3 3 0 0 0-3-3" />
    </>
  ),
  hub: (
    <>
      <rect x="36" y="28" width="40" height="24" rx="6" />
      <path d="M36 40H26c-5 0-8 3-8 8v8" />
      <rect x="15" y="56" width="6" height="8" rx="1.5" />
      <path d="M46 36v8M54 36v8M62 36h8M62 44h8" />
    </>
  ),
  webcam: (
    <>
      <circle cx="50" cy="32" r="15" />
      <circle cx="50" cy="32" r="6" />
      <circle cx="61" cy="23" r="1.2" />
      <path d="M50 47v8M38 62h24M44 55h12" />
    </>
  ),
  charger: (
    <>
      <rect x="34" y="14" width="32" height="52" rx="6" />
      <path d="M53 26l-9 15h8l-4 13 10-17h-8z" />
      <path d="M42 60h4M48 60h4M54 60h4" />
    </>
  ),
  laptopStand: (
    <>
      <rect x="31" y="14" width="38" height="25" rx="2" />
      <path d="M24 44h52l-4 6H28z" />
      <path d="M38 50l-5 14M62 50l5 14M28 64h44" />
    </>
  ),
  mousePad: (
    <>
      <rect x="14" y="26" width="72" height="34" rx="6" />
      <path d="M68 33c-4 0-6 3-6 7v6c0 4 2 7 6 7s6-3 6-7v-6c0-4-2-7-6-7zM68 33v7" />
      <path d="M22 52h26" />
    </>
  ),
  cables: (
    <>
      <rect x="30" y="40" width="40" height="24" rx="3" />
      <path d="M30 47h40" />
      <path d="M40 40c0-10-10-12-14-20M50 40V16M60 40c0-10 10-12 14-20" />
    </>
  ),
  lightBar: (
    <>
      <rect x="22" y="28" width="56" height="32" rx="2" />
      <path d="M50 60v6M40 68h20" />
      <rect x="32" y="18" width="36" height="5" rx="2.5" />
      <path d="M38 33l-3 6M50 33v6M62 33l3 6" />
    </>
  ),
  mouse: (
    <>
      <path d="M44 64c-9 0-12-10-10-22 2-13 11-22 21-19 10 3 11 19 8 30-2 7-8 11-19 11z" />
      <path d="M52 23c0 8 4 12 13 13" />
      <path d="M57 28l3 3" />
    </>
  ),
  controller: (
    <>
      <path d="M32 30h36c8 0 14 16 11 26-2 7-9 6-14-1-2-3-4-4-7-4H42c-3 0-5 1-7 4-5 7-12 8-14 1-3-10 3-26 11-26z" />
      <path d="M35 37v9M30.5 41.5h9" />
      <circle cx="63" cy="38" r="1.8" />
      <circle cx="68" cy="43" r="1.8" />
    </>
  ),
  headset: (
    <>
      <path d="M28 48c0-20 8-30 22-30s22 10 22 30" />
      <rect x="22" y="44" width="11" height="18" rx="4" />
      <rect x="67" y="44" width="11" height="18" rx="4" />
      <path d="M28 62c2 6 8 8 16 7" />
      <circle cx="46" cy="69" r="1.5" />
    </>
  ),
  lamp: (
    <>
      <path d="M28 66h26M41 66l-7-20 16-16" />
      <circle cx="34" cy="46" r="2" />
      <path d="M48 22l14-6 8 14-12 6z" />
      <path d="M64 38l4 6M58 40l1 7M70 34l6 3" />
    </>
  ),
  notebook: (
    <>
      <rect x="34" y="14" width="34" height="52" rx="2" />
      <path d="M30 20h8M30 28h8M30 36h8M30 44h8M30 52h8M30 60h8" />
      <path d="M44 26h16M44 33h16M44 40h10" />
    </>
  ),
  pens: (
    <>
      <path d="M30 60l22-38 4 2-22 38-5 3z" />
      <path d="M42 62l22-38 4 2-22 38-5 3z" />
      <path d="M54 62l18-31 4 2-18 31-5 3z" />
    </>
  ),
  parcel: (
    <>
      <path d="M50 16l26 12v26L50 66 24 54V28z" />
      <path d="M24 28l26 12 26-12M50 40v26M37 22l26 12" />
    </>
  ),
};

/** The line drawing for an item, sized to fill its print. */
export function Illustration({ name }: { name: string }) {
  return (
    <svg
      className="illustration"
      viewBox="0 0 100 80"
      preserveAspectRatio="xMidYMid meet"
      aria-hidden="true"
      focusable="false"
      fill="none"
      stroke="#231a1b"
      strokeWidth="2.2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {DRAWINGS[illustrationKind(name)]}
    </svg>
  );
}
