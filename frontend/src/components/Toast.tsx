import { useEffect, useState } from "react";

import { useShop } from "../shop";

const VISIBLE_MS = 6000;

/** Shows shop announcements briefly; also a polite live region for screen readers. */
export function Toast() {
  const { announcement } = useShop();
  const [visible, setVisible] = useState("");

  useEffect(() => {
    if (!announcement) return;
    setVisible(announcement);
    const timer = window.setTimeout(() => setVisible(""), VISIBLE_MS);
    return () => window.clearTimeout(timer);
  }, [announcement]);

  return (
    <div className="toast-region" role="status" aria-live="polite">
      {visible && <p className="toast">{visible}</p>}
    </div>
  );
}
