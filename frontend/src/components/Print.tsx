import type { CSSProperties } from "react";

import type { Item } from "../api/types";
import { formatRupees } from "../lib/format";
import { printArt } from "../lib/printArt";

interface Props {
  item: Item;
  /** "small" for the drying line and cart; "large" for the drawer. */
  size?: "tray" | "small" | "large";
  /** Set while the print is moving between tray and line (View Transition). */
  transitionName?: string | undefined;
}

/** A one-off photographic print standing in for the item. */
export function Print({ item, size = "tray", transitionName }: Props) {
  const style: CSSProperties = transitionName ? { viewTransitionName: transitionName } : {};
  return (
    <figure className={`print print--${size}`} style={style}>
      <div className="print__image" style={{ background: printArt(item.barcode) }} aria-hidden="true" />
      <figcaption className="print__caption">
        <span className="print__name">{item.name}</span>
        <span className="edition" aria-label="Edition of one">
          1/1
        </span>
      </figcaption>
      {size === "tray" && <span className="print__price">{formatRupees(item.price)}</span>}
    </figure>
  );
}
