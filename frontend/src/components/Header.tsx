import { useId, useState } from "react";

import { formatRupees } from "../lib/format";
import { useSession } from "../session";
import { useShop } from "../shop";

interface Props {
  onSignIn: () => void;
  onOpenCart: () => void;
}

/** A print on the easel under the safelight: the brand mark. */
function BrandMark() {
  return (
    <svg className="brand__mark" viewBox="0 0 32 32" width="32" height="32" aria-hidden="true" focusable="false">
      <circle cx="25" cy="7" r="4" fill="#b3261e" />
      <rect x="4" y="10" width="20" height="17" rx="1.5" fill="#ede4da" />
      <rect x="7" y="13" width="14" height="9" fill="#231a1b" />
      <path d="M7 22 L12 17 L15 20 L18 16 L21 22 Z" fill="#5e524e" />
    </svg>
  );
}

export function Header({ onSignIn, onOpenCart }: Props) {
  const { user, logout } = useSession();
  const { cart, query, setQuery } = useShop();
  const [signingOut, setSigningOut] = useState(false);
  const searchId = useId();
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
      <div className="topbar__inner">
        <a className="brand" href="/">
          <BrandMark />
          <span className="brand__name">AP Market</span>
        </a>

        <div className="topbar__search" role="search">
          <label className="visually-hidden" htmlFor={searchId}>
            Search the shop
          </label>
          <svg className="topbar__search-icon" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
            <circle cx="8.5" cy="8.5" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
            <path d="M13 13 L17 17" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
          </svg>
          <input
            id={searchId}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search lamp, keyboard, notebook…"
            maxLength={50}
          />
        </div>

        <div className="topbar__end">
          {user ? (
            <>
              <span className="wallet" title="Display-only balance. Real payments don't change it.">
                <span className="wallet__label">Wallet</span>
                <span className="wallet__amount">{formatRupees(user.wallet)}</span>
              </span>
              <div className="account">
                <span className="account__avatar" aria-hidden="true">
                  {user.username.slice(0, 1).toUpperCase()}
                </span>
                <span className="account__name">{user.username}</span>
                <button
                  className="account__signout"
                  type="button"
                  onClick={() => void signOut()}
                  disabled={signingOut}
                >
                  Sign out
                </button>
              </div>
              <button className="btn btn--paper topbar__cart" type="button" onClick={onOpenCart}>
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
      </div>
    </header>
  );
}
