import { useState } from "react";

import { AuthScreen } from "./components/AuthScreen";
import { CartPanel } from "./components/CartPanel";
import { Header } from "./components/Header";
import { PendingPaymentBanner } from "./components/PendingPaymentBanner";
import { ProductDrawer } from "./components/ProductDrawer";
import { Storefront } from "./components/Storefront";
import { Toast } from "./components/Toast";
import { SessionProvider } from "./session";
import { ShopProvider } from "./shop";

type Panel = { kind: "none" } | { kind: "item"; itemId: number } | { kind: "cart" } | { kind: "auth" };

function Shell() {
  // One overlay at a time: opening one replaces the other.
  const [panel, setPanel] = useState<Panel>({ kind: "none" });
  const close = () => setPanel({ kind: "none" });
  const openItem = (itemId: number) => setPanel({ kind: "item", itemId });
  const openCart = () => setPanel({ kind: "cart" });
  const openAuth = () => setPanel({ kind: "auth" });

  return (
    <div className="room">
      <Header onSignIn={openAuth} onOpenCart={openCart} />
      {/* The cart shows its own retry; the banner covers every other view. */}
      {panel.kind !== "cart" && <PendingPaymentBanner />}
      <Storefront onOpenItem={openItem} />
      {panel.kind === "item" && (
        <ProductDrawer itemId={panel.itemId} onClose={close} onSignIn={openAuth} onOpenCart={openCart} />
      )}
      {panel.kind === "cart" && <CartPanel onClose={close} onOpenItem={openItem} />}
      {panel.kind === "auth" && <AuthScreen onClose={close} />}
      <Toast />
    </div>
  );
}

export function App() {
  return (
    <SessionProvider>
      <ShopProvider>
        <Shell />
      </ShopProvider>
    </SessionProvider>
  );
}
