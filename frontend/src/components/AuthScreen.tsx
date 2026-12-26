import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent, type ReactNode } from "react";

import { ApiError } from "../api/client";
import type { FieldErrors } from "../api/types";
import { useSession } from "../session";

type Mode = "signin" | "register";

const DEMO_USERNAME: string | undefined = import.meta.env.VITE_DEMO_USERNAME;
const DEMO_PASSWORD: string | undefined = import.meta.env.VITE_DEMO_PASSWORD;

interface Props {
  onClose: () => void;
}

export function AuthScreen({ onClose }: Props) {
  const { login, register } = useSession();
  const [mode, setMode] = useState<Mode>("signin");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [fields, setFields] = useState<FieldErrors>({});
  const [busy, setBusy] = useState(false);
  const id = useId();
  const dialogRef = useRef<HTMLElement>(null);

  // Modal behaviour: focus the first field, restore focus to the opener on close.
  useEffect(() => {
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    dialogRef.current?.querySelector<HTMLInputElement>("input")?.focus();
    return () => opener?.focus();
  }, []);

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === "Escape") {
      event.stopPropagation();
      onClose();
      return;
    }
    if (event.key !== "Tab" || !dialogRef.current) return;
    // Keep Tab inside the dialog.
    const focusable = dialogRef.current.querySelectorAll<HTMLElement>("input, button:not(:disabled)");
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (!first || !last) return;
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  async function submit(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setFields({});
    try {
      await action();
      onClose();
    } catch (err) {
      if (err instanceof ApiError) {
        setFields(err.fields);
        setError(Object.keys(err.fields).length ? "Check the highlighted fields." : err.message);
      } else {
        setError("Something went wrong. Try again.");
      }
    } finally {
      setBusy(false);
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void submit(() => (mode === "signin" ? login(username.trim(), password) : register(username.trim(), email.trim(), password)));
  }

  function switchMode(next: Mode) {
    setMode(next);
    setError(null);
    setFields({});
  }

  const fieldError = (name: string) => fields[name]?.[0];

  return (
    <div className="auth-backdrop" role="presentation">
      <section
        ref={dialogRef}
        className="auth-print develop"
        role="dialog"
        aria-modal="true"
        aria-labelledby={`${id}-title`}
        onKeyDown={onKeyDown}
      >
        <div className="auth-print__head">
          <h1 id={`${id}-title`} className="auth-print__title">
            {mode === "signin" ? "Sign in to buy" : "Create an account"}
          </h1>
          <span className="edition" aria-hidden="true">
            1/1
          </span>
        </div>
        <p className="auth-print__lede">
          {mode === "signin"
            ? "Every item in this shop exists once. Sign in to put one on your line."
            : "You start with a ₹1,00,000 display wallet. Payments go through the checkout, not the wallet."}
        </p>

        <form className="auth-form" onSubmit={onSubmit} noValidate>
          <Field id={`${id}-user`} label="Username" error={fieldError("username")}>
            <input
              id={`${id}-user`}
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              aria-invalid={Boolean(fieldError("username"))}
              aria-describedby={fieldError("username") ? `${id}-user-error` : undefined}
            />
          </Field>
          {mode === "register" && (
            <Field id={`${id}-email`} label="Email" error={fieldError("email")}>
              <input
                id={`${id}-email`}
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                aria-invalid={Boolean(fieldError("email"))}
                aria-describedby={fieldError("email") ? `${id}-email-error` : undefined}
              />
            </Field>
          )}
          <Field id={`${id}-pass`} label="Password" error={fieldError("password")}>
            <input
              id={`${id}-pass`}
              type="password"
              autoComplete={mode === "signin" ? "current-password" : "new-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              aria-invalid={Boolean(fieldError("password"))}
              aria-describedby={fieldError("password") ? `${id}-pass-error` : undefined}
            />
          </Field>

          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}

          <button className="btn btn--ink" type="submit" disabled={busy}>
            {busy ? "One moment…" : mode === "signin" ? "Sign in" : "Create account"}
          </button>
          {mode === "signin" && DEMO_USERNAME && DEMO_PASSWORD && (
            <button
              className="btn btn--quiet"
              type="button"
              disabled={busy}
              onClick={() => void submit(() => login(DEMO_USERNAME, DEMO_PASSWORD))}
            >
              Use demo account
            </button>
          )}
        </form>

        <div className="auth-print__foot">
          {mode === "signin" ? (
            <button className="link" type="button" onClick={() => switchMode("register")}>
              New here? Create an account
            </button>
          ) : (
            <button className="link" type="button" onClick={() => switchMode("signin")}>
              Have an account? Sign in
            </button>
          )}
          <button className="link" type="button" onClick={onClose}>
            Keep browsing
          </button>
        </div>
      </section>
    </div>
  );
}

function Field({ id, label, error, children }: { id: string; label: string; error: string | undefined; children: ReactNode }) {
  return (
    <div className={`field${error ? " field--error" : ""}`}>
      <label htmlFor={id}>{label}</label>
      {children}
      {error && (
        <span className="field__error" id={`${id}-error`}>
          {error}
        </span>
      )}
    </div>
  );
}
