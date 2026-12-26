import { useState } from "react";

import { AuthScreen } from "./components/AuthScreen";
import { Header } from "./components/Header";
import { Storefront } from "./components/Storefront";
import { SessionProvider } from "./session";

function Shell() {
  const [authOpen, setAuthOpen] = useState(false);

  return (
    <div className="room">
      <Header onSignIn={() => setAuthOpen(true)} />
      <Storefront />
      {authOpen && <AuthScreen onClose={() => setAuthOpen(false)} />}
    </div>
  );
}

export function App() {
  return (
    <SessionProvider>
      <Shell />
    </SessionProvider>
  );
}
