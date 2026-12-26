import { useState } from "react";

import { formatRupees } from "../lib/format";
import { useSession } from "../session";
import { useShop } from "../shop";

interface Props {
  onSignIn: () => void;
  onOpenCart: () => void;
}

export function Header({ onSignIn, onOpenCart }: Props) {
  const { user, logout } = useSession();
  const { cart } = useShop();
  const [signingOut, setSigningOut] = useState(false);
  const cartCount = cart?.count ?? user?.cart_count ?? 0;

  async function signOut() {
    setSigningOut(true);
    try {
      await logout();
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <header className="topbar">
      <a className="wordmark" href="/">
        AP Market
      </a>
      <div className="topbar__end">
        {user ? (
          <>
            <span className="wallet" title="Display-only balance. Real payments don't change it.">
              Wallet {formatRupees(user.wallet)}
            </span>
            <span className="topbar__user">{user.username}</span>
            <button className="btn btn--ghost" type="button" onClick={() => void signOut()} disabled={signingOut}>
              Sign out
            </button>
            <button className="btn btn--paper" type="button" onClick={onOpenCart}>
              Cart
              <span className="count" aria-hidden="true">
                {cartCount}
              </span>
              <span className="visually-hidden">{` (${cartCount} ${cartCount === 1 ? "item" : "items"})`}</span>
            </button>
          </>
        ) : (
          user === null && (
            <button className="btn btn--paper" type="button" onClick={onSignIn}>
              Sign in
            </button>
          )
        )}
      </div>
    </header>
  );
}
