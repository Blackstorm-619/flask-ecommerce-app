import type { CSSProperties } from "react";

import type { Item } from "../api/types";
import { formatRupees } from "../lib/format";
import { Illustration } from "./Illustration";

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
  const edition = (
    <span className="edition" aria-label="Edition of one">
      1/1
    </span>
  );
  // On trays the edition sits beside the price, leaving the name the full width.
  return (
    <figure className={`print print--${size}`} style={style}>
      <div className="print__image" aria-hidden="true">
        <Illustration name={item.name} />
      </div>
      <figcaption className="print__caption">
        <span className="print__name">{item.name}</span>
        {size !== "tray" && edition}
      </figcaption>
      {size === "tray" && (
        <span className="print__meta">
          <span className="print__price">{formatRupees(item.price)}</span>
          {edition}
        </span>
      )}
    </figure>
  );
}
