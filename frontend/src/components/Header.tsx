import { useState } from "react";

import { formatRupees } from "../lib/format";
import { useSession } from "../session";

interface Props {
  onSignIn: () => void;
}

export function Header({ onSignIn }: Props) {
  const { user, logout } = useSession();
  const [signingOut, setSigningOut] = useState(false);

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
